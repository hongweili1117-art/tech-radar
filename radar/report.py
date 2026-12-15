"""生成 HTML 简报（单文件，双击即可打开）。

render(result, lang="zh"|"en", public=False)
- lang：页面文字语言。AI 写的分析内容的语言由 config.toml 的 general.language 决定（分析时就定了）。
- public=True：公开版。不含人物卡片、个人/团队评分和团队评估，只保留项目、技术和趋势。
"""
from html import escape

from .sectors import SECTORS, SECTOR_ORDER, DIMENSIONS, DIM_ZH, DIM_EN, SECTOR_EN, CHECK_EN

_LANG = "zh"


def t(zh, en):
    return en if _LANG == "en" else zh


def _m(d_zh, d_en):
    """取当前语言的字典。"""
    return d_en if _LANG == "en" else d_zh


SRC_ZH = {"github": "GitHub", "hackernews": "Hacker News", "hf_model": "HF 模型", "hf_space": "HF Space",
          "hf_paper": "HF 论文", "arxiv": "arXiv", "devpost": "Devpost 黑客松", "yc": "YC",
          "producthunt": "Product Hunt", "reddit": "Reddit"}
SRC_EN = {"github": "GitHub", "hackernews": "Hacker News", "hf_model": "HF model", "hf_space": "HF Space",
          "hf_paper": "HF paper", "arxiv": "arXiv", "devpost": "Devpost hackathon", "yc": "YC",
          "producthunt": "Product Hunt", "reddit": "Reddit"}
ANS = ({"yes": "是", "partial": "部分", "no": "否", "unknown": "未知"},
       {"yes": "Yes", "partial": "Partly", "no": "No", "unknown": "Unknown"})
TYPE = ({"wrapper": "套壳/整合", "new_application": "新应用场景", "new_engineering": "新工程方案",
         "new_method": "新方法/算法", "new_principle": "新原理/范式"},
        {"wrapper": "Wrapper/integration", "new_application": "New application", "new_engineering": "New engineering",
         "new_method": "New method/algorithm", "new_principle": "New principle/paradigm"})
PRIOR = ({"identical_exists": "已有几乎相同的方案", "similar_different_route": "有同类但路线不同", "none_found": "未找到同类"},
         {"identical_exists": "Near-identical solution exists", "similar_different_route": "Similar work, different route",
          "none_found": "No similar work found"})
BENCH = ({"none": "无", "claimed": "仅声称", "measured": "有实测"},
         {"none": "None", "claimed": "Claimed only", "measured": "Measured"})
BIG = ({"none": "大公司未涉足", "research_only": "大公司仅有论文/研究", "product_launched": "大公司已有产品", "unknown": "未知"},
       {"none": "No big-company activity", "research_only": "Big companies: research only",
        "product_launched": "Big companies: product launched", "unknown": "Unknown"})
VERDICT = ({"advantage": "路线有优势", "neutral": "路线中性", "disadvantage": "路线处于劣势"},
           {"advantage": "Route has an edge", "neutral": "Route neutral", "disadvantage": "Route at a disadvantage"})
TEAM = ({"solo": "单人", "partial": "部分互补", "complementary": "互补", "unknown": "未知"},
        {"solo": "Solo", "partial": "Partly complementary", "complementary": "Complementary", "unknown": "Unknown"})
STATUS = ({"new": "新出现", "rising": "升温", "steady": "持平", "cooling": "降温"},
          {"new": "New", "rising": "Rising", "steady": "Steady", "cooling": "Cooling"})
STAGE = ({"idea": "想法", "prototype": "原型", "product": "可用产品", "traction": "有用户/收入", "unknown": "未知"},
         {"idea": "Idea", "prototype": "Prototype", "product": "Usable product", "traction": "Traction", "unknown": "Unknown"})
MARKET = ({"niche": "小众", "medium": "中等", "large": "大", "unknown": "未知"},
          {"niche": "Niche", "medium": "Medium", "large": "Large", "unknown": "Unknown"})
BM = ({"clear": "清晰", "plausible": "可能成立", "unclear": "不清楚"},
      {"clear": "Clear", "plausible": "Plausible", "unclear": "Unclear"})
INDEP = ({"yes": "是", "partial": "部分", "no": "否（隶属大机构）", "unknown": "未知"},
         {"yes": "Yes", "partial": "Partly", "no": "No (part of a large org)", "unknown": "Unknown"})
TIER_EN = {"A": "A", "B": "B", "观察": "Watch", "C": "C"}
CONF_EN = {"高": "High", "中": "Medium", "低（仅客观指标）": "Low (objective data only)",
           "低（多次评估分歧大）": "Low (evaluations disagree)"}


