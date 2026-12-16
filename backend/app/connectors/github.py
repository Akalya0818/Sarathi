"""GitHub Markdown ingestion adapters (fixture/local and read-only live)."""

from __future__ import annotations

import base64
from pathlib import Path
from typing import Any

import httpx

from app.connectors.base import (
    MAX_SOURCE_FILE_BYTES,
    BaseConnector,
    ConnectorError,
    ConnectorResult,
    NormalizedRecordInput,
    request_with_retry,
    safe_read_utf8,
)
from app.connectors.github_mapping import (
    load_github_live_mapping,
    verify_live_github_synthetic_provenance,
)
from app.normalization.parsers import extract_markdown_title
from app.storage.ids import sha256_text


def _is_allowed_markdown(rel_path: str, path_prefix: str) -> bool:
    norm = rel_path.strip("/")
    prefix = path_prefix.strip("/")
    if prefix and not (norm == prefix or norm.startswith(f"{prefix}/")):
        return False
    lower = norm.lower()
    if any(part.startswith(".") for part in norm.split("/")):
        return False
    return lower.endswith((".md", ".markdown"))


class GitHubFixtureConnector(BaseConnector):
    """Ingest Markdown files from a fixture directory or approved local checkout."""

    source_type = "github"
    mode = "fixture"

    def __init__(self, is_builtin_fixture: bool = True, max_bytes: int = MAX_SOURCE_FILE_BYTES):
        self.is_builtin_fixture = is_builtin_fixture
        self.max_bytes = max_bytes

    def fetch(self, scope: dict[str, Any], cursor: str | None = None) -> ConnectorResult:
        """Scan configured root_dir for .md/.markdown files."""
        workspace_id = str(scope["workspace_id"])
        access_scope_key = str(scope["access_scope_key"])
        project_key = str(scope.get("project_key", "PAY"))
        repository = str(scope.get("repository", f"sarathi-demo/{workspace_id}"))
        root_dir = Path(scope["root_dir"]).resolve()

        if not root_dir.is_dir():
            raise ConnectorError(f"GitHub source directory does not exist: {root_dir}")

        md_files = sorted(
            p
            for p in root_dir.rglob("*")
            if p.is_file() and p.suffix.lower() in {".md", ".markdown"}
        )

        records: list[NormalizedRecordInput] = []
        for md_path in md_files:
            rel_path = md_path.relative_to(root_dir).as_posix()
            raw_text = safe_read_utf8(md_path, root_dir, max_bytes=self.max_bytes)
            title = extract_markdown_title(raw_text, fallback=rel_path)
            version_hash = sha256_text(raw_text)
            records.append(
                NormalizedRecordInput(
                    workspace_id=workspace_id,
                    source_type="github",
                    external_id=f"{repository}:{rel_path}",
                    project_key=project_key,
                    title=title,
                    access_scope_key=access_scope_key,
                    version_hash=version_hash,
                    raw_payload={
                        "repository": repository,
                        "file_path": rel_path,
                        "revision": version_hash[:12],
                        "raw_markdown": raw_text,
                        "is_synthetic": self.is_builtin_fixture,
                    },
                    normalized_text=raw_text.strip(),
                    origin_url=None if self.is_builtin_fixture else f"file://{md_path}",
                    is_synthetic=self.is_builtin_fixture,
                )
            )

        return ConnectorResult(
            records=tuple(records),
            next_cursor=None,
            sync_metadata={"mode": self.mode, "repository": repository, "count": len(records)},
            authoritative_snapshot=True,
        )


