"""Rule-based job scorer. Usage: score_posting(posting_dict, config_dict)."""
import re, yaml, datetime

NEG_BEFORE = re.compile(r"(?:\bno\b|\bnot\b|\bwithout\b|\bnever\b|\bkein\w*|\bnicht\b|\bohne\b|n't)\W+(?:\w+\W+){0,3}$", re.I)
NEG_AFTER = re.compile(r"^\W*(?:[\w\-]+\W+){0,4}?(?:not (?:available|possible|offered|allowed|required|needed)|unavailable|nicht (?:m\u00f6glich|verf\u00fcgbar|erforderlich|n\u00f6tig))", re.I)
DE_WORDS = set("und der die das mit f\u00fcr von zu im ist sind wir sie du ein eine auf bei als oder nach werden deine unser ihre aus den dem des nicht auch wenn dich uns ihr sich".split())
EN_WORDS = set("and the with for of to in is are we you a an on at as or from will your our their be this that have by it".split())

def load_config(path):
    with open(path, encoding="utf-8") as f:
        return yaml.safe_load(f)

def _compile(term):
    if term.startswith("regex:"):
        return re.compile(term[6:], re.I)
    parts = [re.escape(p) for p in term.split()]
    return re.compile(r"(?<!\w)" + r"[\s\-]+".join(parts) + r"(?!\w)", re.I)

_cache = {}
def finditer(text, term):
    rx = _cache.setdefault(term, _compile(term))
    return rx.finditer(text)

def find(text, terms, honor_negation=True):
    """Return list of (term, start, end) for non-negated matches."""
    hits = []
    for t in terms:
        for m in finditer(text, t):
            if honor_negation:
                before = text[max(0, m.start() - 40):m.start()]
                after = text[m.end():m.end() + 60]
                if NEG_BEFORE.search(before) or NEG_AFTER.search(after):
                    continue
            hits.append((t, m.start(), m.end()))
    return hits

def detect_language(text):
    toks = re.findall(r"[a-z\u00e4\u00f6\u00fc\u00df]+", text.lower())
    de = sum(t in DE_WORDS for t in toks); en = sum(t in EN_WORDS for t in toks)
    return "de" if de > en else "en"

def _near_degree(text, start, end, cfg):
    w = cfg["context_window_chars"]
    chunk = text[max(0, start - w):end + w]
    return bool(find(chunk, cfg["context_words"], honor_negation=False))

