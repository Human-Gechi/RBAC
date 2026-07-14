import psycopg2

from provisioner.adapters.base import DBAdapter, ExecutionResult
from provisioner.state_loader import Grant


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

    def get_live_grants(self) -> list:
        query = """
            SELECT grantee, table_schema, table_name, privilege_type
            FROM information_schema.role_table_grants
            WHERE table_schema NOT IN ('pg_catalog', 'information_schema')
        """

        cursor = self.conn.cursor()
        try:
            cursor.execute(query)
            rows = cursor.fetchall()
        finally:
            cursor.close()

        grants = []
        for grantee, table_schema, table_name, privilege_type in rows:
            grants.append(
                Grant(
                    role=grantee,
                    object=f"{table_schema}.{table_name}",
                    privilege=privilege_type,
                    source="live",
                )
            )

        return grants

    def execute(self, sql: str, dry_run: bool) -> ExecutionResult:
        if dry_run:
            return ExecutionResult(success=True, statements_run=[sql])

        cursor = self.conn.cursor()
        try:
            cursor.execute(sql)
            self.conn.commit()
            return ExecutionResult(success=True, statements_run=[sql])
        except Exception as e:
            self.conn.rollback()
            return ExecutionResult(success=False, statements_run=[], error=str(e))
        finally:
            cursor.close()