class GitHubLiveConnector(BaseConnector):
    """Read-only GitHub REST API connector with commit-SHA pinning & provenance checks."""

    source_type = "github"

    def __init__(
        self,
        base_url: str = "https://api.github.com",
        token: str | None = None,
        client: httpx.Client | None = None,
        *,
        approved_repository: str | None = None,
        approved_branch: str | None = None,
        mode: str = "live_unverified",
        mapping_doc: dict[str, Any] | None = None,
        approved_sha256_by_path: dict[str, str] | None = None,
        max_bytes: int = MAX_SOURCE_FILE_BYTES,
    ):
        self.base_url = base_url.rstrip("/")
        self.token = token
        self._client = client
        self.approved_repository = approved_repository
        self.approved_branch = approved_branch
        self.mode = mode
        self._mapping_doc = (
            mapping_doc
            if mapping_doc is not None
            else (load_github_live_mapping() if mode == "live_synthetic" else {})
        )
        self._approved_sha256_by_path = approved_sha256_by_path
        self.max_bytes = max_bytes

    def _fetch_file_at_commit(
        self,
        client: httpx.Client,
        headers: dict[str, str],
        *,
        repository: str,
        rel_path: str,
        commit_sha: str,
    ) -> tuple[str, str]:
        url = f"{self.base_url}/repos/{repository}/contents/{rel_path}"
        resp = request_with_retry(
            client, "GET", url, headers=headers, params={"ref": commit_sha}
        )
        data = resp.json()
        if not isinstance(data, dict):
            raise ConnectorError(f"Unexpected GitHub contents response for {rel_path}")
        size = int(data.get("size") or 0)
        if size > self.max_bytes:
            raise ConnectorError(f"GitHub file {rel_path} exceeds max size ({size} bytes)")
        if data.get("encoding") == "base64" and data.get("content"):
            raw_bytes = base64.b64decode(data["content"])
            if len(raw_bytes) > self.max_bytes:
                raise ConnectorError(f"GitHub file {rel_path} exceeds max size")
            try:
                raw_text = raw_bytes.decode("utf-8")
            except UnicodeDecodeError as exc:
                raise ConnectorError(f"Invalid UTF-8 in {rel_path}") from exc
        elif data.get("download_url"):
            file_resp = request_with_retry(
                client, "GET", str(data["download_url"]), headers=headers
            )
            raw_text = file_resp.text
        else:
            raise ConnectorError(f"No content or download_url for {rel_path}")
        blob_sha = str(data.get("sha") or sha256_text(raw_text))
        return raw_text, blob_sha

    def _build_record(
        self,
        *,
        workspace_id: str,
        access_scope_key: str,
        project_key: str,
        repository: str,
        rel_path: str,
        commit_sha: str,
        blob_sha: str,
        raw_text: str,
    ) -> NormalizedRecordInput:
        is_syn = False
        prov_status = "live_unverified"
        if self.mode == "live_synthetic":
            is_syn, prov_status = verify_live_github_synthetic_provenance(
                repository=repository,
                file_path=rel_path,
                raw_markdown=raw_text,
                mapping_doc=self._mapping_doc,
                approved_sha256_by_path=self._approved_sha256_by_path,
            )

        origin_url = f"https://github.com/{repository}/blob/{commit_sha}/{rel_path}"
        return NormalizedRecordInput(
            workspace_id=workspace_id,
            source_type="github",
            external_id=f"{repository}:{rel_path}",
            project_key=project_key,
            title=extract_markdown_title(raw_text, fallback=rel_path),
            access_scope_key=access_scope_key,
            version_hash=sha256_text(raw_text),
            raw_payload={
                "repository": repository,
                "file_path": rel_path,
                "revision": commit_sha[:12],
                "commit_sha": commit_sha,
                "blob_sha": blob_sha,
                "raw_markdown": raw_text,
                "provenance_status": prov_status,
                "is_synthetic": is_syn,
            },
            normalized_text=raw_text.strip(),
            origin_url=origin_url,
            is_synthetic=is_syn,
        )

    def fetch(self, scope: dict[str, Any], cursor: str | None = None) -> ConnectorResult:
        """Fetch Markdown files pinned to a single commit SHA (full tree or incremental)."""
        workspace_id = str(scope["workspace_id"])
        access_scope_key = str(scope["access_scope_key"])
        project_key = str(scope.get("project_key", "PAY"))
        repository = str(scope["repository"]).strip()
        ref = str(scope.get("ref", "main")).strip()
        path_prefix = str(scope.get("path", "docs")).strip("/")
        base_commit = cursor or scope.get("since_commit")

        if self.approved_repository and repository != self.approved_repository:
            raise ConnectorError(
                f"Unauthorized GitHub repository '{repository}' "
                f"(expected '{self.approved_repository}')"
            )
        if self.approved_branch and ref != self.approved_branch:
            raise ConnectorError(
                f"Unauthorized GitHub branch '{ref}' (expected '{self.approved_branch}')"
            )

        headers = {"Accept": "application/vnd.github+json"}
        if self.token:
            headers["Authorization"] = f"Bearer {self.token}"

        own_client = self._client is None
        client = self._client or httpx.Client(timeout=20.0)
        records: list[NormalizedRecordInput] = []
        commit_sha = ""
        authoritative_snapshot = True
        try:
            if self.mode == "live_unverified" and not self.approved_repository:
                url = f"{self.base_url}/repos/{repository}/contents/{path_prefix}"
                resp = request_with_retry(client, "GET", url, headers=headers, params={"ref": ref})
                items = resp.json()
                if not isinstance(items, list):
                    raise ConnectorError("Unexpected GitHub Contents API response format")
                for item in items:
                    if item.get("type") != "file":
                        continue
                    rel_path = str(item.get("path") or item.get("name") or "")
                    if not _is_allowed_markdown(rel_path, path_prefix):
                        continue
                    dl_url = item.get("download_url")
                    if not dl_url:
                        continue
                    file_resp = request_with_retry(client, "GET", str(dl_url), headers=headers)
                    raw_text = file_resp.text
                    sha = str(item.get("sha") or sha256_text(raw_text))
                    records.append(
                        NormalizedRecordInput(
                            workspace_id=workspace_id,
                            source_type="github",
                            external_id=f"{repository}:{rel_path}",
                            project_key=project_key,
                            title=extract_markdown_title(raw_text, fallback=rel_path),
                            access_scope_key=access_scope_key,
                            version_hash=sha,
                            raw_payload={
                                "repository": repository,
                                "file_path": rel_path,
                                "revision": sha,
                                "raw_markdown": raw_text,
                                "is_synthetic": False,
                            },
                            normalized_text=raw_text.strip(),
                            origin_url=item.get("html_url"),
                            is_synthetic=False,
                        )
                    )
                return ConnectorResult(
                    records=tuple(records),
                    next_cursor=None,
                    sync_metadata={"mode": self.mode, "repository": repository, "ref": ref},
                    authoritative_snapshot=True,
                )

            r_br = request_with_retry(
                client, "GET", f"{self.base_url}/repos/{repository}/branches/{ref}", headers=headers
            )
            br_data = r_br.json()
            commit_obj = br_data.get("commit") or {}
            commit_sha = str(commit_obj.get("sha") or "")
            tree_sha = str(((commit_obj.get("commit") or {}).get("tree") or {}).get("sha") or "")
            if not commit_sha:
                raise ConnectorError(f"Could not resolve commit SHA for {repository}@{ref}")

            if base_commit:
                authoritative_snapshot = False
                if base_commit == commit_sha:
                    return ConnectorResult(
                        records=(),
                        next_cursor=commit_sha,
                        sync_metadata={
                            "mode": self.mode,
                            "repository": repository,
                            "ref": ref,
                            "commit_sha": commit_sha,
                            "incremental": True,
                            "changes": 0,
                        },
                        authoritative_snapshot=False,
                    )
                r_cmp = request_with_retry(
                    client,
                    "GET",
                    f"{self.base_url}/repos/{repository}/compare/{base_commit}...{commit_sha}",
                    headers=headers,
                )
                cmp_data = r_cmp.json()
                for f in cmp_data.get("files") or []:
                    fname = str(f.get("filename") or "")
                    fstatus = str(f.get("status") or "")
                    prev_name = str(f.get("previous_filename") or "")
                    if fstatus == "renamed" and prev_name and _is_allowed_markdown(
                        prev_name, path_prefix
                    ):
                        records.append(
                            NormalizedRecordInput(
                                workspace_id=workspace_id,
                                source_type="github",
                                external_id=f"{repository}:{prev_name}",
                                project_key=project_key,
                                title=prev_name,
                                access_scope_key=access_scope_key,
                                version_hash=f"deleted-{commit_sha[:12]}",
                                raw_payload={
                                    "repository": repository,
                                    "file_path": prev_name,
                                    "is_synthetic": False,
                                },
                                normalized_text="",
                                is_deleted=True,
                                is_synthetic=self.mode == "live_synthetic",
                            )
                        )
                    if not _is_allowed_markdown(fname, path_prefix):
                        continue
                    if fstatus == "removed":
                        records.append(
                            NormalizedRecordInput(
                                workspace_id=workspace_id,
                                source_type="github",
                                external_id=f"{repository}:{fname}",
                                project_key=project_key,
                                title=fname,
                                access_scope_key=access_scope_key,
                                version_hash=f"deleted-{commit_sha[:12]}",
                                raw_payload={
                                    "repository": repository,
                                    "file_path": fname,
                                    "is_synthetic": False,
                                },
                                normalized_text="",
                                is_deleted=True,
                                is_synthetic=self.mode == "live_synthetic",
                            )
                        )
                        continue
                    raw_text, blob_sha = self._fetch_file_at_commit(
                        client,
                        headers,
                        repository=repository,
                        rel_path=fname,
                        commit_sha=commit_sha,
                    )
                    records.append(
                        self._build_record(
                            workspace_id=workspace_id,
                            access_scope_key=access_scope_key,
                            project_key=project_key,
                            repository=repository,
                            rel_path=fname,
                            commit_sha=commit_sha,
                            blob_sha=blob_sha,
                            raw_text=raw_text,
                        )
                    )
            else:
                if tree_sha:
                    r_tree = request_with_retry(
                        client,
                        "GET",
                        f"{self.base_url}/repos/{repository}/git/trees/{tree_sha}",
                        headers=headers,
                        params={"recursive": "1"},
                    )
                    tree_data = r_tree.json()
                    if tree_data.get("truncated") is True:
                        raise ConnectorError(
                            "GitHub tree response was truncated; refusing partial snapshot deletion"
                        )
                    paths = sorted(
                        str(entry.get("path") or "")
                        for entry in tree_data.get("tree") or []
                        if entry.get("type") == "blob"
                        and _is_allowed_markdown(str(entry.get("path") or ""), path_prefix)
                        and int(entry.get("size") or 0) <= self.max_bytes
                    )
                    for rel_path in paths:
                        raw_text, blob_sha = self._fetch_file_at_commit(
                            client,
                            headers,
                            repository=repository,
                            rel_path=rel_path,
                            commit_sha=commit_sha,
                        )
                        records.append(
                            self._build_record(
                                workspace_id=workspace_id,
                                access_scope_key=access_scope_key,
                                project_key=project_key,
                                repository=repository,
                                rel_path=rel_path,
                                commit_sha=commit_sha,
                                blob_sha=blob_sha,
                                raw_text=raw_text,
                            )
                        )
                else:
                    # Fallback for mocked Contents API tests without git tree SHA
                    url = f"{self.base_url}/repos/{repository}/contents/{path_prefix}"
                    resp = request_with_retry(
                        client, "GET", url, headers=headers, params={"ref": commit_sha}
                    )
                    items = resp.json()
                    if not isinstance(items, list):
                        raise ConnectorError("Unexpected GitHub Contents API response format")
                    for item in items:
                        if item.get("type") != "file":
                            continue
                        rel_path = str(item.get("path") or item.get("name") or "")
                        if not _is_allowed_markdown(rel_path, path_prefix):
                            continue
                        raw_text, blob_sha = self._fetch_file_at_commit(
                            client,
                            headers,
                            repository=repository,
                            rel_path=rel_path,
                            commit_sha=commit_sha,
                        )
                        records.append(
                            self._build_record(
                                workspace_id=workspace_id,
                                access_scope_key=access_scope_key,
                                project_key=project_key,
                                repository=repository,
                                rel_path=rel_path,
                                commit_sha=commit_sha,
                                blob_sha=blob_sha,
                                raw_text=raw_text,
                            )
                        )
        finally:
            if own_client:
                client.close()

        return ConnectorResult(
            records=tuple(records),
            next_cursor=commit_sha,
            sync_metadata={
                "mode": self.mode,
                "repository": repository,
                "ref": ref,
                "commit_sha": commit_sha,
                "count": len(records),
            },
            authoritative_snapshot=authoritative_snapshot,
        )
