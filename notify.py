"""Notification senders (Telegram, email, dry-run) and message formatting."""
import json, os, smtplib, ssl
from email.message import EmailMessage

TG_LIMIT = 4000   # Telegram allows 4096 characters per message; keep a margin

def fmt(row, max_reasons=6):
    tags = ", ".join(json.loads(row["tags"] or "[]")) or "-"
    flags = ", ".join(json.loads(row["flags"] or "[]"))
    reasons = json.loads(row["reasons"] or "[]")[:max_reasons]
    lines = [f"[{row['tier']} {row['score']}] {row['title']}",
             f"{row['company']} | {row['location'] or 'location n/a'}",
             f"tags: {tags}" + (f" | check: {flags}" if flags else ""),
             "; ".join(reasons), row["url"]]
    return "\n".join(l for l in lines if l)

def chunk(blocks, limit=TG_LIMIT, sep="\n\n"):
    out, cur = [], ""
    for b in blocks:
        b = b[:limit]
        if cur and len(cur) + len(sep) + len(b) > limit:
            out.append(cur); cur = b
        else:
            cur = cur + sep + b if cur else b
    if cur: out.append(cur)
    return out

class TelegramSender:
    def __init__(self, token, post=None):
        import requests
        self.url = f"https://api.telegram.org/bot{token}/sendMessage"
        self.post = post or requests.post
    def send(self, name, chat_id, text):
        r = self.post(self.url, json={"chat_id": chat_id, "text": text, "disable_web_page_preview": True}, timeout=30)
        return r.status_code == 200

class EmailSender:
    def __init__(self, env=os.environ):
        self.env = env
    def send(self, name, to, text):
        e = self.env
        msg = EmailMessage(); msg["From"] = e["SMTP_USER"]; msg["To"] = to
        msg["Subject"] = "Job screener: " + text.splitlines()[0][:80]
        msg.set_content(text)
        with smtplib.SMTP(e["SMTP_HOST"], int(e.get("SMTP_PORT", 587))) as s:
            s.starttls(context=ssl.create_default_context()); s.login(e["SMTP_USER"], e["SMTP_PASSWORD"]); s.send_message(msg)
        return True

class DryRunSender:
    """Prints instead of sending; used when no credentials are configured."""
    def send(self, name, target, text):
        print(f"--- DRY RUN -> {name} ---\n{text}\n")
        return False

def build(cfg, env=os.environ):
    """Return (sender, recipients) from config + environment variables."""
    n = cfg["notifications"]
    if "email" in n["channels"] and env.get("SMTP_HOST") and env.get("EMAIL_TO"):
        return EmailSender(env), [("me", a.strip(), set()) for a in env["EMAIL_TO"].split(",") if a.strip()]
    tok = env.get("TELEGRAM_BOT_TOKEN")
    rec = [(r["name"], env[r["chat_id_env"]], set(r.get("tags", [])))
           for r in n["recipients"] if env.get(r["chat_id_env"])]
    if "telegram" in n["channels"] and tok and rec:
        return TelegramSender(tok), rec
    return DryRunSender(), [("dry-run", "-", set())]