def L(pair, key):
    return pair[1 if _LANG == "en" else 0].get(key, key)


def sector_name(sk):
    return (SECTOR_EN if _LANG == "en" else {k: v["zh"] for k, v in SECTORS.items()}).get(sk, t("未分类", "Unclassified"))


def dim_name(d):
    return _m(DIM_ZH, DIM_EN)[d]


def src_name(s):
    return _m(SRC_ZH, SRC_EN).get(s, s)


def tier_name(x):
    return TIER_EN.get(x, x) if _LANG == "en" else x


def check_q(key, q_zh):
    return CHECK_EN.get(key, q_zh) if _LANG == "en" else q_zh


def pct(v):
    return "—" if v is None else f"{v * 10:.0f}%"


CSS = """
:root{--bg:#f6f7f9;--card:#fff;--ink:#1d2330;--muted:#6b7280;--line:#e5e7eb;--accent:#2f5bea;
--a:#0f9d58;--b:#2f5bea;--c:#9aa0a6;--w:#e8a317;--bad:#d93025;--inv:#0e7490}
*{box-sizing:border-box}body{margin:0;font:14px/1.6 -apple-system,"Segoe UI","Microsoft YaHei",sans-serif;background:var(--bg);color:var(--ink)}
header{background:#111827;color:#fff;padding:24px 32px}header h1{margin:0 0 4px;font-size:22px}
header .sub{color:#cbd5e1;font-size:13px}main{max-width:1180px;margin:0 auto;padding:20px}
nav{position:sticky;top:0;z-index:5;background:var(--bg);padding:10px 0;display:flex;gap:8px;flex-wrap:wrap}
nav button{border:1px solid var(--line);background:#fff;border-radius:16px;padding:5px 14px;cursor:pointer;font-size:13px}
nav button.on{background:var(--accent);color:#fff;border-color:var(--accent)}
h2{font-size:18px;margin:28px 0 12px;border-left:4px solid var(--accent);padding-left:10px}
.card{background:var(--card);border:1px solid var(--line);border-radius:10px;padding:16px 18px;margin:12px 0}
.grid{display:grid;grid-template-columns:repeat(auto-fill,minmax(330px,1fr));gap:12px}
.stats{display:flex;gap:12px;flex-wrap:wrap}.stat{background:#fff;border:1px solid var(--line);border-radius:8px;padding:10px 14px;min-width:120px}
.stat b{display:block;font-size:20px}.muted{color:var(--muted);font-size:12.5px}
.tag{display:inline-block;font-size:12px;border-radius:4px;padding:1px 7px;margin-right:4px;background:#eef1f6;color:#374151}
.tier{font-weight:700;color:#fff;border-radius:6px;padding:2px 9px;font-size:13px}
.tA{background:var(--a)}.tB{background:var(--b)}.tC{background:var(--c)}.tW{background:var(--w)}
.top{display:flex;justify-content:space-between;gap:12px;align-items:flex-start}
.title{font-size:16px;font-weight:600}.title a{color:var(--ink);text-decoration:none}.title a:hover{color:var(--accent)}
.score{text-align:right;min-width:150px}.score b{font-size:26px}
.kpis{display:flex;gap:10px;flex-wrap:wrap;margin:10px 0}.kpi{border:1px solid var(--line);border-radius:8px;padding:6px 12px;min-width:110px}
.kpi b{display:block;font-size:20px}.kpi.inv{border-color:var(--inv)}.kpi.inv b{color:var(--inv)}
.bars{display:grid;grid-template-columns:110px 1fr 52px;gap:4px 8px;align-items:center;margin:10px 0;font-size:12.5px}
.bar{height:8px;background:#eef1f6;border-radius:4px;overflow:hidden}.bar i{display:block;height:100%;background:var(--accent)}
.bar.person i{background:#7c3aed}.bar.unv i{background:#c4b5fd}details{margin-top:8px}summary{cursor:pointer;color:var(--accent);font-size:13px}
table{border-collapse:collapse;width:100%;font-size:13px;margin:6px 0}td,th{border-bottom:1px solid var(--line);padding:5px 6px;text-align:left;vertical-align:top}
th{color:var(--muted);font-weight:500}table.chk td:nth-child(2){white-space:nowrap;font-weight:600}table.chk td:first-child{width:45%}.flag{color:var(--bad)}.person{border-left:3px solid #7c3aed}
.ev{color:var(--muted);font-size:12px}.kv span{margin-right:12px;white-space:nowrap}
.plain{background:#f0f7ff;border-radius:8px;padding:10px 14px;margin:8px 0}.plain div+div{margin-top:4px}
.note{background:#fff7ed;border:1px solid #fed7aa;border-radius:8px;padding:10px 14px;font-size:13px}
pre{white-space:pre-wrap;background:#f8fafc;border:1px solid var(--line);padding:10px;border-radius:6px;font-size:12.5px}
"""

