from dataclasses import dataclass, field
from pathlib import Path
from typing import Literal

import yaml


class ConfigValidationError(Exception):
    pass


@dataclass
class Role:
    name: str
    member_of: list[str]
    own_grants: list[dict]
    own_deny: list[dict]
    description: str | None

    def effective_grants(
        self, all_roles: dict[str, "Role"], _visited: set[str] = None
    ) -> list[dict]:
        if _visited is None:
            _visited = set()
        if self.name in _visited:
            raise ConfigValidationError(f"Circular member_of detected involving role '{self.name}'")
        _visited = _visited | {self.name}

        grants = list(self.own_grants)
        for parent_name in self.member_of:
            grants.extend(all_roles[parent_name].effective_grants(all_roles, _visited))
        return grants

    def effective_deny(self, all_roles: dict[str, "Role"], _visited: set[str] = None) -> list[dict]:
        if _visited is None:
            _visited = set()
        if self.name in _visited:
            raise ConfigValidationError(f"Circular member_of detected involving role '{self.name}'")
        _visited = _visited | {self.name}

        deny = list(self.own_deny)
        for parent_name in self.member_of:
            deny.extend(all_roles[parent_name].effective_deny(all_roles, _visited))
        return deny


@dataclass
class Grant:
    role: str
    object: str
    privilege: str
    source: Literal["config", "live"] = "config"
    is_wildcard: bool = False
    excluded_columns: list = field(default_factory=list)
    denied: bool = False
    denied_reason: str | None = None
    requires_force: bool = False
    requires_force_reason: str | None = None
    tag: str | None = None


@dataclass
class DesiredState:
    roles: list[Role]
    grants: list[Grant]


def _validate_top_level_shape(raw_config, source_file: str) -> None:
    if not isinstance(raw_config, dict):
        raise ConfigValidationError(
            f"{source_file}: expected a mapping at the top level, got {type(raw_config).__name__}"
        )

    if "version" not in raw_config:
        raise ConfigValidationError(f"{source_file}: missing required top-level key 'version'")

    if "roles" not in raw_config:
        raise ConfigValidationError(f"{source_file}: missing required top-level key 'roles'")

    if not isinstance(raw_config["roles"], dict) or not raw_config["roles"]:
        raise ConfigValidationError(f"{source_file}: 'roles' must be a non-empty mapping")

    for role_name, role_body in raw_config["roles"].items():
        if not isinstance(role_body, dict):
            raise ConfigValidationError(f"{source_file}: roles.{role_name} must be a mapping")
        if "grants" not in role_body:
            raise ConfigValidationError(
                f"{source_file}: roles.{role_name} is missing required key 'grants'"
            )
        if not isinstance(role_body["grants"], list):
            raise ConfigValidationError(f"{source_file}: roles.{role_name}.grants must be a list")

    if "tags" in raw_config:
        if not isinstance(raw_config["tags"], dict):
            raise ConfigValidationError(f"{source_file}: 'tags' must be a mapping")
        for tag_name, entries in raw_config["tags"].items():
            if not isinstance(entries, list):
                raise ConfigValidationError(f"{source_file}: tags.{tag_name} must be a list")
            for entry in entries:
                for key in ("schema", "table", "columns"):
                    if key not in entry:
                        raise ConfigValidationError(
                            f"{source_file}: tags.{tag_name} entry missing '{key}'"
                        )


def _validate_desired_state(roles: list[Role], grants: list[Grant]) -> None:
    role_names = [r.name for r in roles]
    if len(role_names) != len(set(role_names)):
        raise ConfigValidationError("Duplicate role names found in parsed roles")

    role_map = {r.name: r for r in roles}
    for role in roles:
        for parent in role.member_of:
            if parent not in role_map:
                raise ConfigValidationError(
                    f"Role '{role.name}' references missing parent role '{parent}'"
                )

    seen: dict[tuple[str, str, str], Grant] = {}
    for grant in grants:
        key = (grant.role, grant.object, grant.privilege)

        if key in seen:
            prev = seen[key]
            raise ConfigValidationError(
                "Duplicate grant detected: "
                f"role='{grant.role}', object='{grant.object}', privilege='{grant.privilege}'. "
                f"Previous={prev}, current={grant}"
            )

        if grant.denied and grant.excluded_columns:
            raise ConfigValidationError(
                f"Ambiguous grant state for role='{grant.role}', object='{grant.object}', "
                f"privilege='{grant.privilege}'"
            )

        seen[key] = grant


