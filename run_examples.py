import sys, os
sys.path.insert(0, os.path.dirname(__file__))
import scorer as S, db as DB

cfg = S.load_config(os.path.join(os.path.dirname(__file__), "config.yaml"))

POSTINGS = [
 dict(source="test", external_id="nato", title="E-Learning Developer (f/m/d)", company="NAEW&CF", location="Geilenkirchen",
  description="""The NATO Airborne Early Warning and Control Force (NAEW&CF) at Geilenkirchen (Germany) is seeking qualified (5+ years) E-Learning Developer (f/m/d) to support the redesign of e-learning training materials. The incumbent will work on-site within a multi-national environment. English (C-1 level) will be the sole working language. Essential: Thorough working knowledge of Articulate Storyline. Knowledge of instructional design principles. Vollzeit. REMARKS: This is an on-site position; remote work or teleworking is not available. The role supports a time-limited project. Security clearance requirements, if applicable, will be communicated separately. The position is open to candidates legally authorized to work in Germany."""),
 dict(source="test", external_id="arrabiata", title="Junior Project Manager E-Learning", company="Arrabiata Solutions", location="Munich, Bayern, Germany",
  description="""This listing has been machine translated. Level Junior. Work model Hybrid, Onsite. Full Time. Permanent employment. Manage e-learning projects, LMS implementations (Moodle or Totara), WBTs. Education: A completed degree, e.g. in business administration, educational sciences, media education, or a comparable qualification. Very good written and spoken German and English skills. Attractive work-from-home options after onboarding."""),
 dict(source="test", external_id="wh", title="Product Owner E-Academy", company="Windmoeller & Hoelscher", location="Lengerich, 49525 Nordrhein-Westfalen, Germany",
  description="""This listing has been machine translated. Work model Hybrid, Onsite. Level Experienced. Full Time. Permanent employment. Develop the roadmap for our digital learning platform and e-learning offerings, lead agile development. You have completed a degree in Education, Business Administration, Business Informatics, or Engineering, or possess a comparable qualification. Excellent German and English language skills, both written and spoken. Initial experience as a certified Product Owner."""),
 dict(source="test", external_id="werk", title="Werkstudent (m/w/d) Digital Learning", company="Arnold", location="Doerzbach 74677",
  description="Du studierst Digitales Lernen. Homeoffice moeglich. Teilzeit. Deutschland."),
 dict(source="test", external_id="neg_de", title="Instructional Designer", company="X", location="Berlin, Germany",
  description="Fully remote e-learning role. Full-time, permanent. No German required. Master's degree in educational technology."),
 dict(source="test", external_id="games", title="Serious Games Designer", company="Y", location="Hamburg, Germany",
  description="Design educational games and gamification for our e-learning platform. Hybrid. Full-time. English working language. Degree in media pedagogy. Visa sponsorship available."),
]

if __name__ == "__main__":
    con = DB.connect(":memory:")
    for p in POSTINGS:
        r = S.score_posting(p, cfg)
        state = DB.upsert(con, p, r)
        print(f"{p['external_id']:10s} score={r['score']} tier={r['tier']} tags={r['tags']} flags={r['flags']} [{state}]")
        for x in r["reasons"]: print("    ", x)
    print("re-run states:", {p['external_id']: DB.upsert(con, p, S.score_posting(p, cfg)) for p in POSTINGS[:2]})
    print("pending >= tier C:", [(r['title'], r['score']) for r in DB.pending(con, "C")])
