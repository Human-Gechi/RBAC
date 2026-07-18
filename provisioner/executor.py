from provisioner.adapters.base import ExecutionResult
from provisioner.diff_engine import Diff
from provisioner.state_loader import Grant


def run(sql, adapter, dry_run=True) -> ExecutionResult:
    if dry_run:
        for statement in sql:
            print(statement)
        result = ExecutionResult(success=True, statements_run=sql, error=None, dry_run=True)
        return result
    else:
        try:
            for statement in sql:
                adapter.execute(statement)
            adapter.commit()
            result = ExecutionResult(success=True, statements_run=sql, error=None, dry_run=False)
            return result
        except Exception as e:
            adapter.rollback()
            return ExecutionResult(success=False, statements_run=sql, error=str(e), dry_run=False)


def _role_has_active_session(role, adapter) -> bool:
    try:
        query = """
            SELECT 1
            FROM pg_stat_activity
            WHERE usename = %s AND state = 'active'
            LIMIT 1;
        """
        cursor = adapter.conn.cursor()
        try:
            cursor = adapter.execute(query, (role,))

            result = cursor.fetchone()
        finally:
            cursor.close()

        return result is not None

    except Exception:
        return False


def _role_owns_objects(role: str, adapter) -> bool:
    try:
        query = """
            SELECT 1
            FROM pg_class c
            JOIN pg_roles r ON c.relowner = r.oid
            WHERE r.rolname = %s
            LIMIT 1;
        """

        cursor = adapter.conn.cursor()
        try:
            cursor = adapter.execute(query, (role,))

            result = cursor.fetchone()
        finally:
            cursor.close()

        return result is not None

    except Exception:
        return False


def _is_risky(grant: Grant, adapter) -> bool:
    try:
        if _role_owns_objects(grant.role, adapter) or _role_has_active_session(grant.role, adapter):
            return True
    except Exception:
        return False


def confirm_destructive(diff: Diff, adapter, force: bool) -> bool:
    count = 0
    risky_roles = []
    for revoke in diff.to_revoke:
        if _is_risky(grant=diff.to_revoke, adapter=adapter):
            count += 1

            reasons = []
            if _role_has_active_session(revoke.role, adapter):
                reasons.append("active session")
            if _role_owns_objects(revoke.role, adapter):
                reasons.append("owns database objects")

            risky_roles.append(f"- {revoke.role} ({', '.join(reasons)})")

    if count == 0:
        return True

    print("WARNING!!!\nDestructive operations detected on active/owning database roles!")
    for warning in risky_roles:
        print(warning)

    if force:
        print("Proceeding anyway because --force was specified.")
        return True
    else:
        print("Operation aborted. Use --force to override.")
        return False


def get_active_session_roles(adapter) -> set[str]:
    query = "SELECT DISTINCT usename FROM pg_stat_activity WHERE state = 'active';"
    cursor = adapter.conn.cursor()
    try:
        cursor.execute(query)
        rows = cursor.fetchall()
    finally:
        cursor.close()
    return {row[0] for row in rows}
