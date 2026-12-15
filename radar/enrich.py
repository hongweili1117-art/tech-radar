"""补充信息：GitHub 仓库详情（外部用户、代码质量、刷星检测）和人物公开职业信息。

隐私边界：只读取本人在平台上公开填写的职业信息（bio、所属单位、项目、贡献记录），
不采集邮箱、住址、地理位置、社交关系；跨平台关联只依据本人主动留下的链接。
"""
import math
import re
from datetime import datetime, timezone

from .metrics import log_scale, counter_top
from .net import get, get_json, RateLimited
from .sectors import STUDENT_PATTERN, SCHOOL_PATTERN

_STUDENT_RE = re.compile(STUDENT_PATTERN, re.I)
_SCHOOL_RE = re.compile(SCHOOL_PATTERN)


def _days_since(ts):
    try:
        return (datetime.now(timezone.utc) - datetime.fromisoformat(ts.replace("Z", "+00:00"))).days
    except Exception:
        return None


# ---------------------------------------------------------------- 仓库
def enrich_repo(gh, full_name, star_check_min=50, deep=False):
    r = gh.api(f"/repos/{full_name}")
    if not r:
        return None
    owner = r["owner"]["login"]
    repo = {
        "full_name": r["full_name"], "stars": r["stargazers_count"], "forks": r["forks_count"],
        "open_issues": r["open_issues_count"], "created_at": r["created_at"], "pushed_at": r.get("pushed_at"),
        "language": r.get("language"), "topics": r.get("topics", []), "owner": owner,
        "owner_type": r["owner"]["type"], "license": (r.get("license") or {}).get("spdx_id"),
        "fork": r.get("fork"), "archived": r.get("archived"), "homepage": r.get("homepage"),
    }
    contribs = gh.api(f"/repos/{full_name}/contributors", {"per_page": 15}) or []
    repo["contributors"] = [{"login": c["login"], "commits": c["contributions"]}
                            for c in contribs if c.get("type") == "User"]
    repo["n_contributors"] = len(repo["contributors"])
    insiders = {owner.lower()} | {c["login"].lower() for c in repo["contributors"]}
    issues = gh.api(f"/repos/{full_name}/issues", {"state": "all", "per_page": 100}) or []
    ext_users = {i["user"]["login"] for i in issues
                 if "pull_request" not in i and i["user"]["login"].lower() not in insiders}
    repo["external_issues"] = len(ext_users)
    repo["external_prs"] = len({i["user"]["login"] for i in issues
                                if "pull_request" in i and i["user"]["login"].lower() not in insiders})
    contents = gh.api(f"/repos/{full_name}/contents") or []
    names = [c["name"].lower() for c in contents] if isinstance(contents, list) else []
    repo["has_tests"] = any(n in ("tests", "test", "spec", "__tests__") for n in names)
    repo["has_ci"] = ".github" in names
    repo["has_docs"] = any(n in ("docs", "doc", "documentation") for n in names)
    repo["files_top"] = names[:40]
    if deep:
        readme = gh.api(f"/repos/{full_name}/readme", accept="application/vnd.github.raw", raw=True)
        repo["readme"] = (readme or "")[:8000]
    # 刷星检测：抽样最早的 star 用户，看账号是否大量为新注册、空账号
    age = max(_days_since(repo["created_at"]) or 1, 1)
    if gh.authed and repo["stars"] >= star_check_min and repo["stars"] / age >= 10:  # stargazers 接口需要登录
        try:
            repo["star_check"] = star_check(gh, full_name)
        except RateLimited:
            raise
        except Exception:
            pass
    return repo


