import os
import re
import time
import sqlite3
import psycopg
from psycopg.rows import dict_row


def _translate_sql(sql: str) -> str:
    # Convert SQLite '?' placeholders (outside single-quoted strings) to Postgres '%s'
    out = []
    in_str = False
    i = 0
    while i < len(sql):
        ch = sql[i]
        if ch == "'":
            if in_str and i + 1 < len(sql) and sql[i + 1] == "'":
                out.append("''")
                i += 2
                continue
            in_str = not in_str
            out.append(ch)
        elif ch == '?' and not in_str:
            out.append('%s')
        else:
            out.append(ch)
        i += 1
    s = ''.join(out)
    # Translate SQLite date(col, 'unixepoch', '+330 minutes') -> Postgres IST date
    s = re.sub(
        r"date\(([^,]+),\s*'unixepoch',\s*'\+330 minutes'\)",
        r"to_char(to_timestamp(\1) AT TIME ZONE 'Asia/Kolkata', 'YYYY-MM-DD')",
        s,
    )
    return s


def prepare_sql(sql: str, has_params: bool) -> str:
    # With parameters, psycopg reads % as a placeholder marker, so a literal %
    # (e.g. LIKE '%' || ? || '%') must be written %%. Without parameters it must not.
    sql = sql.strip()
    if has_params:
        sql = sql.replace('%', '%%')
    return _translate_sql(sql)


class DictRow(dict):
    """Supports both dict['col'] and row[0] positional access like sqlite3.Row."""
    def __init__(self, data: dict):
        super().__init__(data)
        self._vals = list(data.values())

    def __getitem__(self, key):
        if isinstance(key, int):
            return self._vals[key]
        return super().__getitem__(key)

    def __iter__(self):
        # Like sqlite3.Row: unpacking gives values (shop, cash = row), not column names.
        return iter(self._vals)

    def __len__(self):
        return len(self._vals)


class PgCursor:
    def __init__(self, rows: list[DictRow] | None = None, lastrowid: int | None = None):
        self._rows = rows or []
        self.lastrowid = lastrowid

    def fetchone(self):
        return self._rows[0] if self._rows else None

    def fetchall(self):
        return list(self._rows)

    def __iter__(self):
        return iter(self._rows)


class PgDB:
    is_postgres = True

    def __init__(self, dsn: str):
        self.dsn = dsn
        self._conn = None
        self._in_tx = False
        self._connect_with_retry()

    def _connect_with_retry(self, retries: int = 4):
        delay = 0.5
        for attempt in range(retries):
            try:
                if self._conn and not self._conn.closed:
                    return self._conn
                self._conn = psycopg.connect(self.dsn, row_factory=dict_row, connect_timeout=15)
                self._conn.autocommit = True
                return self._conn
            except psycopg.OperationalError:
                if attempt == retries - 1:
                    raise
                time.sleep(delay)
                delay = min(delay * 2, 4.0)

    @property
    def in_transaction(self) -> bool:
        return self._in_tx

    def __enter__(self):
        conn = self._connect_with_retry()
        if not self._in_tx:
            conn.autocommit = False
            self._in_tx = True
        return self

    def __exit__(self, exc_type, exc, tb):
        if not self._in_tx:
            return
        try:
            if exc_type:
                self.rollback()
            else:
                self.commit()
        finally:
            self._in_tx = False
            if self._conn and not self._conn.closed:
                self._conn.autocommit = True

    def commit(self):
        if self._conn and not self._conn.closed:
            self._conn.commit()
            if not self._in_tx:
                self._conn.autocommit = True

    def rollback(self):
        if self._conn and not self._conn.closed:
            self._conn.rollback()
            if not self._in_tx:
                self._conn.autocommit = True

    def execute(self, sql: str, params=()):
        pg_sql = prepare_sql(sql, bool(params))
        # Auto-append RETURNING id for inserts into serial-id tables
        needs_id = False
        m = re.match(r'^\s*INSERT\s+INTO\s+(customers|transactions|audit)\b', pg_sql, re.I)
        if m and not re.search(r'\bRETURNING\b', pg_sql, re.I):
            # Replace VALUES(NULL, ...) with VALUES(DEFAULT, ...)
            pg_sql = re.sub(r'\bVALUES\s*\(\s*NULL\s*,', 'VALUES(DEFAULT,', pg_sql, flags=re.I)
            pg_sql = pg_sql.rstrip(';') + ' RETURNING id'
            needs_id = True

        for attempt in range(3):
            try:
                conn = self._connect_with_retry()
                with conn.cursor() as cur:
                    cur.execute(pg_sql, tuple(params) if params else None)
                    if cur.description is not None:
                        rows = [DictRow(r) for r in cur.fetchall()]
                        last_id = rows[0]['id'] if (needs_id and rows) else None
                        return PgCursor(rows, lastrowid=last_id)
                    return PgCursor()
            except (psycopg.OperationalError, psycopg.InterfaceError):
                self._conn = None
                if attempt == 2 or self._in_tx:
                    raise
                time.sleep(0.5 * (attempt + 1))

    def executescript(self, script: str):
        conn = self._connect_with_retry()
        with conn.cursor() as cur:
            cur.execute(script)

    def close(self):
        if self._conn and not self._conn.closed:
            self._conn.close()
            self._conn = None


