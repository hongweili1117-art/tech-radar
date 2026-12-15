"""第一层：规则过滤、赛道归类；以及纯数据计算的动量分和算法新颖性。"""
import math
import re
from collections import Counter, defaultdict
from datetime import datetime, timezone

import numpy as np

from .sectors import SECTORS, SECTOR_ORDER, BIG_ORGS, BIG_ORG_KEYWORDS, TUTORIAL_PATTERN, SPAM_PATTERN

_BIG_ORG_RE = re.compile(r"\b(" + "|".join(re.escape(k) for k in BIG_ORG_KEYWORDS) + r")\b", re.I)
PAPER_SOURCES = ("hf_paper", "arxiv")
MAX_PAPER_AUTHORS = 8  # 作者多于这个数的论文多半来自大型实验室，作为参照而不是“年轻创新者”候选

_KW_RE = {sk: [re.compile(r"(?<![\w-])" + re.escape(k) + r"(?![\w-])", re.I) for k in s["keywords"]]
          for sk, s in SECTORS.items()}
_TUT_RE = re.compile(TUTORIAL_PATTERN, re.I)
_SPAM_RE = re.compile(SPAM_PATTERN, re.I)


def item_text(it):
    return " ".join([it.get("title") or "", it.get("description") or "", " ".join(it.get("tags") or [])])


def classify_sector(it):
    """关键词打分。AI 关键词很泛，权重打 0.6 折；有明确赛道提示（arXiv 分类、搜索 topic）时加分。"""
    text = item_text(it).replace("_", " ")
    scores = {sk: sum(1 for r in _KW_RE[sk] if r.search(text)) for sk in SECTOR_ORDER}
    scores["ai"] *= 0.6
    hint = (it.get("extra") or {}).get("sector_hint")
    if hint:
        scores[hint] += 1.5
    best = max(SECTOR_ORDER[::-1], key=lambda k: scores[k])  # 平分时优先非 AI 赛道
    return (best, scores[best]) if scores[best] > 0 else (None, 0.0)


def rule_filter(it, max_paper_authors=None):
    """返回过滤原因；None 表示通过。"""
    src, ex = it["source"], it.get("extra") or {}
    if src == "yc":
        return "YC 已融资公司（竞品参照）"
    author = ((it.get("authors") or [{}])[0].get("handle") or "").lower()
    repo_owner = (it.get("github_repo") or "").split("/")[0].lower()
    org = re.sub(r"\s+", "-", (ex.get("organization") or "").strip().lower())
    if author in BIG_ORGS or repo_owner in BIG_ORGS or org in BIG_ORGS or _BIG_ORG_RE.search(ex.get("organization") or ""):
        return "大机构发布（竞品参照）"
    n_auth = ex.get("n_authors") or len(it.get("authors") or [])
    if src in PAPER_SOURCES and n_auth > (max_paper_authors or MAX_PAPER_AUTHORS):
        return "大团队论文（竞品参照）"
    if ex.get("fork") or ex.get("archived"):
        return "fork 或已归档"
    head = (it.get("title") or "") + " " + (it.get("description") or "")
    if _SPAM_RE.search(head):
        return "疑似破解/越狱/引流内容"
    if _TUT_RE.search(head):
        return "教程/资料列表/作业"
    if len((it.get("description") or "").strip()) < 15 and src not in ("hf_model", "hf_space"):
        return "信息不足"
    if not it.get("sector"):
        return "不在四个赛道"
    return None


# ---------------------------------------------------------------- 动量
def _age_days(it):
    ts = (it.get("repo") or {}).get("created_at") or it.get("created_at") or it.get("first_seen")
    try:
        dt = datetime.fromisoformat(ts.replace("Z", "+00:00"))
        return max((datetime.now(timezone.utc) - dt).total_seconds() / 86400, 1.0)
    except Exception:
        return 7.0


def raw_velocity(it):
    m, src = it.get("metrics") or {}, it["source"]
    age = _age_days(it)
    if src == "github" or (it.get("repo") and src not in ("hackernews", "hf_paper")):
        stars = (it.get("repo") or {}).get("stars", m.get("stars", 0))
        return stars / age if stars else None
    if src == "hackernews":
        return m.get("points", 0) + 2 * m.get("comments", 0)
    if src == "hf_model":
        return m.get("likes", 0) * 10 + m.get("downloads", 0) / 100
    if src == "hf_space":
        return m.get("likes", 0)
    if src == "hf_paper":
        return m.get("upvotes", 0) + m.get("comments", 0)
    if src == "devpost":
        return m.get("likes", 0) + (20 if (it.get("extra") or {}).get("winner") else 0)
    if src == "producthunt":
        return m.get("votes", 0) + m.get("comments", 0)
    return None  # arXiv / Reddit 没有可靠热度数据


def _pct(values, v):
    if not values or v is None:
        return None
    arr = np.asarray(values, dtype=float)
    return float((np.sum(arr < v) + 0.5 * np.sum(arr == v)) / len(arr))


