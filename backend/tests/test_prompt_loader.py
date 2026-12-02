from app.services.prompt_loader import build_compliance_system_prompt


def test_compliance_prompt_includes_platform_and_policy():
    text = build_compliance_system_prompt("YouTube", "No hate speech.")
    assert "YouTube" in text
    assert "No hate speech." in text
    assert "risk_level" in text
    assert "JSON" in text
