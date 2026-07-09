from provisioner.adapters.base import DBAdapter


class PostgresAdapter(DBAdapter):
    def connect(self, conn_string: str):
        pass
