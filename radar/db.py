"""本地 SQLite 数据库。所有数据只存在本机。"""
import json
import os
import sqlite3
from datetime import datetime, timezone

JSON_FIELDS = {"authors", "metrics", "tags", "extra", "repo", "momentum", "novelty", "triage",
               "research", "analysis", "scores", "people", "flags"}

SCHEMA = """
CREATE TABLE IF NOT EXISTS items (
    id TEXT PRIMARY KEY,
    source TEXT, title TEXT, url TEXT, description TEXT,
    authors TEXT, github_repo TEXT, created_at TEXT, first_seen TEXT, last_seen TEXT,
    metrics TEXT, tags TEXT, extra TEXT,
    sector TEXT, sector_hits REAL, filtered TEXT,
    repo TEXT, momentum TEXT, novelty TEXT, triage TEXT, research TEXT, analysis TEXT,
    scores TEXT, people TEXT, flags TEXT,
    final_score REAL, tier TEXT, analyzed_at TEXT
);
CREATE TABLE IF NOT EXISTS snapshots (item_id TEXT, date TEXT, metrics TEXT, PRIMARY KEY (item_id, date));
CREATE TABLE IF NOT EXISTS people (key TEXT PRIMARY KEY, data TEXT, updated_at TEXT);
CREATE TABLE IF NOT EXISTS trends (date TEXT, sector TEXT, data TEXT, PRIMARY KEY (date, sector));
CREATE TABLE IF NOT EXISTS outcomes (item_id TEXT, checked_at TEXT, data TEXT, PRIMARY KEY (item_id, checked_at));
CREATE INDEX IF NOT EXISTS idx_items_seen ON items(first_seen);
CREATE INDEX IF NOT EXISTS idx_items_repo ON items(github_repo);
"""


def now_iso():
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def today():
    return datetime.now().strftime("%Y-%m-%d")


class DB:
    def __init__(self, path):
        os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
        self.conn = sqlite3.connect(path)
        self.conn.row_factory = sqlite3.Row
        self.conn.executescript(SCHEMA)

    # ---------- items ----------
    def _decode(self, row):
        if row is None:
            return None
        d = dict(row)
        for k in JSON_FIELDS:
            if k in d and d[k] is not None:
                try:
                    d[k] = json.loads(d[k])
                except (TypeError, ValueError):
                    pass
        return d

    def get(self, item_id):
        return self._decode(self.conn.execute("SELECT * FROM items WHERE id=?", (item_id,)).fetchone())

    def query(self, where="1=1", params=()):
        rows = self.conn.execute(f"SELECT * FROM items WHERE {where}", params).fetchall()
        return [self._decode(r) for r in rows]

    def upsert_item(self, item):
        """新条目插入；已有条目更新热度指标和最后出现时间，保留首次发现时间和已有分析。"""
        ts = now_iso()
        old = self.get(item["id"])
        if old:
            metrics = {**(old.get("metrics") or {}), **(item.get("metrics") or {})}
            extra = {**(old.get("extra") or {}), **(item.get("extra") or {})}
            self.update(item["id"], metrics=metrics, extra=extra, last_seen=ts,
                        description=item.get("description") or old.get("description"),
                        github_repo=item.get("github_repo") or old.get("github_repo"))
            new = False
        else:
            row = {
                "id": item["id"], "source": item["source"], "title": item.get("title", ""),
                "url": item.get("url", ""), "description": item.get("description", ""),
                "authors": item.get("authors", []), "github_repo": item.get("github_repo"),
                "created_at": item.get("created_at"), "first_seen": ts, "last_seen": ts,
                "metrics": item.get("metrics", {}), "tags": item.get("tags", []), "extra": item.get("extra", {}),
            }
            cols = ",".join(row)
            self.conn.execute(
                f"INSERT INTO items ({cols}) VALUES ({','.join('?' * len(row))})",
                [json.dumps(v, ensure_ascii=False) if k in JSON_FIELDS else v for k, v in row.items()],
            )
            new = True
        if item.get("metrics"):
            self.conn.execute(
                "INSERT OR REPLACE INTO snapshots VALUES (?,?,?)",
                (item["id"], today(), json.dumps(item["metrics"])),
            )
        return new

    def update(self, item_id, **fields):
        if not fields:
            return
        sets = ",".join(f"{k}=?" for k in fields)
        vals = [json.dumps(v, ensure_ascii=False) if k in JSON_FIELDS and v is not None else v
                for k, v in fields.items()]
        self.conn.execute(f"UPDATE items SET {sets} WHERE id=?", vals + [item_id])

    def commit(self):
        self.conn.commit()

    # ---------- people / trends / outcomes ----------
    def get_person(self, key, max_age_days=7):
        row = self.conn.execute("SELECT data, updated_at FROM people WHERE key=?", (key,)).fetchone()
        if not row:
            return None
        age = datetime.now(timezone.utc) - datetime.fromisoformat(row["updated_at"])
        return json.loads(row["data"]) if age.days < max_age_days else None

    def save_person(self, key, data):
        self.conn.execute("INSERT OR REPLACE INTO people VALUES (?,?,?)",
                          (key, json.dumps(data, ensure_ascii=False), now_iso()))

    def save_trend(self, sector, data):
        self.conn.execute("INSERT OR REPLACE INTO trends VALUES (?,?,?)",
                          (today(), sector, json.dumps(data, ensure_ascii=False)))

    def last_trend(self, sector, before):
        row = self.conn.execute("SELECT data FROM trends WHERE sector=? AND date<? ORDER BY date DESC LIMIT 1",
                                (sector, before)).fetchone()
        return json.loads(row["data"]) if row else None

    def save_outcome(self, item_id, data):
        self.conn.execute("INSERT OR REPLACE INTO outcomes VALUES (?,?,?)",
                          (item_id, today(), json.dumps(data, ensure_ascii=False)))