def score_posting(p, cfg, today=None):
    title = p.get("title", ""); desc = p.get("description", "")
    text = title + "\n" + desc + "\n" + p.get("location", "")
    reasons, tags, flags = [], [], []
    total = 0

    def add(pts, why):
        nonlocal total
        total += pts
        reasons.append(f"{pts:+d} {why}")

    ex = cfg["exclude"]
    if find(title, ex["title_contains"], False):
        return _out("EXCLUDED", None, ["excluded: title matches deal-breaker"], tags, flags, cfg)
    hit = find(text, ex["text_contains"])
    if hit:
        return _out("EXCLUDED", None, [f"excluded: text contains '{hit[0][0]}'"], tags, flags, cfg)
    dl = p.get("deadline")
    if ex.get("drop_if_deadline_passed") and dl:
        if datetime.date.fromisoformat(dl) < (today or datetime.date.today()):
            return _out("EXCLUDED", None, ["excluded: deadline passed"], tags, flags, cfg)

    loc = cfg["location"]
    loc_text = p.get("location", "") + "\n" + desc
    if find(loc_text, loc["reject_if_any"]):
        return _out("EXCLUDED", None, ["excluded: location not Germany-based"], tags, flags, cfg)
    if not find(loc_text, loc["accept_if_any"], False):
        flags.append("location unclear")

    topic_hits = {h[0] for h in find(text, cfg["topic_gate"]["keywords"], False)}
    if len(topic_hits) < cfg["topic_gate"]["min_topic_hits"]:
        return _out("EXCLUDED", None, ["excluded: off-topic"], tags, flags, cfg)

    tb = cfg["title_bonus"]; best = None
    for g in ("strong", "medium"):
        if find(title, tb[g]["match"], False):
            best = (g, tb[g]["points"]); break
    if best: add(best[1], f"title match ({best[0]})")

    lang = p.get("language") or detect_language(desc)
    pl = cfg["posting_language"]
    if "machine translated" in text.lower() or "machine-translated" in text.lower():
        if pl.get("machine_translated_page") == "assume_german":
            lang = "de"; reasons.append("note: machine-translated page, original assumed German")
    add(pl.get(lang, pl["other"]), f"posting language {lang}") if pl.get(lang, pl["other"]) else None

    wm = cfg["work_mode"]; mode = None
    for key, label in (("remote", "remote"), ("hybrid", "hybrid/home office"), ("onsite_only", "on-site only")):
        if find(text, wm[key]["match"]):
            mode = (key, label); break
    if mode: add(wm[mode[0]]["points"], mode[1])

    gr = cfg["german_requirement"]; worst = None
    for r in gr["rules"]:
        if "match" in r and find(text, r["match"]):
            if worst is None or r["points"] < worst["points"]: worst = r
    if worst:
        add(worst["points"], f"German: {worst['label']}")
    elif lang == "de":
        implicit = next(r for r in gr["rules"] if r.get("when") == "posting_is_german_and_no_level_stated")
        add(implicit["points"], "German-language posting, no level stated")
    if gr.get("hard_exclude_below") is not None and worst and worst["points"] <= gr["hard_exclude_below"]:
        return _out("EXCLUDED", None, ["excluded: native-level German required"], tags, flags, cfg)

    et = cfg["employment_type"]; pts = et["points"]
    ft = bool(find(text, et["full_time_cues"])); pt = bool(find(text, et["part_time_cues"]))
    perm = bool(find(text, et["permanent_cues"])); fixed = bool(find(text, et["fixed_term_cues"]))
    if pt and not ft: add(pts["part_time_only"], "part-time")
    elif fixed and not perm: add(pts["fixed_term_full_time"], "fixed-term")
    elif ft or perm: add(pts["permanent_full_time"], "permanent / full-time")
    elif find(text, et["intern_cues"]): reasons.append("+0 internship/trainee")
    elif find(text, et["freelance_cues"]): add(pts["freelance"], "freelance")

    dg = cfg["degree_fit"]
    rf = [h for h in find(text, dg["relevant_fields"]["match"], False) if _near_degree(text, h[1], h[2], dg)]
    if rf: add(dg["relevant_fields"]["points"], f"relevant degree field ({rf[0][0]})")
    if find(text, dg["degree_requested"]["match"], False): add(dg["degree_requested"]["points"], "degree requested")
    for k in ("master_ok", "bachelor_ok", "phd_required"):
        if find(text, dg["level"][k]["match"], False) and _near_degree_any(text, dg):
            add(dg["level"][k]["points"], f"degree level ({k})"); break

    sn = cfg["seniority"]
    if find(text, sn["junior_friendly"]["match"]): add(sn["junior_friendly"]["points"], "junior-friendly")
    if find(title, sn["senior_title"]["match"], False) or find(desc, sn["senior_text"]["match"]):
        add(sn["senior_title"]["points"], "senior / years of experience")

    vb = loc["visa_sponsorship_bonus"]
    if find(text, vb["match"]): add(vb["points"], "visa / relocation support")

    for name, it in cfg["interest_tracks"].items():
        if find(text, it["match"]):
            tags.append(it["tag"])
            if it["points"]: add(it["points"], f"interest track {it['tag']}")
    for name, terms in cfg["flags"].items():
        if find(text, terms): flags.append(name.replace("_", " "))
    return _out(None, total, reasons, tags, flags, cfg)

def _near_degree_any(text, dg):
    return bool(find(text, dg["context_words"], False))

def _out(status, total, reasons, tags, flags, cfg):
    if status == "EXCLUDED":
        return {"score": None, "tier": "EXCLUDED", "reasons": reasons, "tags": tags, "flags": flags}
    tier = "-"
    for t, v in sorted(cfg["tiers"].items(), key=lambda kv: -kv[1]["min_score"]):
        if total >= v["min_score"]:
            tier = t; break
    return {"score": total, "tier": tier, "reasons": reasons, "tags": sorted(set(tags)), "flags": flags}
