import re
import typing as t

from django.db.backends.base import introspection as base_introspection
from django.db.backends.sqlite3 import introspection as sqlite_introspection

INDEX_NAME_REGEX = re.compile(
    r'^CREATE\s+(?:UNIQUE\s+)?INDEX\s+(?:IF\s+NOT\s+EXISTS\s+)?("[^"]+"|\S+)',
    re.IGNORECASE,
)


class DatabaseIntrospection(sqlite_introspection.DatabaseIntrospection):
    # Turso keeps each AUTOINCREMENT counter in a table of its own, listed in
    # sqlite_master beside sqlite_sequence but not droppable.
    def get_table_list(self, cursor: t.Any) -> list[base_introspection.TableInfo]:
        cursor.execute("""
            SELECT name, type FROM sqlite_master
            WHERE type in ('table', 'view') AND NOT name='sqlite_sequence'
            AND name NOT LIKE '\\_\\_turso\\_internal\\_%' ESCAPE '\\'
            ORDER BY name""")
        return [
            base_introspection.TableInfo(row[0], row[1][0]) for row in cursor.fetchall()
        ]

    # Turso lowercases index names in sqlite_master and its index pragmas; the
    # CREATE INDEX statement keeps the name as declared.
    def get_constraints(self, cursor: t.Any, table_name: str) -> dict[str, t.Any]:
        constraints = super().get_constraints(cursor, table_name)
        cursor.execute(
            """
            SELECT name, sql FROM sqlite_master
            WHERE type = 'index' AND tbl_name = %s COLLATE NOCASE
            AND sql IS NOT NULL""",
            [table_name],
        )
        for stored_name, index_sql in cursor.fetchall():
            constraints[get_declared_index_name(index_sql)] = constraints.pop(
                stored_name
            )
        return constraints


def get_declared_index_name(index_sql: str) -> str:
    name: str = INDEX_NAME_REGEX.findall(index_sql)[0]
    return name.strip('"')
