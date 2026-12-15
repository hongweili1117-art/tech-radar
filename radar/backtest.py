"""回测：回看 N 天前评过分的项目现在怎么样了，检验评分是否有预测力。

目前自动检查的是 GitHub star 增长（最容易客观获取的结果）。融资、进入加速器等结果
可以在 data/outcomes_manual.csv 里手动补充（列：item_id,success,note），会一并统计。
"""
import csv
import json
import os
from datetime import datetime, timedelta, timezone

import numpy as np

from .db import DB
from .net import GitHub, RateLimited
from .sectors import DIMENSIONS, DIM_ZH, SECTORS


def _rank(a):
    return np.argsort(np.argsort(a)).astype(float)


def spearman(x, y):
    if len(x) < 5:
        return None
    rx, ry = _rank(np.asarray(x)), _rank(np.asarray(y))
    if rx.std() == 0 or ry.std() == 0:
        return None
    return float(np.corrcoef(rx, ry)[0, 1])


def run_backtest(cfg, min_age_days=90, success_growth=5.0):
    db = DB(cfg["general"]["db_path"])
    gh = GitHub()
    cutoff = (datetime.now(timezone.utc) - timedelta(days=min_age_days)).isoformat()
    items = db.query("analyzed_at IS NOT NULL AND analyzed_at <= ? AND github_repo IS NOT NULL", (cutoff,))
    manual = {}
    mpath = os.path.join(os.path.dirname(cfg["general"]["db_path"]), "outcomes_manual.csv")
    if os.path.exists(mpath):
        with open(mpath, encoding="utf-8") as f:
            for row in csv.DictReader(f):
                manual[row["item_id"]] = row.get("success", "").strip().lower() in ("1", "yes", "true", "是")

    rows = []
    for it in items:
        then = (it.get("scores") or {}).get("stars_at_analysis")
        if then is None:
            continue
        try:
            r = gh.api(f"/repos/{it['github_repo']}")
        except RateLimited:
            print("GitHub 额度用完，回测提前结束（建议配置 GITHUB_TOKEN）")
            break
        if not r:
            continue
        now = r["stargazers_count"]
        growth = (now + 1) / (then + 1)
        success = manual.get(it["id"], growth >= success_growth)
        rec = {"stars_then": then, "stars_now": now, "growth": round(growth, 2), "success": success}
        db.save_outcome(it["id"], rec)
        rows.append({"it": it, **rec})
    db.commit()

    if not rows:
        print(f"还没有超过 {min_age_days} 天的已分析项目可以回测。系统需要先运行一段时间。")
        return
    print(f"\n回测样本：{len(rows)} 个项目（分析于 {min_age_days} 天以前）")
    print(f"“成功”定义：star 增长 ≥ {success_growth} 倍，或手动标注\n")
    log_growth = [np.log(r["growth"]) for r in rows]
    finals = [r["it"]["scores"]["final"] for r in rows]
    print(f"综合分 与 增长 的秩相关：{_fmt(spearman(finals, log_growth))}")
    for d in DIMENSIONS:
        vals = [(r["it"]["scores"]["dims"].get(d), lg) for r, lg in zip(rows, log_growth)
                if r["it"]["scores"]["dims"].get(d) is not None]
        if vals:
            print(f"  {DIM_ZH[d]:<6} 秩相关：{_fmt(spearman(*zip(*vals)))}")
    print()
    for tier in ("A", "B", "观察", "C"):
        g = [r for r in rows if r["it"].get("tier") == tier]
        if g:
            rate = sum(r["success"] for r in g) / len(g)
            print(f"  {tier} 档：{len(g)} 个，成功率 {rate:.0%}，增长中位数 {np.median([r['growth'] for r in g]):.2f} 倍")
    for sk in SECTORS:
        g = [r for r in rows if r["it"].get("sector") == sk]
        if len(g) >= 5:
            print(f"  {SECTORS[sk]['zh']}：{len(g)} 个，秩相关 {_fmt(spearman([r['it']['scores']['final'] for r in g], [np.log(r['growth']) for r in g]))}")
    print("\n秩相关 > 0.3 说明该维度有预测力；接近 0 或为负的维度，可以在 radar/sectors.py 里降低权重。")
    if len(rows) >= 40:
        _suggest_weights(rows)


def _suggest_weights(rows):
    """样本够多时，用逻辑回归给出建议权重（只作参考，需人工决定是否采纳）。"""
    from sklearn.linear_model import LogisticRegression
    X = np.asarray([[r["it"]["scores"]["dims"].get(d) or 5 for d in DIMENSIONS] for r in rows])
    y = np.asarray([1 if r["success"] else 0 for r in rows])
    if y.sum() < 5 or y.sum() > len(y) - 5:
        return
    m = LogisticRegression(max_iter=1000).fit(X, y)
    coef = np.clip(m.coef_[0], 0, None)
    if coef.sum() == 0:
        return
    w = coef / coef.sum()
    print("\n根据历史结果拟合的建议权重：" + json.dumps({DIM_ZH[d]: round(float(x), 2) for d, x in zip(DIMENSIONS, w)},
                                                   ensure_ascii=False))


def _fmt(x):
    return "样本不足" if x is None else f"{x:+.2f}"