def init_postgres_schema(db: PgDB):
    db.executescript("""
    CREATE TABLE IF NOT EXISTS shop(name TEXT, cash INTEGER DEFAULT 1);
    CREATE TABLE IF NOT EXISTS shop_profiles(
        slug TEXT PRIMARY KEY,
        display_name TEXT,
        description TEXT,
        address TEXT,
        public_phone TEXT,
        published INTEGER DEFAULT 1
    );
    CREATE TABLE IF NOT EXISTS customers(
        id SERIAL PRIMARY KEY,
        name TEXT,
        lang TEXT,
        phone TEXT,
        consent INTEGER DEFAULT 0,
        consent_at DOUBLE PRECISION
    );
    CREATE TABLE IF NOT EXISTS transactions(
        id SERIAL PRIMARY KEY,
        customer_id INTEGER,
        type TEXT,
        amount INTEGER,
        created_at DOUBLE PRECISION,
        previous INTEGER,
        version INTEGER
    );
    CREATE TABLE IF NOT EXISTS audit(
        id SERIAL PRIMARY KEY,
        ts DOUBLE PRECISION,
        actor TEXT,
        event TEXT,
        customer_id INTEGER,
        entry_id INTEGER,
        detail TEXT
    );
    CREATE INDEX IF NOT EXISTS history ON audit(entry_id, id);
    CREATE TABLE IF NOT EXISTS messages(
        token TEXT PRIMARY KEY,
        entry_id INTEGER,
        customer_id INTEGER,
        sent DOUBLE PRECISION,
        body TEXT
    );
    CREATE TABLE IF NOT EXISTS sessions(
        sid TEXT PRIMARY KEY,
        state_json TEXT,
        updated_at DOUBLE PRECISION
    );
    CREATE OR REPLACE VIEW book AS
        SELECT t.*, a.event AS status, a.detail
        FROM transactions t
        JOIN audit a ON a.id = (
            SELECT max(id) FROM audit
            WHERE entry_id = t.id AND event NOT IN ('SENT', 'RATE_LIMIT', 'RESENT_REQUEST')
        );
    CREATE OR REPLACE FUNCTION prevent_mutation() RETURNS trigger AS $$
    BEGIN
        RAISE EXCEPTION 'immutable';
    END;
    $$ LANGUAGE plpgsql;
    """)
    for table in ('transactions', 'audit', 'messages'):
        db.executescript(f"""
        DROP TRIGGER IF EXISTS {table}_immutable ON {table};
        CREATE TRIGGER {table}_immutable
        BEFORE UPDATE OR DELETE ON {table}
        FOR EACH ROW EXECUTE FUNCTION prevent_mutation();
        """)
