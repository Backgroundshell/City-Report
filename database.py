"""PostgreSQL support for the application's SQLite-style queries."""
import re
import sqlite3


class Row(dict):
    def __getitem__(self, key):
        return tuple(self.values())[key] if isinstance(key, int) else super().__getitem__(key)


def row_factory(cursor):
    names = [column.name for column in (cursor.description or ())]
    return lambda values: Row(zip(names, values))


class Cursor:
    def __init__(self, cursor, returning=False):
        self.cursor = cursor
        self.rowcount = cursor.rowcount
        self.lastrowid = cursor.fetchone()[0] if returning and cursor.rowcount else None

    def fetchone(self):
        return self.cursor.fetchone()

    def fetchall(self):
        return self.cursor.fetchall()

    def __iter__(self):
        return iter(self.cursor)


class Connection:
    def __init__(self, url):
        import psycopg
        self.connection = psycopg.connect(url, row_factory=row_factory)

    def execute(self, query, args=()):
        pragma = re.fullmatch(r"PRAGMA table_info\((\w+)\)", query.strip())
        if pragma:
            return self.execute(
                "SELECT ordinal_position AS cid,column_name AS name FROM information_schema.columns "
                "WHERE table_schema=current_schema() AND table_name=? ORDER BY ordinal_position",
                (pragma[1],),
            )
        if query.strip() == "BEGIN IMMEDIATE":
            query = "BEGIN"
        returning = bool(re.match(
            r"\s*INSERT INTO (users|categories|reports|audit_log|city_cases|city_messages)\b",
            query, re.IGNORECASE,
        ))
        query = query.replace("INTEGER PRIMARY KEY AUTOINCREMENT", "SERIAL PRIMARY KEY")
        query = query.replace("strftime('%s','now')", "EXTRACT(EPOCH FROM CURRENT_TIMESTAMP)")
        query = re.sub(r"\bREAL\b", "DOUBLE PRECISION", query)
        query = query.replace("%", "%%").replace("?", "%s")
        if returning:
            query = query.rstrip().rstrip(";") + " RETURNING id"
        try:
            return Cursor(self.connection.execute(query, args), returning)
        except Exception as error:
            import psycopg
            if isinstance(error, psycopg.Error):
                raise sqlite3.DatabaseError(str(error)) from error
            raise

    def executemany(self, query, parameters):
        for args in parameters:
            self.execute(query, args)

    def executescript(self, script):
        for statement in script.split(";"):
            if statement.strip():
                self.execute(statement)
        self.commit()

    def commit(self):
        self.connection.commit()

    def close(self):
        self.connection.close()

    def __enter__(self):
        return self

    def __exit__(self, kind, value, traceback):
        try:
            if kind is None:
                self.commit()
            else:
                self.connection.rollback()
        finally:
            self.close()
