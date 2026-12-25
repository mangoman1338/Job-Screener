"""Polite HTTP client: per-domain rate limit, robots.txt check, retry on 429."""
import time, urllib.parse, urllib.robotparser

class HttpError(Exception):
    pass

class Http:
    def __init__(self, user_agent, per_minute=6, respect_robots=True, timeout=20):
        import requests
        self.s = requests.Session()
        self.s.headers["User-Agent"] = user_agent
        self.ua = user_agent
        self.min_gap = 60.0 / max(per_minute, 1)
        self.respect_robots = respect_robots
        self.timeout = timeout
        self.last = {}
        self.robots = {}

    def _wait(self, host):
        gap = time.time() - self.last.get(host, 0)
        if gap < self.min_gap:
            time.sleep(self.min_gap - gap)
        self.last[host] = time.time()

    def allowed(self, url):
        u = urllib.parse.urlparse(url)
        origin = f"{u.scheme}://{u.netloc}"
        if origin not in self.robots:
            rp = urllib.robotparser.RobotFileParser()
            try:
                self._wait(u.netloc)
                r = self.s.get(origin + "/robots.txt", timeout=self.timeout)
                if r.status_code == 200:
                    rp.parse(r.text.splitlines())
                elif r.status_code in (401, 403) or r.status_code >= 500:
                    rp.disallow_all = True
                else:
                    rp.allow_all = True
            except Exception:
                rp.disallow_all = True
            self.robots[origin] = rp
        return self.robots[origin].can_fetch(self.ua, url)

    def get(self, url, check_robots=False, headers=None):
        if check_robots and self.respect_robots and not self.allowed(url):
            raise HttpError(f"blocked by robots.txt: {url}")
        host = urllib.parse.urlparse(url).netloc
        for attempt in range(3):
            self._wait(host)
            r = self.s.get(url, timeout=self.timeout, headers=headers)
            if r.status_code == 429:
                time.sleep(5 * (attempt + 1)); continue
            if r.status_code >= 400:
                raise HttpError(f"{r.status_code} for {url}")
            r.encoding = r.encoding or "utf-8"
            return r.text
        raise HttpError(f"rate limited: {url}")
