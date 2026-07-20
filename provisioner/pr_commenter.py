import requests
from dataclasses import dataclass, field
from typing import Optional, Literal
from provisioner.state_loader import Grant
from provisioner.diff_engine import Diff

MARKER = "<!-- gitops-rbac-provisioner:plan -->"


def format_comment(diff: Diff) -> str:
    lines = [MARKER]

    if diff.to_revoke:
        lines.append("> [!WARNING]")
        lines.append("> This change will **revoke** existing access. Review carefully before merging.")
        lines.append("")

    if not diff.to_grant and not diff.to_revoke:
        lines.append("**No access changes detected.** Database already matches desired state.")
        return "\n".join(lines)

    if diff.to_grant:
        lines.append("### Grants to add")
        lines.append("")
        lines.append("| Role | Object | Privilege |")
        lines.append("|------|--------|-----------|")
        for g in diff.to_grant:
            lines.append(f"| `{g.role}` | `{g.object}` | `{g.privilege}` |")
        lines.append("")

    if diff.to_revoke:
        lines.append("### Revokes")
        lines.append("")
        lines.append("| Role | Object | Privilege | Force required? |")
        lines.append("|------|--------|-----------|------------------|")
        for g in diff.to_revoke:
            force = "yes" if g.requires_force else ""
            lines.append(f"| `{g.role}` | `{g.object}` | `{g.privilege}` | {force} |")
        lines.append("")

    return "\n".join(lines)


def post_comment(repo: str, pr_number: int, body: str, token: str) -> None:
    headers = {
        "Authorization": f"Bearer {token}",
        "Accept": "application/vnd.github+json",
    }
    base_url = f"https://api.github.com/repos/{repo}/issues/{pr_number}/comments"

    list_resp = requests.get(base_url, headers=headers)
    list_resp.raise_for_status()
    comments = list_resp.json()

    existing_comment_id = None
    for comment in comments:
        if MARKER in comment.get("body", ""):
            existing_comment_id = comment["id"]
            break

    if existing_comment_id is not None:
        edit_url = f"https://api.github.com/repos/{repo}/issues/comments/{existing_comment_id}"
        resp = requests.patch(edit_url, headers=headers, json={"body": body})
    else:
        resp = requests.post(base_url, headers=headers, json={"body": body})

    resp.raise_for_status()