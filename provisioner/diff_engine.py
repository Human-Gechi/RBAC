from dataclasses import dataclass, field, replace
from provisioner.state_loader import Grant
from enum import Enum

@dataclass
class Diff:
    to_grant: list[Grant] = field(default_factory=list)
    to_revoke: list[Grant] = field(default_factory=list)    

class pii(Enum):
    WARNING = "WARNING"
    CRITICAL = "CRITICAL"
    INFO = "INFO"

def compute_diff(desired, live) -> Diff:
    desired_map = {}
    live_map = {}

    for grant in desired:
        key = (grant.role, grant.object, grant.privilege)
        desired_map[key] = grant
    
    for grant in live:
        key = (grant.role, grant.object, grant.privilege)
        live_map[key] = grant
    
    to_add_keys = desired_map.keys() - live_map.keys()

    to_remove_keys = live_map.keys() - desired_map.keys()
    
    grants_to_add = [desired_map[key] for key in to_add_keys]
    grants_to_remove = [live_map[key] for key in to_remove_keys]
    
    return Diff(to_grant=grants_to_add, to_revoke=grants_to_remove)

def filter_unmanaged(diff: Diff, managed_roles) -> Diff:
    managed_roles = set(managed_roles)  
    kept_grants = [g for g in diff.to_grant if g.role in managed_roles]

    kept_revokes = []
    filtered_out = []
    for g in diff.to_revoke:
        if g.role in managed_roles:
            kept_revokes.append(g)
        else:
            filtered_out.append(g)  

    return Diff(to_grant=kept_grants, to_revoke=kept_revokes)

def _managed_schemas(role: str, config: dict, _seen: set[str] = None) -> set[str]:
    _seen = _seen or set()
    if role in _seen:
        return set() 
    _seen.add(role)

    role_cfg = config["roles"].get(role, {})
    schemas = {g["schema"] for g in role_cfg.get("grants", [])}

    for parent in role_cfg.get("member_of", []):
        schemas |= _managed_schemas(parent, config, _seen)

    return schemas


def apply_safeguards(diff: Diff, config: dict, active_session_roles: set[str],) -> tuple[Diff, list[Grant]]:
    safe_revokes = []
    blocked_revokes = []

    for revoke in diff.to_revoke:
        role_schemas = _managed_schemas(revoke.role, config)
        revoke_schema = revoke.object.split(".")[0] 

        if revoke_schema in role_schemas:
            blocked_revokes.append(revoke)  
        else:
            safe_revokes.append(revoke)

    final_revokes = []
    for revoke in safe_revokes:
        if revoke.role in active_session_roles:
            final_revokes.append(replace(revoke, requires_force=True))
        else:
            final_revokes.append(revoke)

    new_diff = Diff(to_grant=diff.to_grant, to_revoke=final_revokes)
    return new_diff, blocked_revokes

def classify_severity(diff: Diff, tags: dict) -> str:
    pii_objects = set()
    for entry in tags["pii"]:
        schema = entry["schema"]
        table = entry["table"]
        combined = f"{schema}.{table}"
        pii_objects.add(combined)

    found_pii = False
    for grant in diff.to_grant:
        if grant.object in pii_objects:
            found_pii = True
            break

    if not found_pii:
        for grant in diff.to_revoke:
            if grant.object in pii_objects:
                found_pii = True
                break
    
    if found_pii:
        return pii.CRITICAL
    elif diff.to_grant or diff.to_revoke:
        return pii.WARNING
    else:
        return pii.INFO

def summarize(diff: Diff) -> str:
    lines = []

    if diff.to_grant:
        lines.append("Grants to add:")
        lines.append(f"{'ROLE':<20}{'OBJECT':<30}{'PRIVILEGE':<12}")
        for g in diff.to_grant:
            lines.append(f"{g.role:<20}{g.object:<30}{g.privilege:<12}")
        lines.append("")

    if diff.to_revoke:
        lines.append("Revokes:")
        lines.append(f"{'ROLE':<20}{'OBJECT':<30}{'PRIVILEGE':<12}{'FORCE?':<8}")
        for g in diff.to_revoke:
            force_flag = "yes" if getattr(g, "requires_force", False) else ""
            lines.append(f"{g.role:<20}{g.object:<30}{g.privilege:<12}{force_flag:<8}")
        lines.append("")

    if not diff.to_grant and not diff.to_revoke:
        lines.append("No changes.")

    return "\n".join(lines)