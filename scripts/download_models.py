#!/usr/bin/env python3
"""Download pinned pre-quantized GGUF models from models/manifest.json."""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_MANIFEST = ROOT / "models" / "manifest.json"
DEFAULT_OUT = ROOT / "models"


def sha256_file(path: Path, chunk: int = 1024 * 1024) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        while True:
            block = f.read(chunk)
            if not block:
                break
            h.update(block)
    return h.hexdigest()


def download(url: str, dest: Path) -> None:
    dest.parent.mkdir(parents=True, exist_ok=True)
    tmp = dest.with_suffix(dest.suffix + ".partial")
    print(f"Downloading\n  {url}\n→ {dest}")

    def reporthook(count, block_size, total_size):
        if total_size <= 0:
            return
        downloaded = count * block_size
        pct = min(100.0, downloaded * 100.0 / total_size)
        mb = downloaded / (1024 * 1024)
        total_mb = total_size / (1024 * 1024)
        sys.stdout.write(f"\r  {pct:5.1f}%  {mb:.1f}/{total_mb:.1f} MB")
        sys.stdout.flush()

    urllib.request.urlretrieve(url, tmp, reporthook)
    print()
    tmp.replace(dest)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--ids",
        default="llama3.2-8b-q4_k_m",
        help="Comma-separated model ids from manifest (default: Q4 only)",
    )
    parser.add_argument("--manifest", type=Path, default=DEFAULT_MANIFEST)
    parser.add_argument("--out", type=Path, default=DEFAULT_OUT)
    parser.add_argument("--force", action="store_true", help="Re-download even if file exists")
    args = parser.parse_args()

    manifest = json.loads(args.manifest.read_text(encoding="utf-8"))
    wanted = {x.strip() for x in args.ids.split(",") if x.strip()}
    by_id = {m["id"]: m for m in manifest["models"]}

    missing = wanted - set(by_id)
    if missing:
        print(f"Unknown ids: {sorted(missing)}", file=sys.stderr)
        print(f"Known: {sorted(by_id)}", file=sys.stderr)
        return 1

    for mid in wanted:
        entry = by_id[mid]
        dest = args.out / entry["filename"]
        if dest.exists() and not args.force:
            print(f"Skip (exists): {dest.name}")
        else:
            download(entry["url"], dest)

        expected = entry.get("sha256")
        if expected:
            digest = sha256_file(dest)
            if digest.lower() != expected.lower():
                print(f"SHA256 mismatch for {dest.name}", file=sys.stderr)
                print(f"  expected {expected}", file=sys.stderr)
                print(f"  got      {digest}", file=sys.stderr)
                return 2
            print(f"Checksum OK: {dest.name}")
        else:
            digest = sha256_file(dest)
            print(f"Downloaded {dest.name} sha256={digest} (add to manifest when ready)")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
