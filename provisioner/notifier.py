from datetime import datetime
import requests
from datetime import timezone
from provisioner.diff_engine import pii
from provisioner.diff_engine import Diff


DRIFT_LABEL = "RBAC drift-alert"


def format_slack_message(diff: Diff, severity) -> dict:
    if severity == pii.CRITICAL:
        title = "🔴 Critical Drift Detected"
        color = "#FF0000"
    elif severity == pii.WARNING:
        title = "🟡 Drift Warning"
        color = "#FFCC00"
    else:
        title = "⚪ INFO"
        color = "#FFFFFF"

    header_block = {"type": "header", "text": {"type": "plain_text", "text": title, "emoji": True}}

    lines = []

    for grant in diff.to_grant:
        lines.append(f"➕ GRANT {grant.privilege} on {grant.object} to {grant.role}")

    for grant in diff.to_revoke:
        lines.append(f"➖REVOKE {grant.privilege} on {grant.object} from {grant.role}")

    LINE_LIMIT = 10
    total_items = len(lines)

    if total_items > LINE_LIMIT:
        remaining = total_items - LINE_LIMIT
        lines = lines[:LINE_LIMIT]
        lines.append(f"_... and {remaining} more changes_")

    content_text = "\n".join(lines) if lines else "_No changes detected._"

    section_block = {"type": "section", "text": {"type": "mrkdwn", "text": content_text}}

    divider_block = {"type": "divider"}

    context_block = {
        "type": "context",
        "elements": [
            {
                "type": "mrkdwn",
                "text": f"Detected by drift check . {datetime.now().strftime('%Y-%m-%d %H:%M:%S')} Local Time",
            }
        ],
    }

    blocks = [header_block, divider_block, section_block, divider_block, context_block]

    payload = {"attachments": [{"color": color, "blocks": blocks}]}

    return payload

def send_slack_alert(webhook_url: str, payload: dict) -> bool:
    try:
        response = requests.post(webhook_url, json=payload, timeout=5)
        
        if response.status_code == 200 and response.text.strip().lower() == "ok":
            return True
        else:
            raise ValueError(
                f"Slack webhook rejected payload. Status: {response.status_code}, Response: {response.text}"
            )
            
    except requests.exceptions.RequestException as e:
        raise RuntimeError(f"Failed to transmit Slack alert due to a network error: {e}") from e

def _github_headers(token: str) -> dict:
    return {
        "Authorization": f"Bearer {token}",
        "Accept": "application/vnd.github+json",
    }


def _describe_diff(diff: Diff) -> str:
    lines = []
    for grant in diff.to_grant:
        lines.append(f"➕ GRANT {grant.privilege} on {grant.object} to {grant.role}")
    for grant in diff.to_revoke:
        lines.append(f"➖ REVOKE {grant.privilege} on {grant.object} from {grant.role}")
    return "\n".join(lines) if lines else "_No changes detected._"


def create_or_update_issue(repo: str, diff: Diff, severity, token: str):
    if severity != pii.CRITICAL:
        return None

    headers = _github_headers(token)
    timestamp = datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M:%S UTC')

    try:
        search_url = f"https://api.github.com/repos/{repo}/issues"
        search_params = {"state": "open", "labels": DRIFT_LABEL, "per_page": 1}
        search_response = requests.get(search_url, headers=headers, params=search_params, timeout=10)

        if search_response.status_code != 200:
            raise ValueError(
                f"GitHub issue search failed. Status: {search_response.status_code}, "
                f"Response: {search_response.text}"
            )

        existing_issues = search_response.json()

        if existing_issues:
            issue = existing_issues[0]
            comment_url = f"https://api.github.com/repos/{repo}/issues/{issue['number']}/comments"
            comment_body = (
                f"Drift still detected as of {timestamp}.\n\n{_describe_diff(diff)}"
            )
            comment_response = requests.post(
                comment_url, headers=headers, json={"body": comment_body}, timeout=10
            )

            if comment_response.status_code != 201:
                raise ValueError(
                    f"GitHub comment creation failed. Status: {comment_response.status_code}, "
                    f"Response: {comment_response.text}"
                )

            return issue["html_url"]

        else:
            create_body = (
                f"**Severity:** {severity}\n"
                f"**Detected:** {timestamp}\n\n"
                f"### Drift detected\n{_describe_diff(diff)}"
            )
            create_payload = {
                "title": "Drift Alert: unmanaged access detected",
                "body": create_body,
                "labels": [DRIFT_LABEL],
            }
            create_response = requests.post(search_url, headers=headers, json=create_payload, timeout=10)

            if create_response.status_code != 201:
                raise ValueError(
                    f"GitHub issue creation failed. Status: {create_response.status_code}, "
                    f"Response: {create_response.text}"
                )

            return create_response.json()["html_url"]

    except requests.exceptions.RequestException as e:
        raise RuntimeError(f"Failed to create or update GitHub issue due to a network error: {e}") from e