def star_check(gh, full_name, sample=12):
    users = gh.api(f"/repos/{full_name}/stargazers", {"per_page": 30}) or []
    step = max(len(users) // sample, 1)
    suspicious = checked = 0
    for u in users[::step][:sample]:
        p = gh.api(f"/users/{u['login']}")
        if not p:
            continue
        checked += 1
        young = (_days_since(p.get("created_at")) or 9999) < 60
        empty = p.get("public_repos", 0) == 0 and p.get("followers", 0) == 0
        if young or empty:
            suspicious += 1
    ratio = suspicious / checked if checked else 0
    return {"checked": checked, "suspicious": suspicious, "ratio": round(ratio, 2), "flag": checked >= 6 and ratio >= 0.6}


# ---------------------------------------------------------------- 人物
def student_signals(*texts):
    text = " | ".join(t for t in texts if t)
    m = _STUDENT_RE.search(text)
    schools = [s.group(0).strip() for s in _SCHOOL_RE.finditer(text)]
    return {"student_likely": bool(m), "student_evidence": m.group(0) if m else None,
            "school_text": schools[0] if schools else None}


def github_person(gh, db, login, max_age_days=7):
    key = "github:" + login.lower()
    cached = db.get_person(key, max_age_days)
    if cached:
        return cached
    u = gh.api(f"/users/{login}")
    if not u:
        return None
    repos = gh.api(f"/users/{login}/repos", {"sort": "created", "per_page": 100, "type": "owner"}) or []
    own = [r for r in repos if not r.get("fork")]
    year = [r for r in own if (_days_since(r.get("created_at")) or 9999) <= 365]
    two_years = [r for r in own if (_days_since(r.get("created_at")) or 9999) <= 730]
    orgs = [o["login"] for o in (gh.api(f"/users/{login}/orgs") or [])]
    try:
        prs = gh.api("/search/issues", {"q": f"author:{login} type:pr is:merged -user:{login}", "per_page": 1})
        merged_external = (prs or {}).get("total_count", 0)
    except RateLimited:
        merged_external = None
    total_stars = sum(r.get("stargazers_count", 0) for r in own)
    shipped = [r for r in year if r.get("stargazers_count", 0) >= 10]
    langs = counter_top([r.get("language") for r in two_years], 8)
    acct_days = _days_since(u.get("created_at")) or 0
    p = {
        "key": key, "platform": "github", "login": u["login"], "url": u["html_url"], "type": u.get("type"),
        "name": u.get("name"), "bio": u.get("bio"), "company": u.get("company"), "blog": u.get("blog"),
        "twitter": u.get("twitter_username"), "account_years": round(acct_days / 365, 1),
        "followers": u.get("followers", 0), "public_repos": u.get("public_repos", 0), "orgs": orgs[:10],
        "own_repos": len(own), "repos_last_year": len(year), "shipped_last_year": len(shipped),
        "total_stars": total_stars, "merged_prs_external": merged_external, "languages_recent": langs,
        "top_repos": [{"name": r["full_name"], "stars": r.get("stargazers_count", 0),
                       "desc": (r.get("description") or "")[:140], "created": (r.get("created_at") or "")[:10]}
                      for r in sorted(own, key=lambda r: -r.get("stargazers_count", 0))[:6]],
        **student_signals(u.get("bio"), u.get("company"), " ".join(orgs)),
    }
    p["objective"] = person_objective(p)
    db.save_person(key, p)
    return p


def person_objective(p):
    """个人客观分（0-10）。学校信息不参与计算。"""
    shipping = min(10.0, p["shipped_last_year"] * 2 + log_scale(p["total_stars"], 5000) * 0.6)
    ext = p.get("merged_prs_external")
    external = log_scale(ext, 100) if ext is not None else None
    recognition = log_scale(p["followers"], 2000)
    growth = min(10.0, 1.5 * len(p["languages_recent"]) + 0.5 * p["repos_last_year"])
    # 账号年轻但产出高，额外加分（早期发现的关键信号）
    efficiency = 0.0
    if p["account_years"] < 3 and p["total_stars"] >= 100:
        efficiency = min(1.5, math.log10(p["total_stars"]) - 1)
    parts = {"shipping": round(shipping, 2), "external": None if external is None else round(external, 2),
             "recognition": round(recognition, 2), "growth": round(growth, 2), "young_high_output": round(efficiency, 2)}
    w = {"shipping": 0.35, "external": 0.25, "recognition": 0.2, "growth": 0.2}
    used = {k: v for k, v in w.items() if parts[k] is not None}
    score = sum(parts[k] * v for k, v in used.items()) / sum(used.values()) + efficiency
    return {"score": round(min(10.0, score), 2), "parts": parts}


def hn_person(db, handle):
    key = "hn:" + handle.lower()
    cached = db.get_person(key)
    if cached:
        return cached
    try:
        u = get_json(f"https://hacker-news.firebaseio.com/v0/user/{handle}.json")
    except Exception:
        return None
    if not u:
        return None
    about = re.sub(r"<[^>]+>", " ", u.get("about") or "")
    p = {"key": key, "platform": "hn", "login": handle, "url": f"https://news.ycombinator.com/user?id={handle}",
         "karma": u.get("karma", 0), "account_years": round((datetime.now(timezone.utc).timestamp() - u.get("created", 0)) / 3.15e7, 1),
         "bio": about[:400], **student_signals(about)}
    gh_link = re.search(r"github\.com/([A-Za-z0-9-]+)", about)
    p["github_login"] = gh_link.group(1) if gh_link else None  # 本人主动留下的链接才关联
    p["objective"] = {"score": round(log_scale(p["karma"], 20000), 2), "parts": {"karma": p["karma"]}}
    db.save_person(key, p)
    return p


def build_people(gh, db, it, deep=False):
    """为一个条目整理“人”的信息：作者 + 核心贡献者。"""
    people, seen = [], set()

    def add_gh(login, role):
        if not login or login.lower() in seen or login.endswith("[bot]"):
            return
        seen.add(login.lower())
        try:
            p = github_person(gh, db, login)
        except RateLimited:
            p = None
        if p and p.get("type") == "User":
            people.append({**p, "role": role})

    repo = it.get("repo") or {}
    for a in it.get("authors") or []:
        if a.get("platform") == "github" and a.get("type") != "Organization":
            add_gh(a["handle"], "作者")
        elif a.get("platform") == "hn" and a.get("handle"):
            hp = hn_person(db, a["handle"])
            if hp:
                people.append({**hp, "role": "发布者"})
                if hp.get("github_login"):
                    add_gh(hp["github_login"], "发布者（GitHub）")
        elif a.get("platform") in ("devpost", "producthunt", "reddit", "hf") and a.get("handle"):
            people.append({"platform": a["platform"], "login": a["handle"], "name": a.get("name"),
                           "role": "成员", "objective": None})
        elif a.get("platform") == "name" and a.get("name"):
            people.append({"platform": "paper", "name": a["name"], "role": "论文作者", "objective": None})
    if repo:
        if repo.get("owner_type") == "User":
            add_gh(repo["owner"], "仓库所有者")
        limit = 3 if deep else 1
        for c in sorted(repo.get("contributors", []), key=lambda c: -c["commits"])[:limit]:
            if c["commits"] >= 5:
                add_gh(c["login"], "核心贡献者")
    team = {
        "size": len([c for c in repo.get("contributors", []) if c["commits"] >= 5]) or len(it.get("authors") or []),
        "contributors": repo.get("contributors", [])[:8],
        "winner": (it.get("extra") or {}).get("winner", False),
        "organization": (it.get("extra") or {}).get("organization"),
    }
    return {"members": people[:12], "team": team}