def load_policies(policy_dir: str = None) -> dict:
    if policy_dir is None:
        target_path = Path(__file__).resolve().parent.parent / "policies"
    else:
        target_path = Path(policy_dir)

    if target_path.is_file():
        if target_path.suffix.lower() not in (".yaml", ".yml"):
            raise ConfigValidationError(f"Invalid file extension for policy file: {target_path}")
        config_file = target_path

    elif target_path.is_dir():
        matches = list(target_path.glob("*.yml")) + list(target_path.glob("*.yaml"))

        if not matches:
            raise ConfigValidationError(
                f"No .yml or .yaml policy file found in directory: {target_path}"
            )

        config_file = matches[0]

    else:
        raise ConfigValidationError(f"Path does not exist: {target_path}")

    with config_file.open("r", encoding="utf-8") as f:
        raw_config = yaml.safe_load(f)

    _validate_top_level_shape(raw_config, source_file=str(config_file))

    return raw_config


def parse_roles(raw_config: dict) -> list[Role]:
    roles = []
    for role_name, role_body in raw_config["roles"].items():
        for parent in role_body.get("member_of", []):
            if parent not in raw_config["roles"]:
                raise ConfigValidationError(
                    f"roles.{role_name}.member_of references unknown role '{parent}'"
                )
        roles.append(
            Role(
                name=role_name,
                member_of=role_body.get("member_of", []),
                own_grants=role_body["grants"],
                own_deny=role_body.get("deny", []),
                description=role_body.get("description"),
            )
        )
    return roles


def parse_grants(raw_config, roles) -> list[Grant]:
    role_map = {r.name: r for r in roles}
    tags = raw_config.get("tags", {})

    result = []

    for role in roles:
        effective_grants = role.effective_grants(role_map)
        effective_deny = role.effective_deny(role_map)

        for entry in effective_grants:
            schema = entry["schema"]
            tables = entry["tables"]
            is_wildcard = tables == "all"
            table_list = [tables] if not is_wildcard else ["*"]
            if isinstance(tables, list):
                table_list = tables

            excluded_columns = []
            exclude_tag_name = None
            if "exclude_columns_tagged" in entry:
                for tag_name in entry["exclude_columns_tagged"]:
                    exclude_tag_name = tag_name
                    for tag_entry in tags.get(tag_name, []):
                        if tag_entry["schema"] == schema and (
                            is_wildcard or tag_entry["table"] in table_list
                        ):
                            excluded_columns.extend(tag_entry["columns"])

            for table in table_list:
                object_name = f"{schema}.{table}"

                for privilege in entry["privileges"]:
                    grant = Grant(
                        role=role.name,
                        object=object_name,
                        privilege=privilege,
                        source="config",
                        is_wildcard=is_wildcard,
                        excluded_columns=excluded_columns,
                        tag=exclude_tag_name,
                    )
                    result.append(grant)

        for deny_entry in effective_deny:
            deny_schema = deny_entry["schema"]
            deny_tables = deny_entry["tables"]
            deny_is_wildcard = deny_tables == "all"

            deny_columns = []
            deny_tag_name = None
            if "columns_tagged" in deny_entry:
                for tag_name in deny_entry["columns_tagged"]:
                    deny_tag_name = tag_name
                    for tag_entry in tags.get(tag_name, []):
                        if tag_entry["schema"] == deny_schema:
                            deny_columns.extend(tag_entry["columns"])

            for grant in result:
                if grant.role != role.name:
                    continue
                grant_schema = grant.object.split(".")[0]
                if grant_schema != deny_schema:
                    continue
                if deny_is_wildcard or grant.object == f"{deny_schema}.{deny_tables}":
                    if deny_columns:
                        grant.excluded_columns = list(
                            set(grant.excluded_columns) | set(deny_columns)
                        )
                        grant.tag = grant.tag or deny_tag_name
                    else:
                        grant.denied = True
                        grant.denied_reason = f"blocked by deny rule on schema '{deny_schema}'"

    return result


def build_desired_state(policy_dir: str = None) -> DesiredState:
    raw_config = load_policies(policy_dir)
    roles = parse_roles(raw_config=raw_config)
    grants = parse_grants(raw_config=raw_config, roles=roles)
    _validate_desired_state(roles, grants)
    return DesiredState(roles=roles, grants=grants)
