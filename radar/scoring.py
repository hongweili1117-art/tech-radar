"""固定评分公式：把 AI 的事实题答案 + 客观数据换算成五个维度分，再按赛道权重汇总。

每一分都能追溯到某个答案或某个数据。没有证据的 AI 评分最高只给 5 分。
"""
import statistics

import numpy as np

from .sectors import SECTORS, DIMENSIONS

TYPE_PTS = {"wrapper": 1, "new_application": 4, "new_engineering": 6, "new_method": 8, "new_principle": 10}
PRIOR_PTS = {"identical_exists": 1, "similar_different_route": 5, "none_found": 9}
BENCH_PTS = {"none": 0, "claimed": 0.3, "measured": 0.8}
ANS_PTS = {"yes": 1.0, "partial": 0.5, "no": 0.0, "unknown": 0.3}
BIG_PTS = {"none": 8, "research_only": 6, "product_launched": 4, "unknown": 5.5}
VERDICT_PTS = {"advantage": 1.5, "neutral": 0, "disadvantage": -1.5}
TEAM_PTS = {"complementary": 0.8, "partial": 0.3, "solo": 0, "unknown": 0}
NO_EVIDENCE = ("无证据", "无依据", "没有证据", "不详", "未知", "")


def _clamp(x, lo=0.0, hi=10.0):
    return max(lo, min(hi, x))


def _has_evidence(text):
    t = (text or "").strip()
    return len(t) >= 6 and not any(t.startswith(n) for n in NO_EVIDENCE if n)


def _capped(score, evidence):
    return score if _has_evidence(evidence) else min(score, 5)


# ---------------------------------------------------------------- 单次分析 → 维度分
def novelty_ai(a):
    n = a["novelty"]
    s = TYPE_PTS[n["innovation_type"]] * 0.55 + PRIOR_PTS[n["prior_art"]] * 0.45
    s += (1 if n["cross_domain"] else 0) + BENCH_PTS[n["benchmark"]]
    return _capped(_clamp(s), n.get("evidence_zh"))


def feasibility_ai(a, sector, repo):
    total = wsum = 0.0
    for key, _q, w, negative in SECTORS[sector]["checks"]:
        ans = a["feasibility"].get(key, {})
        pts = ANS_PTS.get(ans.get("answer"), 0.3)
        if negative and ans.get("answer") in ("yes", "partial", "no"):
            pts = 1 - pts
        if not _has_evidence(ans.get("evidence_zh")):
            pts = min(pts, 0.5)
        total += w * pts
        wsum += w
    s = 10 * total / wsum
    if repo:  # 代码质量的客观信号
        s += 0.3 * bool(repo.get("has_tests")) + 0.3 * bool(repo.get("has_ci"))
    return _clamp(s)


def competition_ai(a, crowd):
    c = a["competition"]
    s = BIG_PTS[c["big_company_status"]] + VERDICT_PTS[c["route_verdict"]] - min(2.0, crowd / 5)
    return _clamp(s)


def person_ai(a):
    p = a["person"]
    vals = [_capped(_clamp(p[k]["score"], 1, 10), p[k].get("evidence_zh"))
            for k in ("technical_depth", "execution", "learning_velocity")]
    return _clamp(sum(vals) / 3 + TEAM_PTS[p["team_complementarity"]])


def person_objective(it):
    scores = [m["objective"]["score"] for m in (it.get("people") or {}).get("members", [])
              if m.get("objective") and m["objective"].get("score") is not None and m.get("platform") == "github"]
    if not scores:
        scores = [m["objective"]["score"] for m in (it.get("people") or {}).get("members", [])
                  if m.get("objective") and m["objective"].get("score") is not None]
    if not scores:
        return None
    top = sorted(scores, reverse=True)[:3]
    bonus = 1.0 if ((it.get("people") or {}).get("team") or {}).get("winner") else 0.0
    return _clamp(0.7 * top[0] + 0.3 * (sum(top) / len(top)) + bonus)


