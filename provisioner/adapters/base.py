from abc import ABC, abstractmethod
from dataclasses import dataclass
from typing import Optional

@dataclass
class ExecutionResult:
    success: bool
    statements_run: list
    error: Optional[str] = None
    dry_run: bool


class DBAdapter(ABC):
    @abstractmethod
    def get_live_grants(self) -> list:
        raise NotImplementedError

    @abstractmethod
    def execute(self, sql: str, dry_run: bool) -> ExecutionResult:
        raise NotImplementedError
