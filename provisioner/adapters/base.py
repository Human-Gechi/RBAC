from abc import ABC, abstractclassmethod

from provisioner.state_loader import Grant


class DBAdapter(ABC):
    @abstractclassmethod
    def get_live_grants(self) -> list[Grant]:
        pass

    @abstractclassmethod
    def execute(self, sql: str, dry_run: bool):
        pass