# ---------------------------------------------------------------- 汇总
def score_item(it, samples):
    """samples：同一项目的多次深度分析结果（可为空 = 仅客观指标模式）。"""
    sector = it["sector"]
    weights = SECTORS[sector]["weights"]
    repo = it.get("repo") or {}
    nov = it.get("novelty") or {}
    algo_nov = nov.get("algo_score")
    mom = (it.get("momentum") or {}).get("score")
    p_obj = person_objective(it)
    flags = []

    per_sample = []
    for a in samples:
        per_sample.append({
            "novelty": novelty_ai(a),
            "feasibility": feasibility_ai(a, sector, repo),
            "competition": competition_ai(a, nov.get("crowd", 0)),
            "person": person_ai(a),
        })
    med = {k: statistics.median(s[k] for s in per_sample) for k in ("novelty", "feasibility", "competition", "person")} \
        if per_sample else {}
    spread = max((max(s[k] for s in per_sample) - min(s[k] for s in per_sample))
                 for k in med) if len(per_sample) > 1 else None

    dims, basis = {}, {}
    if med:
        dims["novelty"] = 0.6 * med["novelty"] + 0.4 * (algo_nov if algo_nov is not None else med["novelty"])
        dims["feasibility"] = med["feasibility"]
        dims["competition"] = med["competition"]
        dims["person"] = 0.5 * p_obj + 0.5 * med["person"] if p_obj is not None else med["person"]
        basis = {"novelty": "AI 事实题 60% + 语义距离 40%", "feasibility": "赛道检查清单 + 代码质量",
                 "competition": "大公司进度 + 路线差异 − 拥挤度",
                 "person": "客观产出 50% + AI 评估 50%" if p_obj is not None else "仅 AI 评估（无客观数据）"}
    else:
        if algo_nov is not None:
            dims["novelty"] = algo_nov
        if p_obj is not None:
            dims["person"] = p_obj
        basis = {"novelty": "仅语义距离", "person": "仅客观产出"}
    if mom is not None:
        dims["momentum"] = mom
        basis["momentum"] = "增速百分位 + 外部用户 + 跨平台"
    else:
        dims["momentum"] = 5.0
        basis["momentum"] = "无热度数据，取中值 5"
        flags.append("该来源无热度数据")

    used = {k: w for k, w in weights.items() if k in dims}
    final = sum(dims[k] * w for k, w in used.items()) / sum(used.values())

    # 红旗扣分
    sc = repo.get("star_check") or {}
    if sc.get("flag"):
        flags.append(f"疑似刷星：抽样 {sc['checked']} 个 star 账号中 {sc['suspicious']} 个为新注册/空账号")
        final -= 1.5
    ai_flags = []
    if samples:
        ai_flags = [f for f in samples[0].get("red_flags_zh", []) if f.strip()]
        final -= min(1.5, 0.5 * len(ai_flags))
    final = _clamp(final)

    if not samples:
        confidence = "低（仅客观指标）"
    elif p_obj is None or spread is None:
        confidence = "中"
    else:
        confidence = "高" if spread <= 1.0 else ("中" if spread <= 2.0 else "低（多次评估分歧大）")

    return {
        "dims": {k: round(v, 2) for k, v in dims.items()},
        "basis": basis, "weights": weights, "final": round(final, 2),
        "confidence": confidence, "spread": None if spread is None else round(spread, 2),
        "samples": len(samples), "person_objective": None if p_obj is None else round(p_obj, 2),
        "flags": flags + ai_flags,
    }


def assign_tiers(items):
    """赛道内百分位 + 分档。A：≥7 且前 20%；B：≥5.5；观察：人分高但项目分一般，或置信度低；C：其余。"""
    by_sector = {}
    for it in items:
        by_sector.setdefault(it["sector"], []).append(it)
    for group in by_sector.values():
        finals = np.asarray([g["scores"]["final"] for g in group])
        for it in group:
            s = it["scores"]
            pct = float((np.sum(finals < s["final"]) + 0.5 * np.sum(finals == s["final"])) / len(finals))
            s["sector_pct"] = round(pct, 3)
            person = s["dims"].get("person", 0)
            if s["final"] >= 7 and pct >= 0.8:
                tier = "A"
            elif s["final"] >= 5.5:
                tier = "B"
            elif person >= 7.5 or s["confidence"].startswith("低"):
                tier = "观察"
            else:
                tier = "C"
            it["tier"] = tier


def round_dims(d):
    return {k: d.get(k) for k in DIMENSIONS}