JS = """
document.querySelectorAll('nav button').forEach(b=>b.onclick=()=>{
 document.querySelectorAll('nav button').forEach(x=>x.classList.remove('on'));b.classList.add('on');
 const s=b.dataset.s;document.querySelectorAll('[data-sector]').forEach(e=>{
  e.style.display=(s==='all'||e.dataset.sector===s)?'':'none'})});
"""


def e(x):
    return escape(str(x)) if x is not None else ""


def link(url, text):
    return f'<a href="{e(url)}" target="_blank" rel="noopener">{e(text)}</a>' if url else e(text)


def sector_tag(sk):
    return f'<span class="tag">{e(sector_name(sk))}</span>'


def tier_badge(tier):
    cls = {"A": "tA", "B": "tB", "C": "tC", "观察": "tW"}.get(tier, "tC")
    return f'<span class="tier {cls}">{e(tier_name(tier))}</span>'


def flags_of(a):
    if a.get("red_flags") is not None:
        return [(f["text_zh"], f["severity"]) for f in a["red_flags"] if (f.get("text_zh") or "").strip()]
    return [(f, "minor") for f in a.get("red_flags_zh", []) if f.strip()]


def sys_flag(f):
    """程序自己产生的提示（非 AI）：刷星为严重，其余为提示。"""
    if f.startswith("疑似刷星"):
        return (t(f, "Possible star farming: many stargazers are brand-new or empty accounts"), "major")
    if f.startswith("AI 深度分析失败"):
        return (t(f, "AI deep analysis failed; objective metrics only"), "major")
    if f == "该来源无热度数据":
        return (t(f, "No momentum data for this source"), "minor")
    return (f, "minor")


def bars(scores, public):
    rows = []
    eff = scores.get("effective_weights") or scores["weights"]
    for d in DIMENSIONS:
        if public and d == "person":
            continue
        v = scores["dims"].get(d)
        w = eff.get(d, scores["weights"].get(d, 0))
        cls = ("person" + ("" if scores.get("person_verified", True) else " unv")) if d == "person" else ""
        note = "" if d != "person" or scores.get("person_verified", True) else t("（待核实）", " (unverified)")
        rows.append(f'<div>{dim_name(d)}{note} <span class="muted">{w*100:.0f}%</span></div>'
                    f'<div class="bar {cls}"><i style="width:{0 if v is None else v*10:.0f}%"></i></div><div>{pct(v)}</div>')
    return '<div class="bars">' + "".join(rows) + "</div>"


