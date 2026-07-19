from abc import ABC, abstractmethod
from dataclasses import dataclass


@dataclass
class ExecutionResult:
    success: bool
    statements_run: list
    error: str | None = None
    dry_run: bool = False


class DBAdapter(ABC):
    @abstractmethod
    def get_live_grants(self) -> list:
        raise NotImplementedError

    @abstractmethod
    def execute(self, sql: str, dry_run: bool) -> ExecutionResult:
        raise NotImplementedError

    @abstractmethod
    def commit(self) -> None:
        raise NotImplementedError

    @abstractmethod
    def rollback(self) -> None:
        raise NotImplementedError

    @abstractmethod
    def list_tables(self, schema: str) -> list:
        raise NotImplementedError
