"""Idempotent synthetic Jira Cloud seeding script for Module 18A (dry-run by default)."""

from __future__ import annotations

import argparse
import base64
import hashlib
import json
import uuid
from pathlib import Path
from typing import Any

import httpx

REPO_ROOT = Path(__file__).resolve().parents[1]
DEFAULT_FIXTURE = REPO_ROOT / "fixtures" / "jira" / "demo-payment" / "issues.json"
DEFAULT_MAPPING = REPO_ROOT / "fixtures" / "jira" / "demo-payment" / "live_issue_mapping.json"

PRIORITY_MAP = {
    "Critical": "Highest",
    "Highest": "Highest",
    "High": "High",
    "Medium": "Medium",
    "Low": "Low",
    "Lowest": "Lowest",
}

STATUS_MAP = {
    "To Do": "To Do",
    "In Progress": "In Progress",
    "In Review": "In Review",
    "Done": "Done",
    "Blocked": "In Progress",
}


def load_dotenv_dict(env_path: Path) -> dict[str, str]:
    env: dict[str, str] = {}
    if not env_path.exists():
        return env
    for line in env_path.read_text(encoding="utf-8").splitlines():
        s = line.strip()
        if s and not s.startswith("#") and "=" in s:
            k, v = s.split("=", 1)
            env[k.strip()] = v.strip().strip('"').strip("'")
    return env


def _build_adf_from_issue(issue: dict[str, Any]) -> dict[str, Any]:
    """Preserve ADF description and append synthetic fixture provenance/context."""
    if isinstance(issue.get("description_adf"), dict):
        doc = json.loads(json.dumps(issue["description_adf"]))
        content = list(doc.get("content") or [])
    else:
        desc = str(issue.get("description_text") or "").strip()
        content = (
            [{"type": "paragraph", "content": [{"type": "text", "text": desc}]}]
            if desc
            else []
        )

    meta_lines = [
        f"Fixture Key: {issue['issue_key']} | Recorded Assignee: {issue.get('assignee') or 'Unassigned'}",
        f"Recorded Status: {issue.get('status')} | Recorded Priority: {issue.get('priority')}",
    ]
    for chg in issue.get("changelog") or []:
        meta_lines.append(
            f"Imported Historical Event [{chg.get('created_at', '')}] {chg.get('author', '')}: "
            f"{chg.get('field')} {chg.get('from_value')} -> {chg.get('to_value')}"
        )

    content.append(
        {
            "type": "heading",
            "attrs": {"level": 4},
            "content": [{"type": "text", "text": "Synthetic Fixture Context (Imported)"}],
        }
    )
    content.append(
        {
            "type": "bulletList",
            "content": [
                {
                    "type": "listItem",
                    "content": [
                        {"type": "paragraph", "content": [{"type": "text", "text": ln}]}
                    ],
                }
                for ln in meta_lines
            ],
        }
    )
    return {"type": "doc", "version": 1, "content": content}


def _canonical_entity_id(workspace_id: str, fixture_key: str) -> str:
    return str(uuid.uuid5(uuid.NAMESPACE_URL, f"sarathi:{workspace_id}:jira:{fixture_key}"))


