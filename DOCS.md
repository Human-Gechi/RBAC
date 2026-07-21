## Walkthrough: role inheritance in action

A real example from this project's own history, showing the full loop — policy change → PR review → CI apply — end to end.

### Before

`interns` had its own narrow grants (`sandbox` schema, read-only), declared independently in `policies/config.yml`. `admin` did not include `interns` in its `member_of` list, so nothing `interns` was granted flowed through to `admin` automatically.

### The change

`admin`'s `member_of` was updated to include `interns`:

```yaml
admin:
  member_of: [analysts, finance, interns]
  grants: []
```

Because `admin`'s effective grants are resolved recursively through inheritance (`effective_grants()` walks every role listed in `member_of`), this single line change meant `admin` now inherits everything `interns` has — without redeclaring any of it directly on `admin`.

### What `plan` showed on the pull request

Opening a PR with this change triggered `plan.yml`, which computed the diff and posted it directly as a PR comment:

| Role | Object | Privilege |
|------|--------|-----------|
| `interns` | `sandbox.newthings` | SELECT |
| `admin` | `sandbox.newthings` | SELECT |
| `admin` | `sandbox.experiments` | SELECT |

Note `admin` picking up grants on `sandbox.newthings` and `sandbox.experiments` — access it never declared itself, entirely a result of the new inheritance relationship. This is exactly the diff a reviewer needs to see before approving: not just "what changed in the YAML," but "what this actually means for effective access."

### After merge — `apply` ran automatically in CI

```
Grants to add:
ROLE       OBJECT                 PRIVILEGE
admin      sandbox.experiments    SELECT
interns    sandbox.newthings      SELECT
admin      sandbox.newthings      SELECT

Applied successfully.
```

`apply.yml` fired on merge to `main`, re-computed the same diff against the live database, and executed it. No manual `GRANT` statements, no one running SQL by hand — the reviewed PR is what actually became the database's new state.

### Why this matters

This is the core value of declarative, inheritance-aware access control: a single `member_of` change had a real, non-obvious effect on `admin`'s access, and that effect was fully visible to a reviewer *before* it happened — not discovered after the fact by querying `information_schema.role_table_grants` and wondering why `admin` suddenly has more access than expected.