from __future__ import annotations

import sys
import types
import unittest


clickhouse_connect = types.ModuleType("clickhouse_connect")
clickhouse_connect.get_client = lambda **kwargs: None
clickhouse_driver = types.ModuleType("clickhouse_connect.driver")
clickhouse_exceptions = types.ModuleType("clickhouse_connect.driver.exceptions")


class ClickHouseError(Exception):
    pass


clickhouse_exceptions.ClickHouseError = ClickHouseError
sys.modules.setdefault("clickhouse_connect", clickhouse_connect)
sys.modules.setdefault("clickhouse_connect.driver", clickhouse_driver)
sys.modules.setdefault("clickhouse_connect.driver.exceptions", clickhouse_exceptions)

from clickhouse_worker.client import (
    DEFAULT_MAX_EXECUTION_TIME_SECONDS,
    ClickHouseQueryError,
    execute_sql,
)


class FakeEmptyResult:
    column_names = ["id"]
    result_rows = []

    @property
    def first_row(self):
        raise IndexError("list index out of range")


class FakeClient:
    closed = False

    def query(self, sql, settings=None):
        self.sql = sql
        self.settings = settings
        return FakeEmptyResult()

    def close(self):
        self.closed = True


class ExecuteSqlTests(unittest.TestCase):
    def test_empty_result_returns_dataframe_with_column_names(self):
        client = FakeClient()

        df = execute_sql("SELECT id FROM empty_table", client_factory=lambda: client)

        self.assertEqual(df.columns.tolist(), ["id"])
        self.assertEqual(df.to_dict("records"), [])
        self.assertTrue(client.closed)

    def test_select_is_stopped_by_the_server_before_the_gateway_timeout(self):
        client = FakeClient()

        execute_sql("SELECT 1", client_factory=lambda: client)

        self.assertEqual(
            client.settings, {"max_execution_time": DEFAULT_MAX_EXECUTION_TIME_SECONDS}
        )
        self.assertLess(DEFAULT_MAX_EXECUTION_TIME_SECONDS, 180)

    def test_gateway_timeout_errors_say_to_narrow_the_query(self):
        for server_error in (
            "Code: 159. DB::Exception: Timeout exceeded: elapsed 170001 ms (TIMEOUT_EXCEEDED)",
            "Code: 216. DB::Exception: Query with id = x is already running. "
            "(QUERY_WITH_SAME_ID_IS_ALREADY_RUNNING)",
        ):
            class FailingClient(FakeClient):
                def query(self, sql, settings=None):
                    raise ClickHouseError(server_error)

            with self.assertRaises(ClickHouseQueryError) as raised:
                execute_sql("SELECT 1", client_factory=FailingClient)
            self.assertIn("narrow it", str(raised.exception))


if __name__ == "__main__":
    unittest.main()
