import sys, os, json
sys.path.insert(0, os.path.dirname(__file__))
import scorer as S, db as DB, sources_ats as ATS, sources_generic as GEN, run as R
from http_client import HttpError

GH = json.dumps({"jobs": [{"id": 101, "title": "Instructional Designer", "location": {"name": "Berlin, Germany"},
  "absolute_url": "https://boards.greenhouse.io/acme/jobs/101",
  "content": "&lt;p&gt;Design e-learning courses. Fully remote within Germany. Full-time, permanent.&lt;/p&gt;&lt;ul&gt;&lt;li&gt;Master's degree in educational technology&lt;/li&gt;&lt;li&gt;English working language&lt;/li&gt;&lt;/ul&gt;"},
  {"id": 102, "title": "Sales Manager", "location": {"name": "Berlin, Germany"}, "absolute_url": "https://x/102", "content": "&lt;p&gt;Sales.&lt;/p&gt;"}]})
LV = json.dumps([{"id": "abc-1", "text": "Learning Experience Designer", "hostedUrl": "https://jobs.lever.co/beta/abc-1",
  "categories": {"location": "Hamburg, Germany", "commitment": "Full-time"}, "workplaceType": "hybrid",
  "descriptionPlain": "Create game-based learning and serious games for our e-learning platform. Degree in media pedagogy.",
  "lists": [{"text": "Requirements", "content": "<li>Fluent English</li>"}], "additionalPlain": "Visa sponsorship available."}])
PX = """<?xml version="1.0" encoding="UTF-8"?><workzag-jobs>
<position><id>7</id><office>K\u00f6ln</office><name>Werkstudent E-Learning</name><employmentType>student</employmentType><schedule>part-time</schedule><seniority>student</seniority>
<jobDescriptions><jobDescription><name>Aufgaben</name><value><![CDATA[<p>E-Learning Kurse erstellen</p>]]></value></jobDescription></jobDescriptions></position>
<position><id>8</id><office>K\u00f6ln, Germany</office><name>E-Learning Developer (m/w/d)</name><employmentType>permanent</employmentType><schedule>full-time</schedule><seniority>entry-level</seniority>
<jobDescriptions><jobDescription><name>Aufgaben</name><value><![CDATA[<p>Hybrid. Wir entwickeln E-Learning mit Articulate Storyline. Sehr gute Deutschkenntnisse. Abgeschlossenes Studium in Bildungswissenschaft.</p>]]></value></jobDescription></jobDescriptions></position></workzag-jobs>"""
LD_PAGE = """<html><head><script type="application/ld+json">{"@context":"https://schema.org","@type":"JobPosting","title":"Digital Learning Specialist (f/m/d)",
"description":"&lt;p&gt;Remote (Germany). Build e-learning with Moodle. Degree in educational technology preferred. English is our working language.&lt;/p&gt;",
"employmentType":"FULL_TIME","jobLocationType":"TELECOMMUTE","validThrough":"2099-01-31T00:00",
"hiringOrganization":{"@type":"Organization","name":"Gamma GmbH"},
"jobLocation":{"@type":"Place","address":{"addressLocality":"Saarbr\u00fccken","postalCode":"66111","addressCountry":"DE"}},"identifier":{"@type":"PropertyValue","value":"G-1"}}</script></head><body>Careers</body></html>"""
INDEX = '<html><body><a href="/jobs/designer">Instructional Designer</a> <a href="/about">About</a> <a href="/careers/impressum.css">x</a></body></html>'
PLAIN = ("<html><body><nav>menu</nav><h1>Lerndesigner (m/w/d) E-Learning</h1><p>Aufgaben: Wir bauen digitale Lernangebote und E-Learning in Berlin, Deutschland. "
 "Anforderungen: abgeschlossenes Studium in Medienp\u00e4dagogik, gute Englischkenntnisse. Vollzeit, unbefristet. Bewerben Sie sich jetzt! " + "Wir sind ein junges Team. " * 30 + "</p></body></html>")

class Fake:
    def __init__(self, pages): self.pages = pages
    def get(self, url, check_robots=False):
        if "blocked" in url and check_robots: raise HttpError("blocked by robots.txt")
        if url not in self.pages: raise HttpError("404 " + url)
        return self.pages[url]

PAGES = {
 "https://boards-api.greenhouse.io/v1/boards/acme/jobs?content=true": GH,
 "https://api.lever.co/v0/postings/beta": None,
 "https://api.lever.co/v0/postings/beta?mode=json": LV,
 "https://werkstudent.jobs.personio.de/xml": PX,
 "https://gamma.example/careers/designer": LD_PAGE,
 "https://delta.example/careers": INDEX,
 "https://delta.example/jobs/designer": PLAIN,
 "https://blocked.example/careers": "x",
}

def stub_llm(prompt):
    return json.dumps({"is_job_posting": True, "title": "Lerndesigner (m/w/d) E-Learning", "company": "Delta",
                       "location": "Berlin", "employment_type": "Vollzeit", "deadline": None, "requirements_summary": None})
def hallucinating_llm(prompt):
    return json.dumps({"is_job_posting": True, "title": "Chief Unicorn Officer", "company": "X", "location": None})

if __name__ == "__main__":
    cfg = S.load_config(os.path.join(os.path.dirname(__file__), "config.yaml"))
    cfg["sources"] = {"ats_boards": {"greenhouse": ["acme"], "lever": ["beta"], "personio": ["werkstudent"]},
                      "extra_career_urls": ["https://gamma.example/careers/designer", "https://delta.example/careers",
                                            "https://blocked.example/careers"]}
    http, con = Fake(PAGES), DB.connect(":memory:")

    gh = ATS.greenhouse(http, "acme"); assert "e-learning courses" in gh[0]["description"] and "<" not in gh[0]["description"]
    lv = ATS.lever(http, "beta"); assert "Work mode: hybrid" in lv[0]["description"]
    px = ATS.personio(http, "werkstudent"); assert len(px) == 2 and "working student" in px[0]["description"]
    ld = GEN.jsonld_postings(LD_PAGE, "https://gamma.example/careers/designer"); assert ld[0]["deadline"] == "2099-01-31"

    postings, errors, stats = R.collect(cfg, http, con, stub_llm)
    print("errors:", errors, "| stats:", stats)
    assert any("blocked" in e for e in errors) and stats["llm_calls"] == 1
    print("process:", R.process(con, cfg, postings))
    print([(r["tier"], r["score"], r["title"]) for r in DB.pending(con, "D")])
    for r in con.execute("SELECT title,tier,score,tags,flags FROM postings ORDER BY score DESC"):
        print(f"  {r['tier']:9s} {str(r['score']):>4}  {r['title']}  {r['tags']} {r['flags']}")

    p2, _, st2 = R.collect(cfg, http, con, stub_llm)
    print("second run: postings from unchanged pages ->", len([p for p in p2 if p['source'].startswith('web:')]), "| ATS states:", R.process(con, cfg, p2))
    assert GEN.llm_posting(GEN.clean_text(PLAIN), "https://delta.example/jobs/designer", hallucinating_llm) is None
    print("hallucinated title rejected: OK")
