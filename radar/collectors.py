"""数据采集器：每个平台一个函数，返回统一格式的条目列表。

统一条目格式：
  id, source, title, url, description, authors[{platform, handle|name}], github_repo,
  created_at, metrics{...}, tags[...], extra{...}
"""
import html
import os
import re
import xml.etree.ElementTree as ET
from datetime import datetime, timedelta, timezone

from .net import get, get_json, UA
from .sectors import SECTORS

GH_REPO_RE = re.compile(r"github\.com/([A-Za-z0-9][\w.-]*)/([\w.-]+)", re.I)
_SKIP_OWNERS = {"orgs", "topics", "features", "sponsors", "marketplace", "about", "settings", "apps"}


def find_github_repo(*texts):
    for t in texts:
        if not t:
            continue
        for m in GH_REPO_RE.finditer(t):
            owner, repo = m.group(1), re.sub(r"(\.git|[.,)]+)$", "", m.group(2))
            if owner.lower() not in _SKIP_OWNERS and repo:
                return f"{owner}/{repo}"
    return None


def strip_html(s):
    s = re.sub(r"<[^>]+>", " ", s or "")
    return re.sub(r"\s+", " ", html.unescape(s)).strip()


def _iso(ts):
    if ts is None:
        return None
    if isinstance(ts, (int, float)):
        return datetime.fromtimestamp(ts, timezone.utc).replace(microsecond=0).isoformat()
    return ts


# ---------------------------------------------------------------- GitHub
def github(cfg, gh, since):
    f = cfg["filters"]
    out = {}
    for sk, s in SECTORS.items():
        min_stars = f["github_min_stars_ai"] if sk == "ai" else f["github_min_stars_other"]
        for topic in s["gh_topics"]:
            q = f"topic:{topic} created:>={since:%Y-%m-%d} stars:>={min_stars}"
            data = gh.api("/search/repositories", {"q": q, "sort": "stars", "order": "desc", "per_page": 50})
            for r in (data or {}).get("items", []):
                it = github_repo_item(r)
                it["extra"]["sector_hint"] = sk
                out[it["id"]] = it
    return list(out.values())


def github_repo_item(r):
    owner = r["owner"]
    return {
        "id": "github:" + r["full_name"].lower(),
        "source": "github",
        "title": r["full_name"],
        "url": r["html_url"],
        "description": r.get("description") or "",
        "authors": [{"platform": "github", "handle": owner["login"], "type": owner.get("type")}],
        "github_repo": r["full_name"],
        "created_at": r.get("created_at"),
        "metrics": {"stars": r.get("stargazers_count", 0), "forks": r.get("forks_count", 0),
                    "open_issues": r.get("open_issues_count", 0)},
        "tags": r.get("topics", []),
        "extra": {"fork": r.get("fork"), "archived": r.get("archived"), "language": r.get("language"),
                  "owner_type": owner.get("type")},
    }


# ---------------------------------------------------------------- Hacker News
def hackernews(cfg, since):
    out = []
    ts = int(since.timestamp())
    for page in range(5):
        data = get_json("https://hn.algolia.com/api/v1/search_by_date", {
            "tags": "show_hn", "hitsPerPage": 100, "page": page,
            "numericFilters": f"created_at_i>{ts},points>={cfg['filters']['hn_min_points']}",
        })
        hits = data.get("hits", [])
        for h in hits:
            hn_url = f"https://news.ycombinator.com/item?id={h['objectID']}"
            text = strip_html(h.get("story_text"))
            out.append({
                "id": "hn:" + h["objectID"], "source": "hackernews",
                "title": re.sub(r"^show hn:\s*", "", h.get("title") or "", flags=re.I),
                "url": h.get("url") or hn_url, "description": text[:2000],
                "authors": [{"platform": "hn", "handle": h.get("author")}],
                "github_repo": find_github_repo(h.get("url"), h.get("story_text")),
                "created_at": _iso(h.get("created_at_i")),
                "metrics": {"points": h.get("points") or 0, "comments": h.get("num_comments") or 0},
                "tags": [], "extra": {"hn_url": hn_url},
            })
        if page >= data.get("nbPages", 1) - 1:
            break
    return out


