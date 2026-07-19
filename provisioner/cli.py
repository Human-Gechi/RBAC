import typer

from provisioner import diff_engine, executor, sql_generator, state_loader
from provisioner.adapters.postgres_adapter import PostgresAdapter

app = typer.Typer()


def _build_diff(config: str, conn_string: str):
    raw_config = state_loader.load_policies(config)
    desired = state_loader.build_desired_state(config)
    managed_roles = list(raw_config["roles"].keys())

    adapter = PostgresAdapter(conn_string)
    live = adapter.get_live_grants()
    active_session_roles = executor.get_active_session_roles(adapter)

    diff = diff_engine.compute_diff(desired.grants, live)
    diff = diff_engine.filter_unmanaged(diff, managed_roles)
    diff, blocked = diff_engine.apply_safeguards(diff, raw_config, active_session_roles)

    diff = diff_engine.expand_wildcards(diff, adapter)

    return diff, blocked, adapter


def _report_blocked(blocked):
    if blocked:
        typer.echo(
            "The following revokes were blocked (i.e would remove a role's own schema access):"
        )
        for grant in blocked:
            typer.echo(f"  - {grant.role} on {grant.object} ({grant.privilege})")


@app.command()
def plan(
    config: str = typer.Option(..., "--config", help="Path to policies directory"),
    conn_string: str = typer.Option(..., "--conn-string", help="Database connection string"),
):
    diff, blocked, adapter = _build_diff(config, conn_string)

    _report_blocked(blocked)
    typer.echo(diff_engine.summarize(diff))

    sql = sql_generator.render(diff)
    executor.run(sql, adapter, dry_run=True)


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


def main():
    app()


if __name__ == "__main__":
    main()
