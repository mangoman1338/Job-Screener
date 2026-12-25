import sys, os, json, base64
sys.path.insert(0, os.path.dirname(__file__))
import scorer as S, db as DB, run as R, sources_arbeitsagentur as AA

HIT = lambda ref, titel: {"refnr": ref, "titel": titel, "arbeitgeber": "Lernwerk GmbH",
                          "arbeitsort": {"ort": "Hamburg", "region": "Hamburg", "land": "Deutschland"}}
SEARCH = {"E-Learning": [HIT("10000-1-S", "E-Learning Entwickler (m/w/d)"), HIT("10000-2-S", "Sales Manager E-Learning (m/w/d)")],
          "Lerndesigner": [HIT("10000-1-S", "E-Learning Entwickler (m/w/d)"), HIT("10000-3-S", "Lerndesigner (m/w/d)")]}
DETAIL = {"10000-1-S": {"titel": "E-Learning Entwickler (m/w/d)", "arbeitgeber": "Lernwerk GmbH",
          "stellenangebotsBeschreibung": "<p>Wir entwickeln E-Learning und Instructional Design Konzepte. Studium der Medienpädagogik. Hybrid, Home Office möglich.</p>",
          "arbeitszeitmodelle": ["VOLLZEIT"], "befristung": "UNBEFRISTET", "arbeitsorte": [{"ort": "Hamburg", "region": "Hamburg", "land": "Deutschland"}]},
          "10000-3-S": {"stellenbeschreibung": "Digital Learning, Instructional Design, E-Learning in Teilzeit.", "arbeitszeitmodelle": ["TEILZEIT"]}}

class Fake:
    def __init__(self): self.calls = []
    def get(self, url, check_robots=False, headers=None):
        assert headers and headers["X-API-Key"] == "jobboerse-jobsuche"
        self.calls.append(url)
        if "/pc/v6/jobs" in url:
            term = [k for k in SEARCH if "was=" + k in url][0]
            return json.dumps({"stellenangebote": SEARCH[term]})
        code = url.rsplit("/", 1)[1]
        ref = base64.b64decode(code).decode()
        return json.dumps(DETAIL[ref])

cfg = S.load_config(os.path.join(os.path.dirname(__file__), "config.yaml"))
cfg["sources"] = {"ats_boards": {}, "arbeitsagentur": {"enabled": True, "searches": ["E-Learning", "Lerndesigner"],
                  "where": "", "published_within_days": 30, "max_details_per_run": 60}}
con = DB.connect(":memory:"); http = Fake()
posts, errs, stats = R.collect(cfg, http, con)
print(stats, errs)
assert stats["arbeitsagentur"] == {"hits": 3, "details": 2, "known": 0, "title_excluded": 1, "over_cap": 0}, stats
assert any("zeitarbeit=false" in u and "veroeffentlichtseit=30" in u for u in http.calls)
print(R.process(con, cfg, posts))
for r in con.execute("SELECT title, tier, score, location, url FROM postings"): print(dict(r))
rows = {r["external_id"]: r for r in con.execute("SELECT * FROM postings")}
assert rows["10000-1-S"]["tier"] not in ("EXCLUDED",) and "Hamburg" in rows["10000-1-S"]["location"]
assert rows["10000-1-S"]["url"].endswith("/jobdetail/10000-1-S")
posts2, _, stats2 = R.collect(cfg, Fake(), con)
assert stats2["arbeitsagentur"]["known"] == 2 and not posts2
cfg["sources"]["arbeitsagentur"]["max_details_per_run"] = 1
_, _, stats3 = R.collect(cfg, Fake(), DB.connect(":memory:"))
assert stats3["arbeitsagentur"]["details"] == 1 and stats3["arbeitsagentur"]["over_cap"] == 1
class Boom(Fake):
    def get(self, url, **k): raise RuntimeError("403")
_, errs4, _ = R.collect(cfg, Boom(), DB.connect(":memory:"))
assert len(errs4) == 2
print("arbeitsagentur tests passed")
