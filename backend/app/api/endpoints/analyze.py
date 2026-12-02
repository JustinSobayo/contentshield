from fastapi import APIRouter, UploadFile, File, Form, HTTPException, Request
from app.models.schemas import AnalyzeResponse
from app.services.redis_service import redis_service
from app.services.rag_service import rag_service
from app.services.prompt_loader import build_compliance_system_prompt
from app.services.json_extract import parse_model_json
from app.services.llm import ChatMessage, get_llm_backend
from app.core.security import limiter
from app.core.config import settings
import hashlib
import tempfile
import os
import logging
import asyncio
from typing import Optional

router = APIRouter()
logger = logging.getLogger(__name__)


def _build_local_user_prompt(
    platform: str,
    filename: str | None,
    transcript: str | None,
) -> str:
    parts = [
        f"Analyze this uploaded content for {platform} policy compliance.",
        f"Filename: {filename or 'unknown'}",
    ]
    if transcript and transcript.strip():
        parts.append("--- TRANSCRIPT / CONTENT TEXT ---")
        parts.append(transcript.strip())
        parts.append("--- END ---")
    else:
        parts.append(
            "No transcript was provided. Local llama.cpp cannot natively decode "
            "video frames/audio yet. Base the JSON on the policy context and state "
            "this limitation in summary_rationale. Use risk_level Medium and include "
            "an issue category 'Insufficient Signal' unless the filename alone clearly "
            "implies a violation."
        )
    parts.append("Respond with the compliance JSON object only.")
    return "\n".join(parts)


@router.post("/analyze", response_model=AnalyzeResponse)
@limiter.limit("5/minute")
async def analyze_content(
    request: Request,
    file: UploadFile = File(...),
    platform: str = Form(...),
    transcript: Optional[str] = Form(None),
):
    """
    Analyzes content for policy violations.
    Default: local llama.cpp (GGUF). Optional: LLM_BACKEND=gemini for cloud multimodal video.
    """
    tmp_path = None
    try:
        suffix = os.path.splitext(file.filename or "")[1] or ".mp4"
        sha256_hash = hashlib.sha256()

        with tempfile.NamedTemporaryFile(delete=False, suffix=suffix) as tmp:
            while chunk := await file.read(8192):
                sha256_hash.update(chunk)
                tmp.write(chunk)
            tmp_path = tmp.name

        file_hash = sha256_hash.hexdigest()
        # Include transcript in cache key when provided so text-path variants don't collide
        transcript_part = hashlib.sha256((transcript or "").encode()).hexdigest()[:16]
        cache_key = f"analyze:{platform}:{file_hash}:{settings.LLM_BACKEND}:{transcript_part}"

        cached_result = redis_service.get_cached_analysis(cache_key)
        if cached_result:
            if tmp_path and os.path.exists(tmp_path):
                os.remove(tmp_path)
            return AnalyzeResponse(**cached_result)

        logger.info("Retrieving policies for platform: %s", platform)
        try:
            policy_context = await asyncio.to_thread(
                rag_service.query,
                platform,
                "What are the core community guidelines and safety policies?",
            )
        except Exception as rag_err:
            logger.warning("RAG unavailable (%s); continuing without policy snippets", rag_err)
            policy_context = (
                f"(RAG unavailable — use general {platform} community-guideline knowledge.)"
            )

        backend = (settings.LLM_BACKEND or "llamacpp").lower().strip()

        if backend == "llamacpp":
            system_prompt = build_compliance_system_prompt(platform, policy_context)
            user_prompt = _build_local_user_prompt(platform, file.filename, transcript)
            llm = get_llm_backend()
            logger.info(
                "Local inference via llama.cpp model_id=%s",
                getattr(llm, "model_id", settings.LLAMACPP_MODEL_ID),
            )
            result = await asyncio.to_thread(
                llm.generate,
                [
                    ChatMessage(role="system", content=system_prompt),
                    ChatMessage(role="user", content=user_prompt),
                ],
            )
            json_response_text = result.text
            logger.info(
                "llama.cpp done in %.0f ms prompt_tokens=%s completion_tokens=%s",
                result.total_ms or 0,
                result.prompt_tokens,
                result.completion_tokens,
            )
        elif backend == "gemini":
            from app.services.gemini_service import analyze_multimodal

            # Legacy multimodal: full instructions + video file to Gemini
            prompt = build_compliance_system_prompt(platform, policy_context)
            prompt += (
                "\n\nAnalyze EVERY FRAME and ALL AUDIO of the attached video. "
                "Return the JSON object only."
            )
            json_response_text = await asyncio.to_thread(
                analyze_multimodal, prompt, tmp_path
            )
        else:
            raise HTTPException(
                status_code=500,
                detail=f"Unknown LLM_BACKEND={backend}. Use llamacpp or gemini.",
            )

        if tmp_path and os.path.exists(tmp_path):
            os.remove(tmp_path)
            tmp_path = None

        result_dict = parse_model_json(json_response_text)
        logger.info("Parsed response keys: %s", list(result_dict.keys()))

        response_model = AnalyzeResponse(**result_dict)
        redis_service.set_cached_analysis(cache_key, result_dict)
        return response_model

    except HTTPException:
        raise
    except Exception as e:
        logger.error("Analysis failed: %s", e)
        if tmp_path and os.path.exists(tmp_path):
            os.remove(tmp_path)
        raise HTTPException(status_code=500, detail=str(e))
