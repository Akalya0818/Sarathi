"""Idempotent synthetic GitHub docs seeding script for Module 18B."""

from __future__ import annotations

import argparse
import base64
import hashlib
import json
from pathlib import Path
from typing import Any

import httpx

REPO_ROOT = Path(__file__).resolve().parents[1]
DEFAULT_DOCS_DIR = REPO_ROOT / "fixtures" / "github" / "demo-payment" / "docs"
DEFAULT_MAPPING = REPO_ROOT / "fixtures" / "github" / "demo-payment" / "live_doc_mapping.json"


def _load_dotenv(env_path: Path) -> dict[str, str]:
    env: dict[str, str] = {}
    if not env_path.exists():
        return env
    for line in env_path.read_text(encoding="utf-8").splitlines():
        s = line.strip()
        if s and not s.startswith("#") and "=" in s:
            k, v = s.split("=", 1)
            env[k.strip()] = v.strip().strip('"').strip("'")
    return env


def seed_github_docs(
    *,
    docs_dir: Path = DEFAULT_DOCS_DIR,
    mapping_path: Path = DEFAULT_MAPPING,
    apply: bool = False,
) -> dict[str, Any]:
    env = _load_dotenv(REPO_ROOT / ".env")
    repo = env.get("GITHUB_REPOSITORY", "Nithesraa/sarathi-payment-demo").strip()
    branch = env.get("GITHUB_BRANCH", "main").strip() or "main"
    path_prefix = env.get("GITHUB_PATH_PREFIX", "docs").strip("/") or "docs"
    base = env.get("GITHUB_BASE_URL", "https://api.github.com").strip().rstrip("/")
    token = (
        (env.get("GITHUB_SEED_TOKEN") if apply else env.get("GITHUB_READ_TOKEN") or env.get("GITHUB_SEED_TOKEN") or "")
        .strip()
    )
    if not token:
        raise RuntimeError("Missing GITHUB_SEED_TOKEN / GITHUB_READ_TOKEN in .env")

    hdr = {"Authorization": f"Bearer {token}", "Accept": "application/vnd.github+json"}
    files = sorted(p for p in docs_dir.glob("*.md") if p.is_file())
    if len(files) != 7:
        raise RuntimeError(f"Expected 7 synthetic Markdown files in {docs_dir}, found {len(files)}")

    results: list[dict[str, Any]] = []
    mappings: dict[str, Any] = {}
    latest_commit_sha = ""

    with httpx.Client(timeout=20.0) as client:
        r_repo = client.get(f"{base}/repos/{repo}", headers=hdr)
        if r_repo.status_code != 200 or not r_repo.json().get("private"):
            raise RuntimeError(f"Repository {repo} check failed: HTTP {r_repo.status_code}")

        for f in files:
            rel_path = f"{path_prefix}/{f.name}"
            raw_bytes = f.read_bytes()
            content_sha256 = hashlib.sha256(raw_bytes).hexdigest()
            b64_content = base64.b64encode(raw_bytes).decode("ascii")

            existing_sha: str | None = None
            existing_b64: str | None = None
            r_get = client.get(
                f"{base}/repos/{repo}/contents/{rel_path}",
                headers=hdr,
                params={"ref": branch},
            )
            if r_get.status_code == 200:
                gj = r_get.json()
                existing_sha = gj.get("sha")
                existing_b64 = (gj.get("content") or "").replace("\n", "")

            action = "skip_existing"
            blob_sha = existing_sha or ""
            if existing_b64 == b64_content and existing_sha:
                action = "skip_existing"
            else:
                action = "update" if existing_sha else "create"
                if apply:
                    payload: dict[str, Any] = {
                        "message": f"Seed synthetic {rel_path} for Sarathi Module 18B",
                        "content": b64_content,
                        "branch": branch,
                    }
                    if existing_sha:
                        payload["sha"] = existing_sha
                    r_put = client.put(
                        f"{base}/repos/{repo}/contents/{rel_path}",
                        headers=hdr,
                        json=payload,
                    )
                    if r_put.status_code not in {200, 201}:
                        raise RuntimeError(f"Failed uploading {rel_path}: HTTP {r_put.status_code} {r_put.text[:200]}")
                    pj = r_put.json()
                    blob_sha = (pj.get("content") or {}).get("sha") or ""
                    latest_commit_sha = (pj.get("commit") or {}).get("sha") or latest_commit_sha

            results.append({"action": action, "file_path": rel_path, "sha256": content_sha256})
            mappings[rel_path] = {
                "file_path": rel_path,
                "approved_sha256": content_sha256,
                "blob_sha": blob_sha,
            }

        if not latest_commit_sha:
            r_br = client.get(f"{base}/repos/{repo}/branches/{branch}", headers=hdr)
            if r_br.status_code == 200:
                latest_commit_sha = (r_br.json().get("commit") or {}).get("sha") or ""

        if apply:
            for rel_path, entry in mappings.items():
                entry["commit_sha"] = latest_commit_sha
                entry["origin_url"] = f"https://github.com/{repo}/blob/{latest_commit_sha}/{rel_path}"
            mapping_doc = {
                "workspace_id": "demo-payment",
                "repository": repo,
                "branch": branch,
                "path_prefix": path_prefix,
                "commit_sha": latest_commit_sha,
                "mappings": mappings,
            }
            mapping_path.write_text(json.dumps(mapping_doc, indent=2), encoding="utf-8")

    return {
        "mode": "apply" if apply else "dry_run",
        "repository": repo,
        "branch": branch,
        "commit_sha": latest_commit_sha,
        "files": results,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="Idempotent synthetic GitHub docs seeding")
    parser.add_argument("--apply", action="store_true", help="Upload 7 synthetic docs")
    args = parser.parse_args()
    print(json.dumps(seed_github_docs(apply=args.apply), indent=2))


if __name__ == "__main__":
    main()
