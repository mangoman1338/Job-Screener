"""Arbeitsagentur Jobsuche: Germany's largest job database, searched by keyword.
Unofficial public API (documented by bundesAPI); the key below is the public client id, not a secret.
Flow: search (/pc/v6/jobs) -> skip title deal-breakers and known postings -> fetch details -> posting dicts."""
import base64, json, urllib.parse
import scorer as S
from sources_ats import strip_html

BASE = "https://rest.arbeitsagentur.de/jobboerse/jobsuche-service"
HEADERS = {"X-API-Key": "jobboerse-jobsuche"}
PARAMS = (("where", "wo"), ("radius_km", "umkreis"), ("published_within_days", "veroeffentlichtseit"),
          ("offer_type", "angebotsart"))

def search(http, term, aa):
    q = {"was": term, "size": aa.get("size", 50), "page": 1}
    for ours, theirs in PARAMS:
        if aa.get(ours) not in (None, ""): q[theirs] = aa[ours]
    if aa.get("exclude_temp_agencies", True): q["zeitarbeit"] = "false"
    url = f"{BASE}/pc/v6/jobs?" + urllib.parse.urlencode(q)
    return json.loads(http.get(url, headers=HEADERS)).get("stellenangebote") or []

def details(http, ref):
    code = urllib.parse.quote(base64.b64encode(ref.encode()).decode(), safe="")
    return json.loads(http.get(f"{BASE}/pc/v4/jobdetails/{code}", headers=HEADERS))

def _place(o):
    o = o or {}
    return ", ".join(x for x in (o.get("ort"), o.get("region"), o.get("land") or "Deutschland") if x)

def to_posting(ref, hit, d):
    places = d.get("arbeitsorte") or ([hit.get("arbeitsort")] if hit.get("arbeitsort") else [])
    loc = " | ".join(dict.fromkeys(_place(p) for p in places)) or "Deutschland"
    title = d.get("titel") or d.get("stellenangebotsTitel") or hit.get("titel") or hit.get("beruf") or ""
    body = strip_html(d.get("stellenangebotsBeschreibung") or d.get("stellenbeschreibung") or "")
    meta = []
    if d.get("arbeitszeitmodelle"): meta.append("Arbeitszeit: " + ", ".join(d["arbeitszeitmodelle"]))
    if d.get("befristung"): meta.append("Befristung: " + str(d["befristung"]))
    if d.get("angebotsart"): meta.append("Angebotsart: " + str(d["angebotsart"]))
    if d.get("verguetung"): meta.append("Verguetung: " + str(d["verguetung"]))
    url = hit.get("externeUrl") or f"https://www.arbeitsagentur.de/jobsuche/jobdetail/{ref}"
    return dict(source="arbeitsagentur", external_id=ref, company=d.get("arbeitgeber") or hit.get("arbeitgeber") or "",
                title=title, location=loc, url=url, description="\n".join(meta) + "\n" + body)

def fetch(http, con, cfg):
    aa = cfg["sources"]["arbeitsagentur"]
    errors, hits = [], {}
    for term in aa.get("searches", []):
        try:
            for j in search(http, term, aa):
                ref = j.get("refnr") or j.get("referenznummer")
                if ref: hits.setdefault(ref, j)
        except Exception as e:
            errors.append(f"arbeitsagentur search '{term}': {e}")
    stats = {"hits": len(hits), "details": 0, "known": 0, "title_excluded": 0, "over_cap": 0}
    budget, out = aa.get("max_details_per_run", 60), []
    deal_breakers = cfg["exclude"]["title_contains"]
    for ref, j in hits.items():
        if S.find(j.get("titel") or j.get("beruf") or "", deal_breakers, False):
            stats["title_excluded"] += 1; continue
        if con.execute("SELECT 1 FROM postings WHERE source='arbeitsagentur' AND external_id=?", (ref,)).fetchone():
            stats["known"] += 1; continue
        if budget <= 0:
            stats["over_cap"] += 1; continue
        budget -= 1
        try:
            out.append(to_posting(ref, j, details(http, ref))); stats["details"] += 1
        except Exception as e:
            errors.append(f"arbeitsagentur details {ref}: {e}")
    return out, errors, stats
