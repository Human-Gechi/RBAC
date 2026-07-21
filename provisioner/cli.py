import os

import typer

from provisioner import diff_engine, executor, notifier, pr_commenter, sql_generator, state_loader
from provisioner.adapters.postgres_adapter import PostgresAdapter

app = typer.Typer()


def _build_diff(config: str, conn_string: str):
    raw_config = state_loader.load_policies(config)
    desired = state_loader.build_desired_state(config)
    managed_roles = list(raw_config["roles"].keys())

    adapter = PostgresAdapter(conn_string)
    live = adapter.get_live_grants()
    active_session_roles = executor.get_active_session_roles(adapter)
    expanded_desired_grants = diff_engine.expand_wildcards(desired.grants, adapter)

    diff = diff_engine.compute_diff(expanded_desired_grants, live)
    diff = diff_engine.filter_unmanaged(diff, managed_roles)
    diff, blocked = diff_engine.apply_safeguards(diff, raw_config, active_session_roles)

    return diff, blocked, adapter


def _report_blocked(blocked):
    if blocked:
        typer.echo(
            "The following revokes were blocked (i.e would remove a role's own schema access):"
        )
        for grant in blocked:
            typer.echo(f"  - {grant.role} on {grant.object} ({grant.privilege})")


def _maybe_post_pr_comment(
    diff,
    post_comment: bool,
    repo: str | None,
    pr_number: int | None,
) -> None:
    if not post_comment:
        return

    if not repo or not pr_number:
        raise typer.BadParameter("--post-comment requires both --repo and --pr-number to be set.")

    token = os.environ.get("GITHUB_TOKEN")
    if not token:
        raise typer.BadParameter(
            "--post-comment requires a GITHUB_TOKEN environment variable to be set."
        )

    body = pr_commenter.format_comment(diff)

    try:
        pr_commenter.post_comment(repo, pr_number, body, token)
        typer.echo(f"Posted plan summary to {repo}#{pr_number}")
    except Exception as e:
        typer.echo(f"Warning: failed to post PR comment: {e}")


@app.command()
def plan(
    config: str = typer.Option(..., "--config", help="Path to policies directory"),
    conn_string: str = typer.Option(..., "--conn-string", help="Database connection string"),
    post_comment: bool = typer.Option(
        False, "--post-comment", help="Post the plan diff as a PR comment"
    ),
    repo: str | None = typer.Option(
        None, "--repo", help="Repository name, owner/repo (required with --post-comment)"
    ),
    pr_number: int | None = typer.Option(
        None, "--pr-number", help="PR number on the repo (required with --post-comment)"
    ),
):
    diff, blocked, adapter = _build_diff(config, conn_string)

    _report_blocked(blocked)
    typer.echo(diff_engine.summarize(diff))

    sql = sql_generator.render(diff)
    executor.run(sql, adapter, dry_run=True)

    _maybe_post_pr_comment(diff, post_comment, repo, pr_number)


@app.command()
def apply(
    config: str = typer.Option(..., "--config"),
    conn_string: str = typer.Option(..., "--conn-string"),
    force: bool = typer.Option(False, "--force", help="Override destructive-change safety checks"),
    do_apply: bool = typer.Option(False, "--apply", help="Actually execute against the database"),
):
    diff, blocked, adapter = _build_diff(config, conn_string)

    _report_blocked(blocked)
    typer.echo(diff_engine.summarize(diff))

    sql = sql_generator.render(diff)

    if not do_apply:
        executor.run(sql, adapter, dry_run=True)
        return

    if not executor.confirm_destructive(diff, adapter, force):
        typer.echo("Aborted.")
        raise typer.Exit(code=1)

    result = executor.run(sql, adapter, dry_run=False)

    if not result.success:
        typer.echo(f"Execution failed: {result.error}")
        raise typer.Exit(code=1)

    typer.echo("Applied successfully.")


@app.command(name="check-drift")
def check_drift(
    config: str = typer.Option(..., "--config", help="Path to policies directory"),
    conn_string: str = typer.Option(..., "--conn-string", help="Database connection string"),
):
    diff, blocked, adapter = _build_diff(config, conn_string)
    _report_blocked(blocked)

    raw_config = state_loader.load_policies(config)
    tags = raw_config.get("tags", {})
    severity = diff_engine.classify_severity(diff, tags)

    typer.echo(f"Drift check severity: {severity}")
    typer.echo(diff_engine.summarize(diff))

    if severity == "info":
        typer.echo("No drift detected. Nothing to alert on.")
        return

    webhook_url = os.environ.get("SLACK_WEBHOOK_URL")
    if webhook_url:
        try:
            payload = notifier.format_slack_message(diff, severity)
            notifier.send_slack_alert(webhook_url, payload)
            typer.echo("Posted drift alert to Slack.")
        except Exception as e:
            typer.echo(f"Warning: failed to send Slack alert: {e}")
    else:
        typer.echo("Warning: SLACK_WEBHOOK_URL not set, skipping Slack alert.")

    if severity == "critical":
        repo = os.environ.get("GITHUB_REPOSITORY")
        token = os.environ.get("GITHUB_TOKEN")
        if repo and token:
            try:
                issue_url = notifier.create_or_update_issue(repo, diff, severity, token)
                if issue_url:
                    typer.echo(f"Drift issue: {issue_url}")
            except Exception as e:
                typer.echo(f"Warning: failed to create/update GitHub issue: {e}")
        else:
            typer.echo("Warning: GITHUB_REPOSITORY or GITHUB_TOKEN not set, skipping issue.")


def main():
    app()


if __name__ == "__main__":
    main()
