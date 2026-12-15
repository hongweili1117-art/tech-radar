"""主流程：采集 → 归类过滤 → 补充数据 → 动量/新颖性 → AI 分类 → 人物画像 → 深度分析 → 打分 → 报告。"""
import json
import time
from datetime import datetime, timedelta, timezone

from . import collectors
from .ai import AI, AIUnavailable
from .db import DB, now_iso
from .enrich import enrich_repo, build_people
from .metrics import (classify_sector, rule_filter, compute_momentum, compute_novelty, objective_preselect_score,
                      PAPER_SOURCES)
from .net import GitHub, RateLimited
from .scoring import score_item, assign_tiers
from .sectors import SECTOR_ORDER


def log(msg):
    print(f"[{datetime.now():%H:%M:%S}] {msg}", flush=True)


def _days_ago_iso(days):
    return (datetime.now(timezone.utc) - timedelta(days=days)).replace(microsecond=0).isoformat()


def take_with_quota(ranked, n, max_paper_share):
    """按排名取前 n 个，但论文最多占 max_paper_share。论文不够时其他来源补位，反之亦然。"""
    cap = max(1, round(n * max_paper_share))
    out, papers, rest = [], 0, []
    for c in ranked:
        if len(out) >= n:
            break
        if c["source"] in PAPER_SOURCES:
            if papers >= cap:
                rest.append(c)
                continue
            papers += 1
        out.append(c)
    return out + rest[:n - len(out)]