# ---------------------------------------------------------------- Hugging Face
def huggingface(cfg, since):
    out = []
    recent = datetime.now(timezone.utc) - timedelta(days=30)
    for kind in ("models", "spaces"):
        for m in get_json(f"https://huggingface.co/api/{kind}", {"sort": "trendingScore", "limit": 100}):
            created = m.get("createdAt")
            if created and datetime.fromisoformat(created.replace("Z", "+00:00")) < recent:
                continue
            author = m["id"].split("/")[0]
            tags = [t for t in m.get("tags", []) if ":" not in t][:15]
            desc = " ".join(filter(None, [m.get("pipeline_tag"), m.get("sdk"), " ".join(tags)]))
            out.append({
                "id": f"hf{kind[:-1]}:" + m["id"].lower(), "source": f"hf_{kind[:-1]}",
                "title": m["id"], "url": f"https://huggingface.co/{'spaces/' if kind == 'spaces' else ''}{m['id']}",
                "description": desc, "authors": [{"platform": "hf", "handle": author}],
                "github_repo": None, "created_at": created,
                "metrics": {"likes": m.get("likes", 0), "downloads": m.get("downloads", 0),
                            "trending": m.get("trendingScore", 0)},
                "tags": tags, "extra": {"hf_author": author},
            })
    day = datetime.now(timezone.utc).date()
    for i in range(cfg["general"]["lookback_days"]):
        d = day - timedelta(days=i)
        try:
            papers = get_json("https://huggingface.co/api/daily_papers", {"date": d.isoformat(), "limit": 100})
        except Exception:
            continue
        for p in papers:
            pp = p["paper"]
            out.append({
                "id": "hfpaper:" + pp["id"], "source": "hf_paper", "title": pp.get("title") or p.get("title", ""),
                "url": f"https://huggingface.co/papers/{pp['id']}",
                "description": (pp.get("summary") or "")[:2500],
                "authors": [{"platform": "name", "name": a.get("name")} for a in pp.get("authors", [])[:12]],
                "github_repo": find_github_repo(pp.get("githubRepo")),
                "created_at": pp.get("publishedAt"),
                "metrics": {"upvotes": pp.get("upvotes", 0), "comments": p.get("numComments", 0)},
                "tags": pp.get("ai_keywords") or [],
                "extra": {"arxiv_id": pp["id"], "project_page": pp.get("projectPage"),
                          "organization": (pp.get("organization") or {}).get("fullname")
                          or (pp.get("organization") or {}).get("name"),
                          "n_authors": len(pp.get("authors", []))},
            })
    return out


# ---------------------------------------------------------------- arXiv
_ATOM = {"a": "http://www.w3.org/2005/Atom", "arxiv": "http://arxiv.org/schemas/atom"}


def arxiv(cfg, since):
    out = []
    for sk, s in SECTORS.items():
        for cat in s["arxiv_cats"]:
            r = get("http://export.arxiv.org/api/query", {
                "search_query": f"cat:{cat}", "sortBy": "submittedDate", "sortOrder": "descending",
                "max_results": 80})
            r.raise_for_status()
            root = ET.fromstring(r.content)
            for e in root.findall("a:entry", _ATOM):
                published = e.findtext("a:published", "", _ATOM)
                if published and datetime.fromisoformat(published.replace("Z", "+00:00")) < since:
                    continue
                aid = e.findtext("a:id", "", _ATOM).rsplit("/", 1)[-1]
                aid = re.sub(r"v\d+$", "", aid)
                abstract = re.sub(r"\s+", " ", e.findtext("a:summary", "", _ATOM)).strip()
                comment = e.findtext("arxiv:comment", "", _ATOM) or ""
                out.append({
                    "id": "arxiv:" + aid, "source": "arxiv",
                    "title": re.sub(r"\s+", " ", e.findtext("a:title", "", _ATOM)).strip(),
                    "url": f"https://arxiv.org/abs/{aid}", "description": abstract[:2500],
                    "authors": [{"platform": "name", "name": a.findtext("a:name", "", _ATOM)}
                                for a in e.findall("a:author", _ATOM)][:12],
                    "github_repo": find_github_repo(abstract, comment),
                    "created_at": published, "metrics": {},
                    "tags": [c.get("term") for c in e.findall("a:category", _ATOM)],
                    "extra": {"sector_hint": sk, "arxiv_comment": comment[:300],
                              "n_authors": len(e.findall("a:author", _ATOM))},
                })
    return out


# ---------------------------------------------------------------- Devpost（黑客松）
def devpost(cfg, since):
    out = {}
    for sk, s in SECTORS.items():
        for q in s["devpost_queries"]:
            for page in (1, 2):
                data = get_json("https://devpost.com/software/search", {"query": q, "page": page})
                for sw in data.get("software") or []:
                    if not sw.get("slug"):
                        continue
                    members = [m for m in (sw.get("members") or []) if m]
                    iid = "devpost:" + sw["slug"]
                    out[iid] = {
                        "id": iid, "source": "devpost", "title": sw.get("name") or sw["slug"], "url": sw.get("url"),
                        "description": strip_html(sw.get("tagline")),
                        "authors": [{"platform": "devpost", "handle": m} for m in members],
                        "github_repo": None, "created_at": None,
                        "metrics": {"likes": sw.get("like_count") or 0, "comments": sw.get("comment_count") or 0},
                        "tags": (sw.get("tags") or [])[:20],
                        "extra": {"winner": bool(sw.get("winner")), "team_size": len(members),
                                  "has_video": sw.get("has_video"), "sector_hint": sk},
                    }
    return list(out.values())


