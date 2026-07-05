# GitOps RBAC Provisioner

Declarative access control for data warehouses. Define roles and grants
as YAML in `policies/`, and let the tool reconcile your database to match
- the same plan/apply model as Terraform, but for GRANT/REVOKE.

## Quickstart

```bash
docker compose -f docker/docker-compose.yml up -d
cp .env.example .env
pip install -r requirements.txt

python -m provisioner.cli plan --config policies/
python -m provisioner.cli apply --config policies/ --apply
```
"# RBAC" 
