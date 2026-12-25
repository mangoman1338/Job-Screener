"""Pipeline: fetch all sources -> score -> store -> notify.
Usage: python run.py [--config config.yaml] [--db jobs.db] [--digest] [--baseline] [--dry-run]
  every run  : instant alerts for new top-tier (S) postings
  --digest   : also send one digest of the remaining pending postings"""
import argparse, json, os, sys
sys.path.insert(0, os.path.dirname(__file__))
import scorer as S, db as DB, sources_ats as ATS, sources_generic as GEN, sources_arbeitsagentur as AA, notify as N
from http_client import Http

def collect(cfg, http, con, call_llm=None):
    postings, errors = [], []
    src = cfg["sources"]
    jobs = ([("greenhouse", s, ATS.greenhouse) for s in src["ats_boards"].get("greenhouse", [])] +
            [("lever", s, ATS.lever) for s in src["ats_boards"].get("lever", [])] +
            [("personio", s, ATS.personio) for s in src["ats_boards"].get("personio", [])])
    for kind, slug, fn in jobs:
        try: postings += fn(http, slug)
        except Exception as e: errors.append(f"{kind}:{slug}: {e}")
    stats = {"llm_calls": 0, "pages": 0, "skipped": 0}
    for url in src.get("extra_career_urls", []):
        try: postings += GEN.scrape(http, con, cfg, url, call_llm, stats=stats)
        except Exception as e: errors.append(f"web:{url}: {e}")
    if src.get("arbeitsagentur", {}).get("enabled"):
        p, e, st = AA.fetch(http, con, cfg)
        postings += p; errors += e; stats["arbeitsagentur"] = st
    return postings, errors, stats

def process(con, cfg, postings):
    counts = {"new": 0, "changed": 0, "unchanged": 0, "excluded": 0}
    for p in postings:
        res = S.score_posting(p, cfg)
        state = DB.upsert(con, p, res)
        counts[state] += 1
        if res["tier"] == "EXCLUDED": counts["excluded"] += 1
    return counts

def _wants(recipient_tags, row):
    return not recipient_tags or bool(recipient_tags & set(json.loads(row["tags"] or "[]")))

def _deliver(sender, recipients, rows, header=None, one_per_row=False):
    """Send rows to every recipient whose tags match. Returns ids delivered to >= 1 recipient."""
    delivered = set()
    for name, target, tags in recipients:
        mine = [r for r in rows if _wants(tags, r)]
        if not mine: continue
        blocks = [N.fmt(r) for r in mine]
        msgs = blocks if one_per_row else N.chunk(([header] if header else []) + blocks)
        ok = all([sender.send(name, target, m) for m in msgs])
        if ok: delivered |= {r["id"] for r in mine}
    return delivered

def notify(con, cfg, sender, recipients, digest=False, errors=(), instant=True):
    nt = cfg["notifications"]
    sent = {"instant": 0, "digest": 0}
    if instant and nt["instant_alert"]["enabled"]:
        rows = DB.pending(con, nt["instant_alert"]["min_tier"])
        done = _deliver(sender, recipients, rows, one_per_row=True)
        DB.mark_notified(con, done); sent["instant"] = len(done)
    if digest:
        d = nt["digest"]
        rows = DB.pending(con, d["min_tier"])[: d["max_items"]]
        header = f"Daily job digest: {len(rows)} new match(es)" + (f" | {len(errors)} source(s) failed" if errors else "")
        if rows or errors:
            done = _deliver(sender, recipients, rows, header=header) if rows else set()
            if not rows:
                for name, target, _ in recipients: sender.send(name, target, header + "\n" + "\n".join(errors[:5]))
            DB.mark_notified(con, done); sent["digest"] = len(done)
    return sent

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--config", default=os.path.join(os.path.dirname(__file__), "config.yaml"))
    ap.add_argument("--db", default="jobs.db")
    ap.add_argument("--digest", action="store_true")
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--baseline", action="store_true",
                    help="first run: send ONE digest of the best current matches, mark everything else as seen")
    a = ap.parse_args()
    cfg = S.load_config(a.config)
    os.makedirs(os.path.dirname(os.path.abspath(a.db)), exist_ok=True)
    con = DB.connect(a.db)
    lim = cfg["limits"]
    http = Http(lim["user_agent"], lim["max_requests_per_domain_per_minute"], lim["respect_robots_txt"])
    postings, errors, stats = collect(cfg, http, con, GEN.gemini_caller(cfg))
    print("fetched", len(postings), "postings;", process(con, cfg, postings), stats)
    for e in errors: print("ERROR", e)
    sender, recipients = (N.DryRunSender(), [("dry-run", "-", set())]) if a.dry_run else N.build(cfg)
    if a.baseline:
        sent = notify(con, cfg, sender, recipients, digest=True, errors=errors, instant=False)
        if sent["digest"]:
            DB.mark_notified(con, [x["id"] for x in DB.pending(con, "D")])
        print("baseline:", sent)
    else:
        print("sent:", notify(con, cfg, sender, recipients, a.digest, errors))

if __name__ == "__main__":
    main()
