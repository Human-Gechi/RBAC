from provisioner.diff_engine import Diff
from provisioner.state_loader import Grant


def _quote_ident(name: str) -> str:
    return '"' + name.replace('"', '""') + '"'


def _quote_object(object_: str) -> str:
    return ".".join(_quote_ident(part) for part in object_.split("."))


def render_grant(grant: Grant) -> str:
    privilege = grant.privilege
    object_ = _quote_object(grant.object)  # schema.table
    role = _quote_ident(grant.role)
    return f"GRANT {privilege} ON {object_} TO {role};"


def render_revoke(grant: Grant) -> str:
    privilege = grant.privilege
    object_ = _quote_object(grant.object)
    role = _quote_ident(grant.role)
    return f"REVOKE {privilege} ON {object_} FROM {role};"


def render(diff: Diff) -> list[str]:
    sql_statements = []

    for grant in diff.to_revoke:
        sql_statements.append(render_revoke(grant))

    for grant in diff.to_grant:
        sql_statements.append(render_grant(grant))

    return sql_statements