# ---------------------------------------------------------------- YC（已融资公司，作为竞品参照）
def yc(cfg, since):
    meta = get_json("https://yc-oss.github.io/api/meta.json")
    batches = list(meta.get("batches", {}).keys())[:3]
    out = []
    for b in batches:
        for c in get_json(f"https://yc-oss.github.io/api/batches/{b}.json"):
            out.append({
                "id": "yc:" + c["slug"], "source": "yc", "title": c["name"],
                "url": f"https://www.ycombinator.com/companies/{c['slug']}",
                "description": ((c.get("one_liner") or "") + " " + (c.get("long_description") or ""))[:1500],
                "authors": [], "github_repo": None, "created_at": _iso(c.get("launched_at")),
                "metrics": {"team_size": c.get("team_size") or 0},
                "tags": (c.get("tags") or []) + [c.get("industry") or "", c.get("subindustry") or ""],
                "extra": {"batch": c.get("batch"), "website": c.get("website"), "reference": True},
            })
    return out


# ---------------------------------------------------------------- Product Hunt（需要 token）
def producthunt(cfg, since):
    token = os.getenv("PRODUCTHUNT_TOKEN", "").strip()
    if not token:
        raise RuntimeError("未配置 PRODUCTHUNT_TOKEN，跳过")
    import requests
    query = """query($after: DateTime!) { posts(order: NEWEST, postedAfter: $after, first: 50) {
      edges { node { id name tagline description url website votesCount commentsCount createdAt
      topics { edges { node { name } } } makers { username name } } } } }"""
    r = requests.post("https://api.producthunt.com/v2/api/graphql",
                      json={"query": query, "variables": {"after": since.isoformat()}},
                      headers={"Authorization": f"Bearer {token}", "User-Agent": UA}, timeout=30)
    r.raise_for_status()
    out = []
    for e in r.json()["data"]["posts"]["edges"]:
        n = e["node"]
        out.append({
            "id": "ph:" + n["id"], "source": "producthunt", "title": n["name"], "url": n["url"],
            "description": f"{n.get('tagline') or ''}. {n.get('description') or ''}"[:1500],
            "authors": [{"platform": "producthunt", "handle": m.get("username"), "name": m.get("name")}
                        for m in n.get("makers") or []],
            "github_repo": find_github_repo(n.get("website"), n.get("description")),
            "created_at": n.get("createdAt"),
            "metrics": {"votes": n.get("votesCount", 0), "comments": n.get("commentsCount", 0)},
            "tags": [t["node"]["name"] for t in n["topics"]["edges"]],
            "extra": {"website": n.get("website")},
        })
    return out


# ---------------------------------------------------------------- Reddit（RSS）
_BUILT_RE = re.compile(r"\bI (built|made|created|open[- ]sourced)\b|\bshow\b|\blaunch|github\.com", re.I)


def reddit(cfg, since):
    out = []
    subs = {"SideProject": None}
    for sk, s in SECTORS.items():
        for sub in s["reddit_subs"]:
            subs[sub] = sk
    for sub, sk in subs.items():
        r = get(f"https://www.reddit.com/r/{sub}/new/.rss", headers={"Accept": "application/atom+xml"})
        if not r.content.lstrip().startswith(b"<?xml"):
            raise RuntimeError(f"Reddit 拒绝访问 (HTTP {r.status_code})")
        root = ET.fromstring(r.content)
        for e in root.findall("a:entry", _ATOM):
            updated = e.findtext("a:updated", "", _ATOM)
            if updated and datetime.fromisoformat(updated.replace("Z", "+00:00")) < since:
                continue
            title = e.findtext("a:title", "", _ATOM)
            body = strip_html(e.findtext("a:content", "", _ATOM))
            if not _BUILT_RE.search(title + " " + body):
                continue
            link = e.find("a:link", _ATOM)
            author = (e.findtext("a:author/a:name", "", _ATOM) or "").replace("/u/", "")
            out.append({
                "id": "reddit:" + e.findtext("a:id", "", _ATOM), "source": "reddit", "title": title,
                "url": link.get("href") if link is not None else "", "description": body[:2000],
                "authors": [{"platform": "reddit", "handle": author}],
                "github_repo": find_github_repo(body), "created_at": updated, "metrics": {}, "tags": [],
                "extra": {"subreddit": sub, **({"sector_hint": sk} if sk else {})},
            })
    return out


ALL = {
    "github": github, "hackernews": hackernews, "huggingface": huggingface, "arxiv": arxiv,
    "devpost": devpost, "yc": yc, "producthunt": producthunt, "reddit": reddit,
}
