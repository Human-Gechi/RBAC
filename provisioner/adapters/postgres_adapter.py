import psycopg2

from provisioner.adapters.base import DBAdapter


class PostgresAdapter(DBAdapter):
    def __init__(self, conn_string: str = None):
        super().__init__()
        self.conn = None
        if conn_string:
            self.conn = self.connect(conn_string)

    def connect(self, conn_string: str):
        try:
            connection = psycopg2.connect(conn_string, autocommit=False)

            self.conn = connection
            return connection

        except psycopg2.OperationalError as e:
            print("A connection error occurred:", e)
            raise e

    def get_live_grants(self):
        query = "SELECT * FROM information_schema.role_table_grants WHERE table_schema NOT IN ('pg_catalog', 'information_schema')"
        pass