def run(cfg, use_ai=True, sources=None, deep_top_n=None, skip_collect=False):
    t0 = time.time()
    run_start = now_iso()
    db = DB(cfg["general"]["db_path"])
    gh = GitHub()
    lookback = cfg["general"]["lookback_days"]
    since = datetime.now(timezone.utc) - timedelta(days=lookback)
    stats = {"sources": {}, "github_authed": gh.authed}
    if not gh.authed:
        log("提示：未配置 GITHUB_TOKEN，GitHub 每小时只能请求 60 次，人物和仓库信息会很不完整。")

    ai = None
    if use_ai:
        try:
            ai = AI(cfg)
            log("模型分工：" + ai.describe())
            for w in ai.warnings:
                log("  " + w)
        except AIUnavailable as e:
            log(f"AI 不可用（{e}），本次只计算客观指标。")
    stats["ai"] = ai is not None
    if ai:
        stats["ai_models"] = ai.describe()

    # ---------------------------------------------------------- 1. 采集
    if not skip_collect:
        for name, fn in collectors.ALL.items():
            if not cfg["sources"].get(name, True) or (sources and name not in sources):
                continue
            log(f"采集 {name} ...")
            try:
                items = fn(cfg, gh, since) if name == "github" else fn(cfg, since)
            except (RateLimited, Exception) as e:  # 单个来源失败不影响其他来源
                stats["sources"][name] = {"error": str(e)[:200]}
                log(f"  {name} 失败：{str(e)[:150]}")
                continue
            new = sum(db.upsert_item(it) for it in items)
            db.commit()
            stats["sources"][name] = {"fetched": len(items), "new": new}
            log(f"  {name}：{len(items)} 条，新增 {new}")

    # ---------------------------------------------------------- 2. 归类 + 规则过滤
    window_start = run_start if not skip_collect else _days_ago_iso(lookback)
    window = db.query("last_seen >= ?", (window_start,))
    filtered_counts = {}
    seen_titles = set()
    for it in window:
        sector, hits = classify_sector(it)
        it["sector"], it["sector_hits"] = sector, hits
        reason = rule_filter(it, cfg["filters"].get("max_paper_authors"))
        tkey = (it["source"], (it.get("title") or "").strip().lower())
        if not reason and tkey in seen_titles:
            reason = "重复条目"
        seen_titles.add(tkey)
        it["filtered"] = reason
        filtered_counts[reason or "通过"] = filtered_counts.get(reason or "通过", 0) + 1
        db.update(it["id"], sector=sector, sector_hits=hits, filtered=reason)
    db.commit()
    candidates = [it for it in window if not it["filtered"]]
    stats["window"] = len(window)
    stats["filter"] = filtered_counts
    log(f"本期 {len(window)} 条，规则过滤后剩 {len(candidates)} 条")

    # ---------------------------------------------------------- 3. GitHub 仓库补充（轻量）
    star_min = cfg["filters"]["star_check_min_stars"]
    with_repo = [c for c in candidates if c.get("github_repo")]
    with_repo.sort(key=lambda c: -((c.get("metrics") or {}).get("stars") or (c.get("metrics") or {}).get("points") or 0))
    budget = 150 if gh.authed else 6
    done = 0
    for c in with_repo[:budget]:
        if c.get("repo") and (c.get("analyzed_at") or "") > _days_ago_iso(3):
            continue
        try:
            repo = enrich_repo(gh, c["github_repo"], star_min)
        except RateLimited:
            log("  GitHub 额度用完，停止补充仓库信息")
            break
        except Exception as e:
            log(f"  仓库 {c['github_repo']} 获取失败：{str(e)[:100]}")
            continue
        if repo:
            c["repo"] = repo
            db.update(c["id"], repo=repo)
            done += 1
    db.commit()
    log(f"补充了 {done} 个仓库的详细数据")

    # ---------------------------------------------------------- 4. 动量 + 算法新颖性
    history = db.query("first_seen >= ? AND (filtered IS NULL)", (_days_ago_iso(60),))
    hist_by_id = {h["id"]: h for h in history}
    for c in candidates:
        hist_by_id[c["id"]] = c
    compute_momentum(candidates, list(hist_by_id.values()))
    corpus = db.query("first_seen >= ?", (_days_ago_iso(365),))
    compute_novelty(candidates, corpus)
    for c in candidates:
        db.update(c["id"], momentum=c.get("momentum"), novelty=c.get("novelty"))
    db.commit()

    # ---------------------------------------------------------- 5. AI 快速分类
    candidates.sort(key=objective_preselect_score, reverse=True)
    top_n = deep_top_n or cfg["models"]["deep_top_n"]
    paper_share = cfg.get("selection", {}).get("max_paper_share", 0.25)
    pre = take_with_quota(candidates, 150, max(paper_share, 0.4))
    if ai:
        log(f"AI 快速分类 {len(pre)} 条 ...")
        try:
            tri = ai.triage(pre)
        except AIUnavailable as e:
            log(f"AI 不可用（{e}），改为只计算客观指标")
            ai, tri = None, {}
        for c in pre:
            t = tri.get(c["id"])
            if t:
                c["triage"] = t
                if t["sector"] != "none":
                    c["sector"] = t["sector"]
                db.update(c["id"], triage=t, sector=c["sector"])
        db.commit()

        def pick_score(c):
            t = c.get("triage") or {}
            m = (c.get("momentum") or {}).get("score")
            n = (c.get("novelty") or {}).get("algo_score") or 5
            return 0.55 * t.get("score", 0) + 0.25 * (m if m is not None else 4) + 0.2 * n

        pool = [c for c in pre if (c.get("triage") or {}).get("sector", "none") != "none"
                and ((c["triage"]["genuine_innovation"]) or c["triage"]["score"] >= 6)]
        deep_set = take_with_quota(sorted(pool, key=pick_score, reverse=True), top_n, paper_share)
    else:
        deep_set = take_with_quota(pre, top_n, paper_share)

    # ---------------------------------------------------------- 6. 人物画像 + 深度分析
    samples_n = cfg["models"]["samples"]
    for i, c in enumerate(deep_set, 1):
        log(f"[{i}/{len(deep_set)}] {c['title'][:60]}")
        if c.get("github_repo"):
            try:
                repo = enrich_repo(gh, c["github_repo"], star_min, deep=True)
                if repo:
                    c["repo"] = repo
            except RateLimited:
                pass
            except Exception as e:
                log(f"  仓库补充失败：{str(e)[:100]}")
        try:
            c["people"] = build_people(gh, db, c, deep=True)
        except Exception as e:
            log(f"  人物信息失败：{str(e)[:100]}")
            c["people"] = {"members": [], "team": {}}

        analysis = None
        prev = db.get(c["id"]) or {}
        if ai:
            if ai.cached_ok(prev.get("analysis")) and (prev.get("analyzed_at") or "") > _days_ago_iso(14):
                analysis = prev["analysis"]  # 14 天内用同一语言、同一版本分析过，复用，节省费用
                c["research"] = prev.get("research")
            else:
                try:
                    notes = ai.research(c) if cfg["models"]["use_web_search"] else ""
                    c["research"] = notes
                    analysis = ai.deep(c, notes, samples_n)
                except AIUnavailable as e:
                    log(f"  AI 不可用：{e}")
                    ai = None
                except Exception as e:
                    log(f"  深度分析失败：{str(e)[:150]}")
        c["analysis"] = analysis or []
        c["scores"] = score_item(c, c["analysis"])
        c["scores"]["stars_at_analysis"] = (c.get("repo") or {}).get("stars")  # 回测用
        c["final_score"] = c["scores"]["final"]
        db.update(c["id"], repo=c.get("repo"), people=c["people"], research=c.get("research"),
                  analysis=c["analysis"], scores=c["scores"], final_score=c["final_score"],
                  analyzed_at=now_iso() if analysis and analysis is not prev.get("analysis") else prev.get("analyzed_at"))
        db.commit()

    sel = cfg.get("selection", {})
    assign_tiers(deep_set, sel.get("tier_a_floor", 6.0), sel.get("tier_b_floor", 5.0), ai_ran=stats["ai"])
    for c in deep_set:
        if stats["ai"] and not c["scores"]["samples"]:
            c["scores"]["flags"].insert(0, "AI 深度分析失败，仅有客观指标")
    for c in deep_set:
        db.update(c["id"], tier=c["tier"], scores=c["scores"])
    db.commit()

    # ---------------------------------------------------------- 7. 技术动向
    trends = {}
    if ai:
        for sk in SECTOR_ORDER:
            group = [c for c in pre if c.get("sector") == sk and (c.get("triage") or {}).get("sector") == sk]
            if len(group) < 3:
                continue
            log(f"归纳 {sk} 技术动向（{len(group)} 条）...")
            try:
                t = ai.trends(sk, group, db.last_trend(sk, datetime.now().strftime("%Y-%m-%d")))
            except Exception as e:
                log(f"  失败：{str(e)[:120]}")
                continue
            if t:
                trends[sk] = t
                db.save_trend(sk, t)
        db.commit()

    references = [r for r in window if r["filtered"] and "参照" in r["filtered"]]
    stats["elapsed_min"] = round((time.time() - t0) / 60, 1)
    stats["github_calls"] = gh.calls
    if ai:
        stats["ai_usage"] = ai.usage
    return {
        "date": datetime.now().strftime("%Y-%m-%d %H:%M"), "lookback_days": lookback, "stats": stats,
        "language": cfg["general"].get("language", "zh"),
        "deep": deep_set, "others": [c for c in pre if c not in deep_set][:60],
        "trends": trends, "references": references,
    }


def dump_json(result, path, public=False):
    def slim(it):
        keep = ("id", "source", "title", "url", "sector", "tier", "final_score", "scores", "triage", "momentum",
                "novelty", "people", "analysis", "research")
        d = {k: it.get(k) for k in keep if not (public and k == "people")}
        if public and d.get("scores"):
            d["scores"] = {k: v for k, v in d["scores"].items() if k not in ("person_objective",)}
            d["scores"]["dims"] = {k: v for k, v in d["scores"]["dims"].items() if k != "person"}
        if public and d.get("analysis"):
            d["analysis"] = [{k: v for k, v in a.items() if k != "person"} for a in d["analysis"]]
        if it.get("repo"):
            d["repo"] = {k: v for k, v in it["repo"].items() if k != "readme"}
        return d
    out = {**result, "deep": [slim(i) for i in result["deep"]], "others": [slim(i) for i in result["others"]],
           "references": [{"id": r["id"], "title": r["title"], "url": r["url"], "sector": r.get("sector")}
                          for r in result["references"]]}
    with open(path, "w", encoding="utf-8") as f:
        json.dump(out, f, ensure_ascii=False, indent=1)
