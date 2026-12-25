"""SQLite store: dedup, change detection, notification state."""
import sqlite3, hashlib, json, datetime

SCHEMA = """
CREATE TABLE IF NOT EXISTS postings (
  id INTEGER PRIMARY KEY,
  source TEXT NOT NULL, external_id TEXT NOT NULL,
  company TEXT, title TEXT, location TEXT, url TEXT, description TEXT,
  content_hash TEXT, first_seen TEXT, last_seen TEXT,
  score INTEGER, tier TEXT, tags TEXT, reasons TEXT, flags TEXT,
  notified INTEGER DEFAULT 0, status TEXT DEFAULT 'new',
  UNIQUE(source, external_id)
);
CREATE TABLE IF NOT EXISTS pages (url TEXT PRIMARY KEY, content_hash TEXT, last_checked TEXT);
CREATE TABLE IF NOT EXISTS usage (day TEXT, key TEXT, n INTEGER DEFAULT 0, PRIMARY KEY(day, key));
CREATE TABLE IF NOT EXISTS companies (
  id INTEGER PRIMARY KEY, name TEXT, source_type TEXT, slug TEXT, url TEXT,
  last_checked TEXT, UNIQUE(source_type, slug)
);
"""

def connect(path="jobs.db"):
    con = sqlite3.connect(path); con.row_factory = sqlite3.Row
    con.executescript(SCHEMA); return con

def content_hash(p):
    return hashlib.sha256((p.get("title","") + p.get("description","")).encode()).hexdigest()

def upsert(con, p, res):
    now = datetime.datetime.now().isoformat(timespec="seconds")
    h = content_hash(p)
    row = con.execute("SELECT id, content_hash FROM postings WHERE source=? AND external_id=?",
                      (p["source"], p["external_id"])).fetchone()
    vals = (p.get("company"), p["title"], p.get("location"), p.get("url"), p.get("description"), h,
            res["score"], res["tier"], json.dumps(res["tags"]), json.dumps(res["reasons"], ensure_ascii=False),
            json.dumps(res["flags"]))
    if row is None:
        con.execute("""INSERT INTO postings (company,title,location,url,description,content_hash,score,tier,tags,reasons,flags,
                       source,external_id,first_seen,last_seen) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                    vals + (p["source"], p["external_id"], now, now))
        con.commit(); return "new"
    state = "changed" if row["content_hash"] != h else "unchanged"
    if state == "changed":
        con.execute("""UPDATE postings SET company=?,title=?,location=?,url=?,description=?,content_hash=?,score=?,tier=?,
                       tags=?,reasons=?,flags=?,last_seen=? WHERE id=?""", vals + (now, row["id"]))
    else:
        con.execute("UPDATE postings SET last_seen=? WHERE id=?", (now, row["id"]))
    con.commit(); return state

def pending(con, min_tier="C", order="ABCDS"):
    ranks = {"S": 0, "A": 1, "B": 2, "C": 3, "D": 4}
    allowed = [t for t, r in ranks.items() if r <= ranks[min_tier]]
    q = ",".join("?" * len(allowed))
    return con.execute(f"SELECT * FROM postings WHERE notified=0 AND tier IN ({q}) ORDER BY score DESC", allowed).fetchall()

def mark_notified(con, ids):
    con.executemany("UPDATE postings SET notified=1 WHERE id=?", [(i,) for i in ids]); con.commit()

def page_changed(con, url, text):
    h = hashlib.sha256(text.encode()).hexdigest()
    row = con.execute("SELECT content_hash FROM pages WHERE url=?", (url,)).fetchone()
    now = datetime.datetime.now().isoformat(timespec="seconds")
    con.execute("INSERT INTO pages(url,content_hash,last_checked) VALUES(?,?,?) "
                "ON CONFLICT(url) DO UPDATE SET content_hash=excluded.content_hash,last_checked=excluded.last_checked",
                (url, h, now))
    con.commit()
    return row is None or row["content_hash"] != h

def bump_usage(con, key):
    day = datetime.date.today().isoformat()
    con.execute("INSERT INTO usage(day,key,n) VALUES(?,?,1) ON CONFLICT(day,key) DO UPDATE SET n=n+1", (day, key))
    con.commit()
    return con.execute("SELECT n FROM usage WHERE day=? AND key=?", (day, key)).fetchone()["n"]
