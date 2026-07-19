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
            connection = psycopg2.connect(conn_string)
            connection.autocommit = False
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

    def list_tables(self, schema: str) -> list:
        query = """
            SELECT table_name FROM information_schema.tables
            WHERE table_schema = %s
        """

        cursor = self.conn.cursor()
        try:
            cursor.execute(query, (schema,))
            rows = cursor.fetchall()
        finally:
            cursor.close()

        return [row[0] for row in rows]

    def execute(self, sql: str, dry_run: bool) -> ExecutionResult:
        if dry_run:
            return ExecutionResult(
                success=True,
                statements_run=[sql],
                dry_run=True,
            )

        cursor = self.conn.cursor()
        try:
            cursor.execute(sql)
            return ExecutionResult(
                success=True,
                statements_run=[sql],
                dry_run=False,
            )
        except Exception as e:
            return ExecutionResult(
                success=False,
                statements_run=[],
                error=str(e),
                dry_run=False,
            )
        finally:
            cursor.close()

    def commit(self) -> None:
        self.conn.commit()

    def rollback(self) -> None:
        self.conn.rollback()