def project_card(it, rank, public):
    s = it["scores"]
    a = (it.get("analysis") or [None])[0]
    tr = it.get("triage") or {}
    head_desc = (a or {}).get("one_liner_zh") or tr.get("summary_zh") or (it.get("description") or "")[:200]
    rp = s.get("run_pct")
    conf = CONF_EN.get(s["confidence"], s["confidence"]) if _LANG == "en" else s["confidence"]
    out = [f'<div class="card" data-sector="{e(it["sector"])}">',
           '<div class="top"><div>',
           f'<div class="title">#{rank} {link(it.get("url"), it["title"])}</div>',
           f'<div>{sector_tag(it["sector"])}<span class="tag">{src_name(it["source"])}</span>'
           + (f'<span class="tag">{e(a["subfield_zh"])}</span>' if a else "")
           + (f'<span class="tag">GitHub: {link("https://github.com/"+it["github_repo"], it["github_repo"])}</span>'
              if it.get("github_repo") and it["source"] != "github" else "") + "</div>",
           f'<div style="margin-top:6px">{e(head_desc)}</div>',
           '</div><div class="score">',
           f'{tier_badge(it.get("tier", "C"))}<br><b>{pct(s["final"])}</b>',
           f'<div class="muted">{t("综合分", "Overall score")}'
           + (f' · {t("本期超过", "beats")} {rp*100:.0f}%' if rp is not None else "") + '</div>',
           f'<div class="muted">{t("置信度", "Confidence")}: {e(conf)}</div></div></div>']
    # 单独展示的关键指标
    kp = [("novelty", t("新颖性", "Novelty")), ("feasibility", t("可行性", "Feasibility"))]
    kpis = "".join(f'<div class="kpi"><b>{pct(s["dims"].get(k))}</b><span class="muted">{lbl}</span></div>' for k, lbl in kp)
    kpis += (f'<div class="kpi inv"><b>{pct(s.get("investment"))}</b><span class="muted">'
             f'{t("投资潜力（不计入综合分）", "Investment potential (not in overall)")}</span></div>')
    out.append(f'<div class="kpis">{kpis}</div>')
    out.append(bars(s, public))
    plain = (a or {}).get("plain")
    if plain:
        out.append(f'<div class="plain"><div><b>{t("它在做什么", "What it does")}:</b> {e(plain["what_zh"])}</div>'
                   f'<div><b>{t("为什么值得关注", "Why it matters")}:</b> {e(plain["why_matters_zh"])}</div>'
                   + (f'<div class="ev">{t("术语", "Terms")}: ' + "；".join(f'<b>{e(j["term"])}</b> = {e(j["meaning_zh"])}'
                                                                     for j in plain.get("jargon", [])) + "</div>"
                      if plain.get("jargon") else "") + "</div>")
    if a:
        if not plain:
            out.append(f'<div><b>{t("创新点", "Innovation")}:</b> {e(a["innovation_point_zh"])}</div>')
        out.append(f'<div><b>{t("投资视角", "Investment view")}:</b> {e(a["investment_view_zh"])}</div>')
    ai_texts = [x for x, _ in flags_of(a)] if a else []
    flag_list = [sys_flag(f) for f in s.get("flags", []) if f not in ai_texts]
    if a:
        flag_list += flags_of(a)[:3]
    for f, sev in flag_list[:4]:
        mark = "⚠" if sev == "major" else "·"
        out.append(f'<div class="{"flag" if sev == "major" else "ev"}">{mark} {e(f)}</div>')

    det = []
    if plain:
        det.append(f"<h4>{t('技术版说明（给专业读者）', 'Technical summary (for specialists)')}</h4>"
                   f"<div>{e(a['innovation_point_zh'])}</div>")
    if a:
        n = a["novelty"]
        det.append(f"<h4>{t('新颖性', 'Novelty')}</h4><div class='kv'>"
                   f"<span>{t('创新类型', 'Type')}: {L(TYPE, n['innovation_type'])}</span>"
                   f"<span>{t('同类方案', 'Prior art')}: {L(PRIOR, n['prior_art'])}</span>"
                   f"<span>{t('跨领域组合', 'Cross-domain')}: {t('是', 'Yes') if n['cross_domain'] else t('否', 'No')}</span>"
                   f"<span>{t('对比实验', 'Benchmarks')}: {L(BENCH, n['benchmark'])}</span>"
                   f"<span>{t('语义距离分', 'Semantic distance')}: {pct((it.get('novelty') or {}).get('algo_score'))}</span></div>"
                   f"<div class='ev'>{t('依据', 'Evidence')}: {e(n['evidence_zh'])}</div>")
        rows = "".join(
            f"<tr><td>{e(check_q(k, q))}{t('（风险项）', ' (risk item)') if neg else ''}</td>"
            f"<td>{L(ANS, a['feasibility'].get(k, {}).get('answer', '—'))}</td>"
            f"<td class='ev'>{e(a['feasibility'].get(k, {}).get('evidence_zh', ''))}</td></tr>"
            for k, q, _w, neg in SECTORS[it["sector"]]["checks"])
        det.append(f"<h4>{t('可行性检查', 'Feasibility checklist')}</h4><table class='chk'><tr><th>{t('问题', 'Question')}</th>"
                   f"<th>{t('回答', 'Answer')}</th><th>{t('依据', 'Evidence')}</th></tr>{rows}</table>"
                   f"<div><b>{t('主要风险', 'Main risks')}:</b> {e(a['feasibility_risk_zh'])}</div>")
        c = a["competition"]
        players = "".join(f"<li>{link(p['url'], p['name'])}: {e(p['what_zh'])}</li>" for p in c["players"])
        det.append(f"<h4>{t('竞争格局', 'Competition')}</h4><div class='kv'><span>{L(BIG, c['big_company_status'])}</span>"
                   f"<span>{L(VERDICT, c['route_verdict'])}</span>"
                   f"<span>{t('近 90 天同赛道相似项目', 'Similar items in sector, last 90 days')}: {(it.get('novelty') or {}).get('crowd', 0)}</span></div>"
                   f"<ul>{players}</ul><div><b>{t('路线差异', 'How the route differs')}:</b> {e(c['route_difference_zh'])}</div>")
        inv = a.get("investment")
        if inv:
            det.append(f"<h4>{t('投资潜力', 'Investment potential')}</h4><div class='kv'>"
                       f"<span>{t('阶段', 'Stage')}: {L(STAGE, inv['stage'])}</span>"
                       f"<span>{t('市场规模', 'Market size')}: {L(MARKET, inv['market_size'])}</span>"
                       f"<span>{t('商业模式', 'Business model')}: {L(BM, inv['business_model'])}</span>"
                       f"<span>{t('可独立投资', 'Independently investable')}: {L(INDEP, inv['independent_team'])}</span></div>"
                       f"<div class='ev'>{t('依据', 'Evidence')}: {e(inv['evidence_zh'])}</div>")
        if it.get("research"):
            det.append(f"<details><summary>{t('联网调研笔记', 'Web research notes')}</summary><pre>{e(it['research'])}</pre></details>")
    nb = (it.get("novelty") or {}).get("neighbors") or []
    if nb:
        det.append(f"<h4>{t('数据库中最相似的条目', 'Most similar items in the database')}</h4><ul>" + "".join(
            f"<li>{link(x['url'], x['title'])} <span class='muted'>{src_name(x['source'])} · {t('相似度', 'similarity')} {x['sim']}</span></li>"
            for x in nb) + "</ul>")
    if not public:
        m = it.get("momentum") or {}
        det.append(f"<h4>{t('评分依据', 'Scoring basis')}</h4><div class='kv'>" + "".join(
            f"<span>{dim_name(k)}: {e(v)}</span>" for k, v in s["basis"].items()) + "</div>"
            f"<div class='muted'>{t('动量明细', 'Momentum detail')}: {e({k: v for k, v in m.items() if k != 'score'})} · "
            f"{t('深度评估次数', 'Evaluations')}: {s['samples']}"
            + (f" ({e(', '.join(x.get('_model', '?') for x in it.get('analysis') or []))})" if it.get("analysis") else "")
            + (f" · {t('多次评估最大分差', 'Max spread')}: {s['spread']}" if s.get("spread") is not None else "") + "</div>")
    out.append(f"<details><summary>{t('展开详细分析', 'Show full analysis')}</summary>{''.join(det)}</details></div>")
    return "".join(out)


