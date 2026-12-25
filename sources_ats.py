"""Adapters for public ATS feeds. Each returns a list of standard posting dicts."""
import html, json, re
import xml.etree.ElementTree as ET

def strip_html(s):
    if not s:
        return ""
    s = html.unescape(s)
    s = re.sub(r"(?is)<(script|style).*?</\1>", " ", s)
    s = re.sub(r"(?i)<\s*li[^>]*>", "\n- ", s)
    s = re.sub(r"(?i)<\s*(br|/p|/div|/h\d|/ul|/ol)[^>]*>", "\n", s)
    s = re.sub(r"<[^>]+>", " ", s)
    s = html.unescape(s)
    s = re.sub(r"[ \t\xa0]+", " ", s)
    return re.sub(r"\n\s*\n+", "\n", s).strip()

def greenhouse(http, token):
    url = f"https://boards-api.greenhouse.io/v1/boards/{token}/jobs?content=true"
    data = json.loads(http.get(url))
    out = []
    for j in data.get("jobs", []):
        out.append(dict(
            source=f"greenhouse:{token}", external_id=str(j["id"]), company=token,
            title=j.get("title", ""), location=(j.get("location") or {}).get("name", ""),
            url=j.get("absolute_url", ""), description=strip_html(j.get("content", ""))))
    return out

def lever(http, site, host="api.lever.co"):
    url = f"https://{host}/v0/postings/{site}?mode=json"
    data = json.loads(http.get(url))
    out = []
    for j in data:
        cat = j.get("categories") or {}
        parts = [j.get("descriptionPlain") or strip_html(j.get("description", ""))]
        for lst in j.get("lists", []):
            parts.append(lst.get("text", "") + "\n" + strip_html(lst.get("content", "")))
        parts.append(j.get("additionalPlain") or strip_html(j.get("additional", "")))
        meta = []
        if cat.get("commitment"): meta.append(f"Employment: {cat['commitment']}")
        if j.get("workplaceType"): meta.append(f"Work mode: {j['workplaceType'].replace('-', ' ')}")
        out.append(dict(
            source=f"lever:{site}", external_id=j["id"], company=site, title=j.get("text", ""),
            location=cat.get("location", "") or ", ".join(cat.get("allLocations", []) or []),
            url=j.get("hostedUrl", ""), description="\n".join(meta + parts)))
    return out

PERSONIO_TYPE = {"student": "working student", "working_student": "working student"}

def personio(http, slug, language=None):
    url = f"https://{slug}.jobs.personio.de/xml" + (f"?language={language}" if language else "")
    root = ET.fromstring(http.get(url))
    out = []
    for pos in root.iter("position"):
        g = lambda tag: (pos.findtext(tag) or "").strip()
        etype = PERSONIO_TYPE.get(g("employmentType"), g("employmentType").replace("_", " "))
        meta = f"Employment: {etype}. Schedule: {g('schedule')}. Seniority: {g('seniority')}. Office: {g('office')}."
        descs = []
        for jd in pos.iter("jobDescription"):
            descs.append((jd.findtext("name") or "") + "\n" + strip_html(jd.findtext("value") or ""))
        out.append(dict(
            source=f"personio:{slug}", external_id=g("id"), company=slug, title=g("name"),
            location=g("office"), url=f"https://{slug}.jobs.personio.de/job/{g('id')}",
            description=meta + "\n" + "\n".join(descs)))
    return out
