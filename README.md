# Job screener

Daily job screening for e-learning roles in Germany. Files:
- config.yaml: your profile, weights, sources, alert recipients
- scorer.py, db.py: scoring and SQLite state
- sources_ats.py, sources_generic.py, http_client.py: Greenhouse / Lever / Personio feeds and company pages
- notify.py, run.py: Telegram / email alerts and the pipeline
- job-screener.yml: GitHub Actions workflow (place it at .github/workflows/job-screener.yml)
- tests_*.py, run_examples.py: offline tests on sample data (python tests_notify.py)

## Setup
1. Create a PUBLIC GitHub repo and push these files (workflow into .github/workflows/). Keep secrets out of the repo.
2. Telegram: talk to @BotFather, /newbot, copy the token. Each recipient must press Start in the bot's chat first.
   Get a chat ID by messaging the bot and opening https://api.telegram.org/bot<TOKEN>/getUpdates
3. Repo Settings > Secrets and variables > Actions: add TELEGRAM_BOT_TOKEN, TELEGRAM_CHAT_ID
   (optional TELEGRAM_CHAT_ID_GAMES, TELEGRAM_CHAT_ID_GENERAL, GEMINI_API_KEY).
4. config.yaml: fill sources.ats_boards (slug = last part of the careers URL), sources.extra_career_urls,
   and llm.model (a free-tier model name from Google AI Studio) if you want the LLM fallback.
5. Actions tab > job-screener > Run workflow once by hand. Check the log for ERROR lines.
6. First real run: start the workflow with 'baseline' ticked, so you get ONE digest of today's best matches
   and later runs only alert on new postings.
7. Local dry run without sending: python run.py --dry-run --digest

## Notes
- State (jobs.db) lives on a branch called "state", force-pushed as a single commit so the repo stays small.
- Scheduled runs can be late or skipped, and GitHub disables schedules in public repos after 60 days without activity.
  The last workflow step re-enables the workflow on every run; if alerts stop, check the Actions tab banner.
- Respect robots.txt and site terms; only public job feeds and career pages.