def person_cards(it):
    members = (it.get("people") or {}).get("members") or []
    a = (it.get("analysis") or [None])[0]
    team = (it.get("people") or {}).get("team") or {}
    cards = []
    for p in members:
        if p.get("platform") == "paper":
            continue
        name = p.get("name") or p.get("login")
        url = p.get("url") or (f"https://github.com/{p['login']}" if p.get("platform") == "github" else None)
        obj = p.get("objective") or {}
        kv = []
        for k, lz, le in (("account_years", "账号年限", "Account age (yrs)"), ("followers", "关注者", "Followers"),
                          ("total_stars", "作品总 star", "Total stars"),
                          ("shipped_last_year", "近一年有影响力项目", "Notable projects, last year"),
                          ("merged_prs_external", "给他人项目合并 PR", "Merged PRs to others' repos"),
                          ("karma", "HN karma", "HN karma")):
            if p.get(k) is not None:
                kv.append(f"<span>{t(lz, le)}: {e(p[k])}</span>")
        if p.get("languages_recent"):
            kv.append(f"<span>{t('近两年语言', 'Recent languages')}: {e(', '.join(p['languages_recent']))}</span>")
        student = ""
        if p.get("student_likely") or p.get("school_text"):
            student = (f"<div class='muted'>{t('疑似在校生', 'Likely student')}: "
                       f"{t('是', 'yes') if p.get('student_likely') else t('未知', 'unknown')}"
                       f" ({t('依据', 'evidence')}: {e(p.get('student_evidence') or '—')})"
                       + (f" · {t('学校', 'School')}: {e(p['school_text'])}" if p.get("school_text") else "")
                       + f" · <i>{t('仅展示，不计分', 'shown only, not scored')}</i></div>")
        tops = "".join(f"<li>{link('https://github.com/'+r['name'], r['name'])} ★{r['stars']} <span class='muted'>{e(r['desc'])}</span></li>"
                       for r in (p.get("top_repos") or [])[:3])
        cards.append(
            f"<div class='card person' data-sector='{e(it['sector'])}'>"
            f"<div class='title'>{link(url, name)} <span class='muted'>· {e(p.get('role'))} · {e(p.get('platform'))}</span></div>"
            f"<div class='muted'>{t('相关项目', 'Project')}: {link(it.get('url'), it['title'])}</div>"
            + (f"<div>{e(p.get('bio'))}</div>" if p.get("bio") else "")
            + student
            + f"<div class='kv'>{''.join(kv)}</div>"
            + (f"<div>{t('客观产出分', 'Objective output score')}: <b>{pct(obj.get('score'))}</b> <span class='muted'>{e(obj.get('parts'))}</span></div>"
               if obj.get("score") is not None else "")
            + (f"<ul>{tops}</ul>" if tops else "") + "</div>")
    if not cards and not a:
        return ""
    summary = ""
    if a:
        pa = a["person"]
        rows = "".join(f"<tr><td>{lbl}</td><td><b>{pa[k]['score']}</b>/10</td><td class='ev'>{e(pa[k]['evidence_zh'])}</td></tr>"
                       for k, lbl in (("technical_depth", t("技术深度", "Technical depth")),
                                      ("execution", t("执行力", "Execution")),
                                      ("learning_velocity", t("成长速度", "Learning velocity"))))
        verified = it["scores"].get("person_verified", True)
        summary = (f"<div class='card' data-sector='{e(it['sector'])}'><div class='title'>{link(it.get('url'), it['title'])} · "
                   f"{t('团队评估', 'Team assessment')}</div>"
                   + ("" if verified else f"<div class='note'>{t('没有可核实的个人产出数据，以下为 AI 根据项目材料的推断，待核实；此维度在综合分中只按一半权重计。', 'No verifiable individual track record; the ratings below are AI inferences from project material and are unverified. This dimension counts at half weight in the overall score.')}</div>")
                   + f"<div>{e(pa['summary_zh'])}</div><table><tr><th>{t('维度', 'Dimension')}</th><th>{t('AI 评分', 'AI rating')}</th>"
                   f"<th>{t('依据', 'Evidence')}</th></tr>{rows}</table>"
                   f"<div class='kv'><span>{t('团队互补性', 'Complementarity')}: {L(TEAM, pa['team_complementarity'])}</span>"
                   f"<span>{t('核心成员数', 'Core members')}: {e(team.get('size'))}</span>"
                   + (f"<span>{t('黑客松获奖', 'Hackathon winner')}</span>" if team.get("winner") else "")
                   + (f"<span>{t('机构', 'Organization')}: {e(team.get('organization'))}</span>" if team.get("organization") else "")
                   + f"</div><div class='ev'>{e(pa['team_note_zh'])}</div>"
                   f"<div>{t('个人/团队维度分', 'Team dimension score')}: <b>{pct(it['scores']['dims'].get('person'))}</b> "
                   f"<span class='muted'>({e(it['scores']['basis'].get('person'))})</span></div></div>")
    return summary + "".join(cards)


