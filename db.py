import json
import sqlite3
import sys
from datetime import date
from pathlib import Path

# в собранном .exe данные лежат рядом с ним, а не внутри сборки
ROOT = Path(sys.executable).parent if getattr(sys, "frozen", False) \
    else Path(__file__).resolve().parent.parent
DATA_DIR = ROOT / "data"


class Database:
    def __init__(self):
        DATA_DIR.mkdir(exist_ok=True)
        old, path = DATA_DIR / "atelier.db", DATA_DIR / "lemi.db"
        if old.exists() and not path.exists():  # работы из первой сборки
            old.rename(path)
        self.con = sqlite3.connect(path)
        self.con.row_factory = sqlite3.Row
        self.con.execute("PRAGMA foreign_keys = ON")
        self.con.executescript("""
        CREATE TABLE IF NOT EXISTS collections(
            id INTEGER PRIMARY KEY, name TEXT NOT NULL, description TEXT DEFAULT '');
        CREATE TABLE IF NOT EXISTS works(
            id INTEGER PRIMARY KEY, name TEXT NOT NULL, draft INTEGER NOT NULL,
            data TEXT NOT NULL, thumb BLOB,
            collection_id INTEGER REFERENCES collections(id) ON DELETE SET NULL,
            updated TEXT DEFAULT CURRENT_TIMESTAMP);
        CREATE TABLE IF NOT EXISTS orders(
            id INTEGER PRIMARY KEY, client TEXT NOT NULL, contact TEXT, request TEXT,
            notes TEXT, deadline TEXT, price INTEGER, status TEXT, urgent INTEGER,
            work_id INTEGER REFERENCES works(id) ON DELETE SET NULL, position INTEGER);
        """)
        self.run("CREATE TABLE IF NOT EXISTS fabrics(id INTEGER PRIMARY KEY, name TEXT, "
                 "price REAL, meters REAL)")
        for table, column, kind in (("orders", "measures", "TEXT DEFAULT ''"),
                                    ("orders", "prepaid", "INTEGER DEFAULT 0"),
                                    ("works", "favorite", "INTEGER DEFAULT 0"),
                                    ("works", "tags", "TEXT DEFAULT ''"),
                                    ("works", "deleted", "INTEGER DEFAULT 0")):
            if column not in {r["name"] for r in self.con.execute(f"PRAGMA table_info({table})")}:
                self.run(f"ALTER TABLE {table} ADD COLUMN {column} {kind}")

    def daily_backup(self):
        """Одна копия в день, хранятся последние семь."""
        folder = DATA_DIR / "backups"
        folder.mkdir(exist_ok=True)
        today = folder / f"lemi-{date.today().isoformat()}.db"
        if not today.exists():
            self.backup(today)
        for old in sorted(folder.glob("lemi-*.db"))[:-7]:
            old.unlink()

    def backup(self, path):
        target = sqlite3.connect(path)
        with target:
            self.con.backup(target)
        target.close()

    def restore(self, path):
        """Возвращает False, если это не копия Lemi."""
        source = sqlite3.connect(path)
        try:
            tables = {r[0] for r in source.execute("SELECT name FROM sqlite_master")}
            if not {"works", "orders", "collections"} <= tables:
                return False
            source.backup(self.con)
            return True
        except sqlite3.DatabaseError:
            return False
        finally:
            source.close()

    def run(self, sql, *args):
        with self.con:
            return self.con.execute(sql, args).lastrowid

    def all(self, sql, *args):
        return self.con.execute(sql, args).fetchall()

    def one(self, sql, *args):
        return self.con.execute(sql, args).fetchone()

    def save_work(self, work_id, name, draft, data, thumb, collection_id):
        values = (name, int(draft), json.dumps(data), thumb, collection_id)
        if work_id is None:
            return self.run("INSERT INTO works(name,draft,data,thumb,collection_id) "
                            "VALUES(?,?,?,?,?)", *values)
        self.run("UPDATE works SET name=?,draft=?,data=?,thumb=?,collection_id=?,"
                 "updated=CURRENT_TIMESTAMP WHERE id=?", *values, work_id)
        return work_id
