import sys, os, json
sys.path.insert(0, os.path.dirname(__file__))
import scorer as S, db as DB, run as R, notify as N
import tests_sources as T

class Rec:
    def __init__(self): self.sent = []
    def send(self, name, target, text): self.sent.append((name, text)); return True

class Failing:
    def send(self, *a): return False

cfg = S.load_config(os.path.join(os.path.dirname(__file__), "config.yaml"))
cfg["sources"] = {"ats_boards": {"greenhouse": ["acme"], "lever": ["beta"], "personio": ["werkstudent"]},
                  "extra_career_urls": ["https://gamma.example/careers/designer", "https://delta.example/careers",
                                        "https://blocked.example/careers"]}
con = DB.connect(":memory:")
postings, errors, _ = R.collect(cfg, T.Fake(T.PAGES), con, T.stub_llm)
R.process(con, cfg, postings)
recipients = [("me", "1", set()), ("friend_games", "2", {"GAMES"})]

# failed delivery must not mark anything as notified
R.notify(con, cfg, Failing(), recipients, digest=True, errors=errors)
assert len(DB.pending(con, "D")) == 5

s = Rec()
print("instant:", R.notify(con, cfg, s, recipients))
by = {}
for name, text in s.sent: by.setdefault(name, []).append(text.splitlines()[0])
print({k: v for k, v in by.items()})
assert len(by["me"]) == 3 and len(by["friend_games"]) == 1 and "Learning Experience Designer" in by["friend_games"][0]

s2 = Rec()
print("digest:", R.notify(con, cfg, s2, recipients, digest=True, errors=errors))
print(s2.sent[0][1][:700])
assert len(s2.sent) == 1 and s2.sent[0][0] == "me" and s2.sent[0][1].startswith("Daily job digest: 2 new match")

s3 = Rec()
print("rerun:", R.notify(con, cfg, s3, recipients, digest=True), "messages:", len(s3.sent))
assert not s3.sent

blocks = ["x" * 1500 for _ in range(7)]
parts = N.chunk(blocks)
assert all(len(p) <= N.TG_LIMIT for p in parts) and len(parts) == 4
posted = []
class FakeResp: status_code = 200
tg = N.TelegramSender("TOKEN", post=lambda url, json, timeout: (posted.append((url, json)) or FakeResp()))
assert tg.send("me", "42", "hello") and posted[0][0].endswith("/botTOKEN/sendMessage") and posted[0][1]["chat_id"] == "42"
snd, rec = N.build(cfg, env={})
assert isinstance(snd, N.DryRunSender)
snd, rec = N.build(cfg, env={"TELEGRAM_BOT_TOKEN": "t", "TELEGRAM_CHAT_ID": "1", "TELEGRAM_CHAT_ID_GAMES": "2"})
assert isinstance(snd, N.TelegramSender) and [r[0] for r in rec] == ["me", "friend_games"]
print("all notification tests passed; chunks:", [len(p) for p in parts])

# baseline: one digest, everything else marked as seen
con2 = DB.connect(":memory:"); R.process(con2, cfg, postings)
sb = Rec()
out = R.notify(con2, cfg, sb, recipients, digest=True, errors=[], instant=False)
DB.mark_notified(con2, [x["id"] for x in DB.pending(con2, "D")])
assert out["instant"] == 0 and out["digest"] == 5 and not DB.pending(con2, "D") and len(sb.sent) == 2
print("baseline test passed")