def render(result, lang="zh", public=False):
    global _LANG
    _LANG = lang
    st = result["stats"]
    deep = sorted(result["deep"], key=lambda x: -x["scores"]["final"])
    tiers = {x: sum(1 for d in deep if d.get("tier") == x) for x in ("A", "B", "观察", "C")}
    usage = st.get("ai_usage")
    content_lang = result.get("language", "zh")
    title = t("技术与人才雷达", "Tech & Talent Radar") + (t("（公开版）", " (public edition)") if public else "")
    mode = t("AI 深度分析", "AI deep analysis") if st.get("ai") else t("仅客观指标", "Objective metrics only")

    h = [f"<!DOCTYPE html><html lang='{lang}'><head><meta charset='utf-8'><meta name='viewport' content='width=device-width,initial-scale=1'>"
         f"<title>{e(title)} {e(result['date'])}</title><style>{CSS}</style></head><body>",
         f"<header><h1>{e(title)}</h1><div class='sub'>{e(result['date'])} · "
         f"{t('回看', 'Lookback')} {result['lookback_days']} {t('天', 'days')} · {mode}</div></header><main>"]
    if content_lang != lang:
        h.append(f"<div class='note'>{t('注意：本报告中 AI 生成的分析内容是英文的。', 'Note: the AI-written analysis in this report is in Chinese. Set general.language = \"en\" in config.toml and re-run to get it in English.')}</div>")
    h.append(f"<nav><button class='on' data-s='all'>{t('全部', 'All')}</button>"
             + "".join(f"<button data-s='{sk}'>{sector_name(sk)}</button>" for sk in SECTOR_ORDER) + "</nav>")
    h.append("<div class='stats'>"
             f"<div class='stat'><b>{st.get('window', 0)}</b><span class='muted'>{t('本期抓取', 'Items collected')}</span></div>"
             f"<div class='stat'><b>{st.get('filter', {}).get('通过', 0)}</b><span class='muted'>{t('规则过滤后', 'After filtering')}</span></div>"
             f"<div class='stat'><b>{len(deep)}</b><span class='muted'>{t('深度分析', 'Deep-analysed')}</span></div>"
             + "".join(f"<div class='stat'><b>{n}</b><span class='muted'>{t(x + ' 档', 'Tier ' + tier_name(x))}</span></div>"
                       for x, n in tiers.items())
             + "</div>")

    # 技术动向
    h.append(f"<h2>{t('一、技术动向（细分方向）', '1. Technology trends (fine-grained)')}</h2>")
    if result["trends"]:
        titles = {i["id"]: i for i in deep + result["others"]}
        for sk in SECTOR_ORDER:
            tr = result["trends"].get(sk)
            if not tr:
                continue
            h.append(f"<div class='card' data-sector='{sk}'><div class='title'>{sector_name(sk)}</div><div>{e(tr['overview_zh'])}</div><div class='grid'>")
            for th in tr["themes"]:
                items = "".join(f"<li>{link(titles[i]['url'], titles[i]['title'])}</li>" for i in th["item_ids"] if i in titles)
                h.append(f"<div class='card'><b>{e(th['name_zh'])}</b> <span class='tag'>{L(STATUS, th['status'])}</span>"
                         f"<div>{e(th['description_zh'])}</div><div class='ev'>{t('为什么是现在', 'Why now')}: {e(th['why_now_zh'])}</div><ul>{items}</ul></div>")
            h.append("</div></div>")
    else:
        h.append(f"<div class='card muted'>{t('技术动向需要 AI 归纳，本次未运行 AI。', 'Trends need the AI step, which did not run.')}</div>")

    # 项目榜单
    h.append(f"<h2>{t('二、项目榜单（按综合分排序）', '2. Project ranking (by overall score)')}</h2>")
    h += [project_card(it, i, public) for i, it in enumerate(deep, 1)]

    sec = 3
    if not public:
        h.append(f"<h2>{t('三、人物与团队', '3. People and teams')}</h2><div class='muted'>"
                 f"{t('只使用本人公开填写的职业信息。学校背景仅展示，不参与任何评分。', 'Only professional information people published themselves. School is shown but never scored.')}</div>")
        h += [person_cards(it) for it in deep]
        sec = 4
    num = lambda: {3: t("三、", "3. "), 4: t("四、", "4. "), 5: t("五、", "5. "), 6: t("六、", "6. ")}[sec]  # noqa: E731

    if result["others"]:
        rows = "".join(
            f"<tr data-sector='{e(o.get('sector'))}'><td>{link(o.get('url'), o['title'])}</td><td>{src_name(o['source'])}</td>"
            f"<td>{sector_tag(o.get('sector'))}</td><td>{e((o.get('triage') or {}).get('summary_zh') or (o.get('description') or '')[:120])}</td>"
            f"<td>{e((o.get('triage') or {}).get('score', '—'))}</td></tr>" for o in result["others"])
        h.append(f"<h2>{num()}{t('其他值得关注（未进入深度分析）', 'Also worth watching (not deep-analysed)')}</h2><div class='card'><table>"
                 f"<tr><th>{t('项目', 'Project')}</th><th>{t('来源', 'Source')}</th><th>{t('赛道', 'Sector')}</th>"
                 f"<th>{t('概述', 'Summary')}</th><th>{t('初筛分', 'Triage')}</th></tr>{rows}</table></div>")
        sec += 1

    refs = [r for r in result["references"] if r.get("source") == "yc" and r.get("sector")]
    if refs:
        rows = "".join(f"<tr data-sector='{e(r['sector'])}'><td>{link(r['url'], r['title'])}</td><td>{sector_tag(r['sector'])}</td>"
                       f"<td>{e((r.get('extra') or {}).get('batch'))}</td><td>{e((r.get('description') or '')[:160])}</td></tr>" for r in refs[:60])
        h.append(f"<h2>{num()}{t('最新 YC 同赛道公司（已融资对照）', 'Latest YC companies in these sectors (funded reference)')}</h2>"
                 f"<div class='card'><table><tr><th>{t('公司', 'Company')}</th><th>{t('赛道', 'Sector')}</th><th>{t('批次', 'Batch')}</th>"
                 f"<th>{t('简介', 'About')}</th></tr>{rows}</table></div>")
        sec += 1

    # 方法
    wrows = "".join(f"<tr><td>{sector_name(sk)}</td>" + "".join(f"<td>{int(SECTORS[sk]['weights'][d]*100)}%</td>" for d in DIMENSIONS)
                    + "</tr>" for sk in SECTOR_ORDER)
    method_zh = [
        "所有分数以百分比显示（0–100%）。综合分是<b>相对排序</b>，不是投资成功概率。",
        "<b>新颖性</b> = AI 事实题（创新类型、是否已有同类、跨领域、对比实验）× 60% + TF-IDF 语义距离 × 40%。",
        "<b>可行性</b> = 赛道专属检查清单逐项回答（风险项反向计分）+ 测试/CI 等代码质量信号。",
        "<b>竞争格局</b> = 大公司进度基础分 ± 路线差异 − 近 90 天同赛道拥挤度。",
        "<b>个人/团队</b> = 客观产出 × 50% + AI 锚点评分 × 50%。学校不计分。没有可核实的个人数据时（如论文作者），该维度只按一半权重计。",
        "<b>动量</b> = 同来源增速百分位 + 外部提 issue 人数 + 贡献者数 + 跨平台出现。纯数据，不用 AI。",
        "<b>投资潜力</b>（单独展示，不计入综合分）= 阶段 25% + 市场规模 25% + 商业模式 15% + 能否独立投资 15% + 综合分 20%。",
        "AI 评分必须附依据，没有依据的单项最高 50%；同一项目评估多次取中位数，分差大则标“低置信度”。只有严重风险（major）才扣分。",
        "分档：A = 本期前 20% 且综合分 ≥ 60%；B = 本期前 60% 且 ≥ 50%；观察 = 可核实的人分 ≥ 75% 但项目分一般，或置信度低；C = 其余。",
        "大公司和作者超过 8 人的论文作为竞品参照，不进入榜单；深度分析中论文最多占 25%。",
    ]
    method_en = [
        "All scores are shown as percentages (0–100%). The overall score is a <b>relative ranking</b>, not a probability of investment success.",
        "<b>Novelty</b> = AI fact questions (innovation type, prior art, cross-domain, benchmarks) × 60% + TF-IDF semantic distance × 40%.",
        "<b>Feasibility</b> = sector-specific checklist (risk items scored in reverse) + code-quality signals such as tests/CI.",
        "<b>Competition</b> = big-company progress baseline ± route difference − crowding in the sector over the last 90 days.",
        "<b>Team</b> = objective track record × 50% + anchored AI rating × 50%. School is never scored. Without verifiable individual data (e.g. paper authors) this dimension counts at half weight.",
        "<b>Momentum</b> = growth percentile within source + external issue authors + contributors + cross-platform presence. Data only, no AI.",
        "<b>Investment potential</b> (shown separately, not in the overall score) = stage 25% + market size 25% + business model 15% + independently investable 15% + overall score 20%.",
        "Every AI rating needs evidence; a rating without evidence is capped at 50%. Each project is evaluated several times and the median is used; large disagreement lowers confidence. Only major red flags reduce the score.",
        "Tiers: A = top 20% of this edition and overall ≥ 60%; B = top 60% and ≥ 50%; Watch = verifiable team score ≥ 75% with an average project, or low confidence; C = the rest.",
        "Releases by big companies and papers with more than 8 authors are kept as references, not ranked; papers are capped at 25% of deep-analysed items.",
    ]
    h.append(f"<h2>{num()}{t('方法说明', 'Methodology')}</h2><div class='card'>"
             f"<table><tr><th>{t('赛道', 'Sector')}</th>{''.join(f'<th>{dim_name(d)}</th>' for d in DIMENSIONS)}</tr>{wrows}</table>"
             "<ul>" + "".join(f"<li>{x}</li>" for x in (method_en if lang == "en" else method_zh)) + "</ul>")
    if public:
        h.append(f"<div class='note'>{t('公开版不包含个人信息和对个人的评分。综合分中仍包含团队维度，但不单独披露。所有分析由 AI 根据公开资料生成，可能有误，仅供参考，不构成投资建议。', 'This public edition contains no personal profiles or ratings of individuals. The overall score still includes the team dimension, which is not disclosed separately. All analysis is AI-generated from public sources, may contain errors, and is not investment advice.')}</div>")
    else:
        src_rows = "".join(
            f"<tr><td>{src_name(k)}</td><td>{v.get('fetched', '—')}</td><td>{v.get('new', '—')}</td>"
            f"<td class='flag'>{e(v.get('error', ''))}</td></tr>" for k, v in st.get("sources", {}).items())
        h.append(f"<h4>{t('数据源状态', 'Source status')}</h4><table><tr><th>{t('来源', 'Source')}</th><th>{t('抓取', 'Fetched')}</th>"
                 f"<th>{t('新增', 'New')}</th><th>{t('错误', 'Error')}</th></tr>{src_rows}</table>"
                 f"<div class='muted'>{t('耗时', 'Run time')}: {st.get('elapsed_min', '—')} min · GitHub {st.get('github_calls', 0)} {t('次请求', 'requests')}"
                 + (f" · AI {usage['calls']} {t('次调用', 'calls')}, {usage['input']:,} in / {usage['output']:,} out tokens" if usage else "")
                 + "</div>"
                 + (f"<div class='muted'>{t('模型分工', 'Models')}: {e(st.get('ai_models'))}</div>" if st.get("ai_models") else ""))
    h.append("</div>")
    h.append(f"</main><script>{JS}</script></body></html>")
    return "".join(h)