def plan_and_seed(
    *,
    fixture_path: Path,
    mapping_path: Path,
    apply: bool = False,
) -> dict[str, Any]:
    env = load_dotenv_dict(REPO_ROOT / ".env")
    cloud_id = env.get("JIRA_CLOUD_ID", "").strip()
    project_key = env.get("JIRA_PROJECT_KEY", "PAY").strip() or "PAY"
    base_url = env.get("JIRA_BASE_URL", "").strip().rstrip("/")
    email = env.get("JIRA_USER_EMAIL", "").strip()
    token = (env.get("JIRA_SEED_TOKEN") if apply else env.get("JIRA_READ_TOKEN") or env.get("JIRA_SEED_TOKEN") or "").strip()
    if not (cloud_id and email and token):
        raise RuntimeError("Missing JIRA_CLOUD_ID, JIRA_USER_EMAIL, or JIRA_READ_TOKEN/JIRA_SEED_TOKEN in .env")

    api_base = f"https://api.atlassian.com/ex/jira/{cloud_id}/rest/api/3"
    hdr = {
        "Authorization": "Basic " + base64.b64encode(f"{email}:{token}".encode("utf-8")).decode("ascii"),
        "Accept": "application/json",
        "Content-Type": "application/json",
    }

    payload = json.loads(fixture_path.read_text(encoding="utf-8"))
    workspace_id = str(payload.get("workspace_id") or "demo-payment")
    issues: list[dict[str, Any]] = payload["issues"]

    with httpx.Client(timeout=20.0) as client:
        r_proj = client.get(f"{api_base}/project/{project_key}", headers=hdr)
        if r_proj.status_code != 200:
            raise RuntimeError(f"Project {project_key} verification failed: HTTP {r_proj.status_code}")

        # Fetch existing issues in PAY to ensure idempotency
        existing_by_fixture: dict[str, dict[str, Any]] = {}
        next_token: str | None = None
        while True:
            params: dict[str, Any] = {
                "jql": f"project = {project_key} ORDER BY key ASC",
                "maxResults": 50,
                "fields": "summary,labels,status,priority,duedate,comment,issuelinks",
            }
            if next_token:
                params["nextPageToken"] = next_token
            r_jql = client.get(f"{api_base}/search/jql", headers=hdr, params=params)
            if r_jql.status_code != 200:
                raise RuntimeError(f"JQL search failed: HTTP {r_jql.status_code}")
            jql_data = r_jql.json()
            for item in jql_data.get("issues", []):
                labels = (item.get("fields") or {}).get("labels") or []
                for lbl in labels:
                    if isinstance(lbl, str) and lbl.startswith("sarathi-fixture-"):
                        fkey = lbl.removeprefix("sarathi-fixture-")
                        existing_by_fixture[fkey] = item
            next_token = jql_data.get("nextPageToken")
            if not next_token:
                break

        plan_items: list[dict[str, Any]] = []
        mapping_entries: dict[str, Any] = {}
        links_planned: list[dict[str, str]] = []

        for idx, issue in enumerate(issues, start=1):
            fkey = str(issue["issue_key"])
            target_status = STATUS_MAP.get(str(issue.get("status", "To Do")), "To Do")
            target_priority = PRIORITY_MAP.get(str(issue.get("priority", "Medium")), "Medium")
            due_raw = str(issue.get("due_date") or "")
            due_date = due_raw[:10] if len(due_raw) >= 10 else None
            labels = ["sarathi-synthetic", f"sarathi-fixture-{fkey}"]
            if issue.get("status") == "Blocked":
                labels.append("blocked")
            adf_desc = _build_adf_from_issue(issue)
            existing = existing_by_fixture.get(fkey)
            action = "skip_existing" if existing else "create"

            live_key = existing["key"] if existing else f"{project_key}-<AUTO-{idx}>"
            live_id = existing["id"] if existing else None

            if apply and not existing:
                create_body: dict[str, Any] = {
                    "fields": {
                        "project": {"key": project_key},
                        "issuetype": {"name": "Task"},
                        "summary": str(issue["summary"]),
                        "description": adf_desc,
                        "priority": {"name": target_priority},
                        "labels": labels,
                    }
                }
                if due_date:
                    create_body["fields"]["duedate"] = due_date
                r_create = client.post(f"{api_base}/issue", headers=hdr, json=create_body)
                if r_create.status_code not in {200, 201}:
                    raise RuntimeError(f"Failed creating {fkey}: HTTP {r_create.status_code} {r_create.text[:300]}")
                created = r_create.json()
                live_key = created["key"]
                live_id = created["id"]

                # Transition to target status if not To Do
                if target_status != "To Do":
                    r_tr = client.get(f"{api_base}/issue/{live_key}/transitions", headers=hdr)
                    if r_tr.status_code == 200:
                        for tr in r_tr.json().get("transitions", []):
                            if tr.get("to", {}).get("name") == target_status or tr.get("name") == target_status:
                                client.post(
                                    f"{api_base}/issue/{live_key}/transitions",
                                    headers=hdr,
                                    json={"transition": {"id": tr["id"]}},
                                )
                                break

            # Comments
            comments = issue.get("comments") or []
            if apply and live_key and not live_key.endswith(">"):
                r_cmts = client.get(f"{api_base}/issue/{live_key}/comment", headers=hdr)
                existing_cmt_text = r_cmts.text if r_cmts.status_code == 200 else ""
                for c in comments:
                    marker = f"[sarathi-comment:{c.get('comment_id')}]"
                    if marker in existing_cmt_text:
                        continue
                    cmt_body = (
                        f"{marker} {c.get('author')} ({c.get('created_at')}): {c.get('body')}"
                    )
                    client.post(
                        f"{api_base}/issue/{live_key}/comment",
                        headers=hdr,
                        json={
                            "body": {
                                "type": "doc",
                                "version": 1,
                                "content": [
                                    {"type": "paragraph", "content": [{"type": "text", "text": cmt_body}]}
                                ],
                            }
                        },
                    )

            content_hash = hashlib.sha256(
                json.dumps(issue, sort_keys=True, ensure_ascii=False).encode("utf-8")
            ).hexdigest()
            mapping_entries[fkey] = {
                "fixture_key": fkey,
                "live_key": live_key,
                "live_id": live_id,
                "live_url": f"{base_url}/browse/{live_key}",
                "canonical_entity_id": _canonical_entity_id(workspace_id, fkey),
                "fixture_content_hash": content_hash,
                "recorded_assignee": issue.get("assignee"),
                "recorded_status": issue.get("status"),
                "mapped_board_status": target_status,
                "mapped_priority": target_priority,
                "seeded_comment_ids": [c.get("comment_id") for c in comments],
            }
            plan_items.append(
                {
                    "action": action,
                    "fixture_key": fkey,
                    "target_live_key": live_key,
                    "summary": issue["summary"],
                    "status": f"{issue.get('status')} -> {target_status}",
                    "priority": f"{issue.get('priority')} -> {target_priority}",
                    "due_date": due_date,
                    "comments_count": len(comments),
                    "changelog_events_imported_as_context": len(issue.get("changelog") or []),
                }
            )

        # Plan/create Blocks links (outwardIssue blocks inwardIssue)
        for issue in issues:
            src_fkey = str(issue["issue_key"])
            for lnk in issue.get("issue_links") or []:
                if lnk.get("type") == "blocks":
                    dst_fkey = str(lnk.get("target_key"))
                    src_live = mapping_entries[src_fkey]["live_key"]
                    dst_live = mapping_entries[dst_fkey]["live_key"]
                    existing_src = existing_by_fixture.get(src_fkey)
                    already_linked = False
                    if existing_src:
                        for ex_lnk in (existing_src.get("fields") or {}).get("issuelinks") or []:
                            inw = (ex_lnk.get("inwardIssue") or {}).get("key")
                            if inw == dst_live and (ex_lnk.get("type") or {}).get("name") == "Blocks":
                                already_linked = True
                    links_planned.append(
                        {
                            "action": "skip_existing" if already_linked else "create",
                            "type": "Blocks",
                            "blocker": f"{src_fkey} ({src_live})",
                            "blocked": f"{dst_fkey} ({dst_live})",
                        }
                    )
                    if apply and not already_linked:
                        r_lnk = client.post(
                            f"{api_base}/issueLink",
                            headers=hdr,
                            json={
                                "type": {"name": "Blocks"},
                                "outwardIssue": {"key": src_live},
                                "inwardIssue": {"key": dst_live},
                            },
                        )
                        if r_lnk.status_code not in {200, 201, 204}:
                            raise RuntimeError(
                                f"Failed linking {src_live} -> {dst_live}: HTTP {r_lnk.status_code}"
                            )

        if apply:
            mapping_doc = {
                "workspace_id": workspace_id,
                "jira_base_url": base_url,
                "jira_cloud_id": cloud_id,
                "project_key": project_key,
                "mappings": mapping_entries,
            }
            mapping_path.write_text(json.dumps(mapping_doc, indent=2), encoding="utf-8")

        return {
            "mode": "apply" if apply else "dry_run",
            "project_key": project_key,
            "existing_issue_count": len(existing_by_fixture),
            "planned_issues": plan_items,
            "planned_links": links_planned,
        }


def main() -> None:
    parser = argparse.ArgumentParser(description="Idempotent synthetic Jira Cloud seeding")
    parser.add_argument("--apply", action="store_true", help="Execute live Jira writes (requires approval)")
    parser.add_argument("--fixture", type=Path, default=DEFAULT_FIXTURE)
    parser.add_argument("--mapping", type=Path, default=DEFAULT_MAPPING)
    args = parser.parse_args()
    result = plan_and_seed(fixture_path=args.fixture, mapping_path=args.mapping, apply=args.apply)
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
