from datetime import datetime

from provisioner.diff_engine import Diff


def format_slack_message(diff: Diff, severity) -> dict:
    if severity == "CRITICAL":
        title = "🔴 Critical Drift Detected"
        color = "#FF0000"
    elif severity == "WARNING":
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


def send_slack_alert(webhook_url, payload):
    pass