def compute_momentum(items, history):
    """items: 本次候选；history: 同来源近 60 天的条目（用于百分位）。"""
    by_src = defaultdict(list)
    for h in history:
        v = raw_velocity(h)
        if v is not None:
            by_src[h["source"]].append(v)
    repo_sources = defaultdict(set)
    for h in history:
        if h.get("github_repo"):
            repo_sources[h["github_repo"].lower()].add(h["source"])
    ext_issue_vals = [(h.get("repo") or {}).get("external_issues", 0) for h in history if h.get("repo")]
    contrib_vals = [(h.get("repo") or {}).get("n_contributors", 0) for h in history if h.get("repo")]

    for it in items:
        v = raw_velocity(it)
        p = _pct(by_src[it["source"]], v)
        parts, detail = [], {"velocity": round(v, 2) if v is not None else None}
        if p is not None:
            parts.append((0.6, p))
            detail["velocity_pct"] = round(p, 3)
        repo = it.get("repo") or {}
        if repo:
            pe = _pct(ext_issue_vals, repo.get("external_issues", 0))
            pc = _pct(contrib_vals, repo.get("n_contributors", 0))
            parts += [(0.15, pe or 0), (0.1, pc or 0)]
            detail.update(external_issues=repo.get("external_issues", 0), contributors=repo.get("n_contributors", 0))
        n_plat = len(repo_sources.get((it.get("github_repo") or "").lower(), set())) or 1
        detail["platforms"] = n_plat
        parts.append((0.15, min(1.0, (n_plat - 1) / 2)))
        if p is None and not repo:
            it["momentum"] = {"score": None, "note": "该来源没有热度数据", **detail}
            continue
        wsum = sum(w for w, _ in parts)
        it["momentum"] = {"score": round(10 * sum(w * x for w, x in parts) / wsum, 2), **detail}


# ---------------------------------------------------------------- 算法新颖性
def compute_novelty(candidates, corpus):
    """TF-IDF 向量 + 余弦相似度。和更早出现的条目、YC 公司、大机构项目越不相似，越新颖。
    同时统计赛道拥挤度：近 90 天同赛道相似度 > 0.25 的条目数。"""
    from sklearn.feature_extraction.text import TfidfVectorizer

    if not candidates:
        return
    docs = {d["id"]: d for d in corpus}
    for c in candidates:
        docs[c["id"]] = c
    ids = list(docs)
    texts = [item_text(docs[i])[:3000] for i in ids]
    vec = TfidfVectorizer(stop_words="english", ngram_range=(1, 2), min_df=1, max_features=60000, sublinear_tf=True)
    X = vec.fit_transform(texts)
    index = {i: n for n, i in enumerate(ids)}
    cand_idx = [index[c["id"]] for c in candidates]
    sims = (X[cand_idx] @ X.T).toarray()
    now = datetime.now(timezone.utc)

    raw = []
    for row, c in zip(sims, candidates):
        c_seen = c.get("first_seen") or "9999"
        c_repo = (c.get("github_repo") or "").lower()
        best, neighbors, crowd = 0.0, [], 0
        order = np.argsort(-row)
        for j in order[:400]:
            d = docs[ids[j]]
            if d["id"] == c["id"] or (c_repo and (d.get("github_repo") or "").lower() == c_repo):
                continue
            s = float(row[j])
            ref = d["source"] == "yc" or bool(d.get("filtered") and "参照" in d["filtered"])
            earlier = (d.get("first_seen") or "") < c_seen or ref
            if earlier and s > best:
                best = s
            if len(neighbors) < 4 and s > 0.08:
                neighbors.append({"id": d["id"], "title": d.get("title"), "url": d.get("url"),
                                  "source": d["source"], "sim": round(s, 3)})
            try:
                recent = (now - datetime.fromisoformat((d.get("first_seen") or "").replace("Z", "+00:00"))).days <= 90
            except ValueError:
                recent = False
            if s > 0.25 and recent and d.get("sector") == c.get("sector"):
                crowd += 1
        raw.append(1 - best)
        c["novelty"] = {"distance": round(1 - best, 3), "max_sim": round(best, 3),
                        "neighbors": neighbors, "crowd": crowd}
    arr = np.asarray(raw)
    for c, r in zip(candidates, raw):
        pct = float((np.sum(arr < r) + 0.5 * np.sum(arr == r)) / len(arr))
        c["novelty"]["algo_score"] = round(10 * (0.5 * pct + 0.5 * r), 2)


def objective_preselect_score(it):
    """进入 AI 分类前的预排序：动量 + 算法新颖性 + 个人客观分（没有则取中位 5）。"""
    m = (it.get("momentum") or {}).get("score")
    n = (it.get("novelty") or {}).get("algo_score")
    return 0.45 * (m if m is not None else 4.5) + 0.35 * (n if n is not None else 5) + 0.2 * 5


def log_scale(x, full):
    """把计数压缩到 0-10：x=full 时为 10 分。"""
    return 10 * min(1.0, math.log10(1 + max(x, 0)) / math.log10(1 + full))


def counter_top(values, n=5):
    return [k for k, _ in Counter(v for v in values if v).most_common(n)]
