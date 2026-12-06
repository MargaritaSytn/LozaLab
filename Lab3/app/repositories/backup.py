"""Whole-table reads and writes used by backups and restores.

Rows travel as JSON produced and parsed by PostgreSQL itself
(``row_to_json`` and ``json_populate_recordset``), so every column type —
enums, numerics, time zones, JSONB — is restored exactly as it was stored,
without type-by-type conversion code in Python.
"""

from collections.abc import Iterator, Sequence

from sqlalchemy import Table, text
from sqlalchemy.orm import Session

STREAM_CHUNK_ROWS = 1000


class TableDumpRepository:
    def __init__(self, db: Session) -> None:
        self.db = db

    def _quote(self, name: str) -> str:
        return self.db.get_bind().dialect.identifier_preparer.quote(name)

    def schema_revision(self) -> str | None:
        """Alembic revision of the database; a backup fits only the same schema."""
        return self.db.scalar(text("SELECT version_num FROM alembic_version"))

    def rows_as_json(self, table: Table) -> Iterator[str]:
        """Every row as one JSON object, streamed so a large table is never held in memory."""
        order = ", ".join(self._quote(column.name) for column in table.primary_key.columns)
        query = text(
            f"SELECT row_to_json(t)::text FROM {self._quote(table.name)} AS t ORDER BY {order}"
        )
        result = self.db.execute(
            query, execution_options={"stream_results": True, "yield_per": STREAM_CHUNK_ROWS}
        )
        yield from result.scalars()

    def truncate(self, tables: Sequence[Table]) -> None:
        names = ", ".join(self._quote(table.name) for table in tables)
        self.db.execute(text(f"TRUNCATE {names} RESTART IDENTITY CASCADE"))

    def insert_json_rows(self, table: Table, rows: Sequence[str]) -> None:
        """Insert rows given as JSON objects; missing keys become NULL."""
        name = self._quote(table.name)
        self.db.execute(
            text(
                f"INSERT INTO {name} "
                f"SELECT * FROM json_populate_recordset(NULL::{name}, CAST(:rows AS json))"
            ),
            {"rows": "[" + ",".join(rows) + "]"},
        )

    def reset_identity(self, table: Table, column: str) -> None:
        """Continue the identity sequence after the largest restored value."""
        self.db.execute(
            text(
                f"SELECT setval(pg_get_serial_sequence(:table, :column), "
                f"COALESCE(MAX({self._quote(column)}), 0) + 1, false) "
                f"FROM {self._quote(table.name)}"
            ),
            {"table": table.name, "column": column},
        )
