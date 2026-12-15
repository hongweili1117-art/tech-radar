"""网络请求工具：统一 User-Agent、重试，以及 GitHub API 的限流处理。"""
import os
import time

import requests

UA = "tech-radar/0.1 (personal research tool)"
_session = requests.Session()
_session.headers["User-Agent"] = UA


class RateLimited(Exception):
    pass


def get(url, params=None, headers=None, timeout=30, retries=2):
    last_exc = None
    for i in range(retries + 1):
        try:
            r = _session.get(url, params=params, headers=headers, timeout=timeout)
        except requests.RequestException as e:
            last_exc = e
            time.sleep(2 * (i + 1))
            continue
        if r.status_code in (429, 500, 502, 503, 504) and i < retries:
            wait = r.headers.get("Retry-After")
            time.sleep(min(int(wait) if wait and wait.isdigit() else 3 * (i + 1), 60))
            continue
        return r
    raise last_exc or RuntimeError(f"request failed: {url}")


def get_json(url, params=None, headers=None, timeout=30):
    r = get(url, params=params, headers={"Accept": "application/json", **(headers or {})}, timeout=timeout)
    r.raise_for_status()
    return r.json()


class GitHub:
    """GitHub REST API。没有 GITHUB_TOKEN 时每小时只有 60 次请求，强烈建议配置。"""

    BASE = "https://api.github.com"

    def __init__(self):
        token = os.getenv("GITHUB_TOKEN", "").strip()
        self.authed = bool(token)
        self.headers = {"Accept": "application/vnd.github+json", "X-GitHub-Api-Version": "2022-11-28"}
        if token:
            self.headers["Authorization"] = f"Bearer {token}"
        self.core_exhausted = False
        self._last_search = 0.0
        self.calls = 0

    def _search_throttle(self):
        gap = 2.2 if self.authed else 6.5
        wait = self._last_search + gap - time.time()
        if wait > 0:
            time.sleep(wait)
        self._last_search = time.time()

    def api(self, path, params=None, accept=None, raw=False):
        is_search = path.startswith("/search/")
        if self.core_exhausted and not is_search:
            raise RateLimited("GitHub core API quota exhausted")
        headers = dict(self.headers)
        if accept:
            headers["Accept"] = accept
        for attempt in range(2):
            if is_search:
                self._search_throttle()
            r = get(self.BASE + path, params=params, headers=headers)
            self.calls += 1
            if r.status_code in (403, 429) and (
                r.headers.get("X-RateLimit-Remaining") == "0" or "rate limit" in r.text.lower()
            ):
                reset = int(r.headers.get("X-RateLimit-Reset", "0") or 0)
                wait = reset - time.time() + 1
                if is_search and 0 < wait <= 70 and attempt == 0:
                    time.sleep(wait)
                    continue
                if not is_search:
                    self.core_exhausted = True
                raise RateLimited(f"GitHub rate limit ({path})")
            if r.status_code in (404, 409, 451):
                return None
            r.raise_for_status()
            return r.text if raw else r.json()
        raise RateLimited(f"GitHub rate limit ({path})")
