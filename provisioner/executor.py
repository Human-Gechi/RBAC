from provisioner.adapters.base import ExecutionResult
from provisioner.diff_engine import Diff

def run(sql, adapter, dry_run=True) -> ExecutionResult:
    if dry_run:
        for statement in sql:
            print(statement)
        result = ExecutionResult(
            success=True,
            statements_run=sql,
            error=None,
            dry_run=True
        )
        return result
    else:
        try:
            for statement in sql:
                adapter.execute(statement)
            adapter.commit()
            result = ExecutionResult(
            success=True,
            statements_run=sql,
            error=None,
            dry_run=False
            )
            return result
        except Exception as e:
            adapter.rollback()
            return ExecutionResult(
                success=False,
                statements_run=sql,
                error=str(e),
                dry_run=False
            )
def confirm_destructive(diff: Diff) -> bool:
    pass
        