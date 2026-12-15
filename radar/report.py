"""生成本地 HTML 简报（单文件，双击即可打开）。"""
from html import escape

from .sectors import SECTORS, SECTOR_ORDER, DIMENSIONS, DIM_ZH

SRC_ZH = {"github": "GitHub", "hackernews": "Hacker News", "hf_model": "HF 模型", "hf_space": "HF Space",
          "hf_paper": "HF 论文", "arxiv": "arXiv", "devpost": "Devpost 黑客松", "yc": "YC",
          "producthunt": "Product Hunt", "reddit": "Reddit"}
ANS_ZH = {"yes": "是", "partial": "部分", "no": "否", "unknown": "未知"}
TYPE_ZH = {"wrapper": "套壳/整合", "new_application": "新应用场景", "new_engineering": "新工程方案",
           "new_method": "新方法/算法", "new_principle": "新原理/范式"}
PRIOR_ZH = {"identical_exists": "已有几乎相同的方案", "similar_different_route": "有同类但路线不同", "none_found": "未找到同类"}
BENCH_ZH = {"none": "无", "claimed": "仅声称", "measured": "有实测"}
BIG_ZH = {"none": "大公司未涉足", "research_only": "大公司仅有论文/研究", "product_launched": "大公司已有产品", "unknown": "未知"}
VERDICT_ZH = {"advantage": "路线有优势", "neutral": "路线中性", "disadvantage": "路线处于劣势"}
TEAM_ZH = {"solo": "单人", "partial": "部分互补", "complementary": "互补", "unknown": "未知"}
STATUS_ZH = {"new": "新出现", "rising": "升温", "steady": "持平", "cooling": "降温"}

CSS = """
:root{--bg:#f6f7f9;--card:#fff;--ink:#1d2330;--muted:#6b7280;--line:#e5e7eb;--accent:#2f5bea;
--a:#0f9d58;--b:#2f5bea;--c:#9aa0a6;--w:#e8a317;--bad:#d93025}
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
.tA{background:var(--a)}.tB{background:var(--b)}.tC{background:var(--c)}.t观察{background:var(--w)}
.top{display:flex;justify-content:space-between;gap:12px;align-items:flex-start}
.title{font-size:16px;font-weight:600}.title a{color:var(--ink);text-decoration:none}.title a:hover{color:var(--accent)}
.score{text-align:right;min-width:120px}.score b{font-size:26px}
.bars{display:grid;grid-template-columns:96px 1fr 44px;gap:4px 8px;align-items:center;margin:10px 0;font-size:12.5px}
.bar{height:8px;background:#eef1f6;border-radius:4px;overflow:hidden}.bar i{display:block;height:100%;background:var(--accent)}
.bar.person i{background:#7c3aed}details{margin-top:8px}summary{cursor:pointer;color:var(--accent);font-size:13px}
table{border-collapse:collapse;width:100%;font-size:13px;margin:6px 0}td,th{border-bottom:1px solid var(--line);padding:5px 6px;text-align:left;vertical-align:top}
th{color:var(--muted);font-weight:500}table.chk td:nth-child(2){white-space:nowrap;font-weight:600}table.chk td:first-child{width:45%}.flag{color:var(--bad)}.person{border-left:3px solid #7c3aed}
.ev{color:var(--muted);font-size:12px}.kv span{margin-right:12px;white-space:nowrap}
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
    return f'<span class="tag">{e(SECTORS[sk]["zh"]) if sk in SECTORS else "未分类"}</span>'


def bars(scores):
    rows = []
    for d in DIMENSIONS:
        v = scores["dims"].get(d)
        w = scores["weights"].get(d, 0)
        val = "—" if v is None else f"{v:.1f}"
        pct = 0 if v is None else v * 10
        rows.append(f'<div>{DIM_ZH[d]} <span class="muted">{int(w*100)}%</span></div>'
                    f'<div class="bar {"person" if d=="person" else ""}"><i style="width:{pct:.0f}%"></i></div><div>{val}</div>')
    return '<div class="bars">' + "".join(rows) + "</div>"


def project_card(it, rank):
    s = it["scores"]
    a = (it.get("analysis") or [None])[0]
    t = it.get("triage") or {}
    head_desc = (a or {}).get("one_liner_zh") or t.get("summary_zh") or it.get("description", "")[:200]
    pct = s.get("sector_pct")
    out = [f'<div class="card" data-sector="{e(it["sector"])}">',
           '<div class="top"><div>',
           f'<div class="title">#{rank} {link(it.get("url"), it["title"])}</div>',
           f'<div>{sector_tag(it["sector"])}<span class="tag">{SRC_ZH.get(it["source"], it["source"])}</span>'
           + (f'<span class="tag">{e(a["subfield_zh"])}</span>' if a else "")
           + (f'<span class="tag">GitHub: {link("https://github.com/"+it["github_repo"], it["github_repo"])}</span>'
              if it.get("github_repo") and it["source"] != "github" else "") + "</div>",
           f'<div style="margin-top:6px">{e(head_desc)}</div>',
           '</div><div class="score">',
           f'<span class="tier t{e(it.get("tier","C"))}">{e(it.get("tier","C"))}</span><br><b>{s["final"]:.1f}</b><span class="muted"> / 10</span>',
           f'<div class="muted">赛道内超过 {pct*100:.0f}%</div>' if pct is not None else "",
           f'<div class="muted">置信度：{e(s["confidence"])}</div></div></div>',
           bars(s)]
    if a:
        out.append(f'<div><b>创新点：</b>{e(a["innovation_point_zh"])}</div>')
        out.append(f'<div><b>投资视角：</b>{e(a["investment_view_zh"])}</div>')
    for f in s.get("flags", []):
        out.append(f'<div class="flag">⚠ {e(f)}</div>')

    det = []
    if a:
        n = a["novelty"]
        det.append("<h4>新颖性</h4><div class='kv'>"
                   f"<span>创新类型：{TYPE_ZH[n['innovation_type']]}</span><span>同类方案：{PRIOR_ZH[n['prior_art']]}</span>"
                   f"<span>跨领域组合：{'是' if n['cross_domain'] else '否'}</span><span>对比实验：{BENCH_ZH[n['benchmark']]}</span>"
                   f"<span>语义距离分：{(it.get('novelty') or {}).get('algo_score','—')}</span></div>"
                   f"<div class='ev'>依据：{e(n['evidence_zh'])}</div>")
        rows = "".join(
            f"<tr><td>{e(q)}{'（风险项）' if neg else ''}</td><td>{ANS_ZH.get(a['feasibility'].get(k,{}).get('answer'),'—')}</td>"
            f"<td class='ev'>{e(a['feasibility'].get(k,{}).get('evidence_zh',''))}</td></tr>"
            for k, q, _w, neg in SECTORS[it["sector"]]["checks"])
        det.append(f"<h4>可行性检查</h4><table class='chk'><tr><th>问题</th><th>回答</th><th>依据</th></tr>{rows}</table>"
                   f"<div><b>主要风险：</b>{e(a['feasibility_risk_zh'])}</div>")
        c = a["competition"]
        players = "".join(f"<li>{link(p['url'], p['name'])}：{e(p['what_zh'])}</li>" for p in c["players"])
        det.append(f"<h4>竞争格局</h4><div class='kv'><span>{BIG_ZH[c['big_company_status']]}</span>"
                   f"<span>{VERDICT_ZH[c['route_verdict']]}</span><span>近 90 天同赛道相似项目：{(it.get('novelty') or {}).get('crowd',0)}</span></div>"
                   f"<ul>{players}</ul><div><b>路线差异：</b>{e(c['route_difference_zh'])}</div>")
        if it.get("research"):
            det.append(f"<details><summary>联网调研笔记</summary><pre>{e(it['research'])}</pre></details>")
    nb = (it.get("novelty") or {}).get("neighbors") or []
    if nb:
        det.append("<h4>数据库中最相似的条目</h4><ul>" + "".join(
            f"<li>{link(x['url'], x['title'])} <span class='muted'>{SRC_ZH.get(x['source'], x['source'])} · 相似度 {x['sim']}</span></li>"
            for x in nb) + "</ul>")
    m = it.get("momentum") or {}
    det.append("<h4>评分依据</h4><div class='kv'>" + "".join(
        f"<span>{DIM_ZH[k]}：{e(v)}</span>" for k, v in s["basis"].items()) + "</div>"
        f"<div class='muted'>动量明细：{e({k: v for k, v in m.items() if k != 'score'})} · 深度评估次数：{s['samples']}"
        + (f"（模型：{e(', '.join(x.get('_model', '?') for x in it.get('analysis') or []))}）" if it.get("analysis") else "")
        + (f" · 多次评估最大分差：{s['spread']}" if s.get("spread") is not None else "") + "</div>")
    out.append(f"<details><summary>展开详细分析</summary>{''.join(det)}</details></div>")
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
        for k, label in (("account_years", "账号年限"), ("followers", "关注者"), ("total_stars", "作品总 star"),
                         ("shipped_last_year", "近一年有影响力项目"), ("merged_prs_external", "给他人项目合并 PR"),
                         ("karma", "HN karma")):
            if p.get(k) is not None:
                kv.append(f"<span>{label}：{e(p[k])}</span>")
        if p.get("languages_recent"):
            kv.append(f"<span>近两年语言：{e(', '.join(p['languages_recent']))}</span>")
        student = ""
        if p.get("student_likely") or p.get("school_text"):
            student = (f"<div class='muted'>疑似在校生：{'是' if p.get('student_likely') else '未知'}"
                       f"（依据：{e(p.get('student_evidence') or '—')}）"
                       + (f" · 学校：{e(p['school_text'])}" if p.get("school_text") else "") + " · <i>仅展示，不计分</i></div>")
        tops = "".join(f"<li>{link('https://github.com/'+r['name'], r['name'])} ★{r['stars']} <span class='muted'>{e(r['desc'])}</span></li>"
                       for r in (p.get("top_repos") or [])[:3])
        cards.append(
            f"<div class='card person' data-sector='{e(it['sector'])}'>"
            f"<div class='title'>{link(url, name)} <span class='muted'>· {e(p.get('role'))} · {e(p.get('platform'))}</span></div>"
            f"<div class='muted'>相关项目：{link(it.get('url'), it['title'])}</div>"
            + (f"<div>{e(p.get('bio'))}</div>" if p.get("bio") else "")
            + student
            + f"<div class='kv'>{''.join(kv)}</div>"
            + (f"<div>客观产出分：<b>{obj.get('score')}</b> <span class='muted'>{e(obj.get('parts'))}</span></div>" if obj.get("score") is not None else "")
            + (f"<ul>{tops}</ul>" if tops else "") + "</div>")
    if not cards and not a:
        return ""
    summary = ""
    if a:
        pa = a["person"]
        rows = "".join(f"<tr><td>{lbl}</td><td><b>{pa[k]['score']}</b></td><td class='ev'>{e(pa[k]['evidence_zh'])}</td></tr>"
                       for k, lbl in (("technical_depth", "技术深度"), ("execution", "执行力"), ("learning_velocity", "成长速度")))
        summary = (f"<div class='card' data-sector='{e(it['sector'])}'><div class='title'>{link(it.get('url'), it['title'])} · 团队评估</div>"
                   f"<div>{e(pa['summary_zh'])}</div><table><tr><th>维度</th><th>AI 评分</th><th>依据</th></tr>{rows}</table>"
                   f"<div class='kv'><span>团队互补性：{TEAM_ZH[pa['team_complementarity']]}</span>"
                   f"<span>核心成员数：{e(team.get('size'))}</span>"
                   + ("<span>黑客松获奖</span>" if team.get("winner") else "")
                   + (f"<span>机构：{e(team.get('organization'))}</span>" if team.get("organization") else "")
                   + f"</div><div class='ev'>{e(pa['team_note_zh'])}</div>"
                   f"<div>个人/团队维度分：<b>{it['scores']['dims'].get('person','—')}</b> "
                   f"<span class='muted'>（{e(it['scores']['basis'].get('person'))}）</span></div></div>")
    return summary + "".join(cards)


def render(result):
    st = result["stats"]
    deep = sorted(result["deep"], key=lambda x: -x["scores"]["final"])
    src_rows = "".join(
        f"<tr><td>{SRC_ZH.get(k, k)}</td><td>{v.get('fetched','—')}</td><td>{v.get('new','—')}</td>"
        f"<td class='flag'>{e(v.get('error',''))}</td></tr>" for k, v in st.get("sources", {}).items())
    tiers = {t: sum(1 for d in deep if d.get("tier") == t) for t in ("A", "B", "观察", "C")}
    mode = "AI 深度分析" if st.get("ai") else "仅客观指标（未运行 AI，配置 ANTHROPIC_API_KEY 后可启用）"
    usage = st.get("ai_usage")

    h = [f"<!DOCTYPE html><html lang='zh'><head><meta charset='utf-8'><meta name='viewport' content='width=device-width,initial-scale=1'>"
         f"<title>技术与人才雷达 {e(result['date'])}</title><style>{CSS}</style></head><body>",
         f"<header><h1>技术与人才雷达 · 简报</h1><div class='sub'>{e(result['date'])} · 回看 {result['lookback_days']} 天 · 模式：{mode}</div></header><main>",
         "<nav><button class='on' data-s='all'>全部</button>"
         + "".join(f"<button data-s='{sk}'>{SECTORS[sk]['zh']}</button>" for sk in SECTOR_ORDER) + "</nav>",
         "<div class='stats'>"
         f"<div class='stat'><b>{st.get('window',0)}</b><span class='muted'>本期抓取</span></div>"
         f"<div class='stat'><b>{st.get('filter',{}).get('通过',0)}</b><span class='muted'>规则过滤后</span></div>"
         f"<div class='stat'><b>{len(deep)}</b><span class='muted'>深度分析</span></div>"
         + "".join(f"<div class='stat'><b>{n}</b><span class='muted'>{t} 档</span></div>" for t, n in tiers.items())
         + f"<div class='stat'><b>{st.get('elapsed_min','—')}</b><span class='muted'>耗时（分钟）</span></div></div>"]

    # 技术动向
    h.append("<h2>一、技术动向（细分方向）</h2>")
    if result["trends"]:
        titles = {i["id"]: i for i in deep + result["others"]}
        for sk in SECTOR_ORDER:
            t = result["trends"].get(sk)
            if not t:
                continue
            h.append(f"<div class='card' data-sector='{sk}'><div class='title'>{SECTORS[sk]['zh']}</div><div>{e(t['overview_zh'])}</div><div class='grid'>")
            for th in t["themes"]:
                items = "".join(f"<li>{link(titles[i]['url'], titles[i]['title'])}</li>" for i in th["item_ids"] if i in titles)
                h.append(f"<div class='card'><b>{e(th['name_zh'])}</b> <span class='tag'>{STATUS_ZH.get(th['status'], th['status'])}</span>"
                         f"<div>{e(th['description_zh'])}</div><div class='ev'>为什么是现在：{e(th['why_now_zh'])}</div><ul>{items}</ul></div>")
            h.append("</div></div>")
    else:
        h.append("<div class='card muted'>技术动向需要 AI 归纳，本次未运行 AI。</div>")

    # 项目榜单
    h.append("<h2>二、项目榜单（按综合分排序）</h2>")
    h += [project_card(it, i) for i, it in enumerate(deep, 1)]

    # 人物
    h.append("<h2>三、人物与团队</h2><div class='muted'>只使用本人公开填写的职业信息。学校背景仅展示，不参与任何评分。</div>")
    h += [person_cards(it) for it in deep]

    # 其他
    if result["others"]:
        rows = "".join(
            f"<tr data-sector='{e(o.get('sector'))}'><td>{link(o.get('url'), o['title'])}</td><td>{SRC_ZH.get(o['source'], o['source'])}</td>"
            f"<td>{sector_tag(o.get('sector'))}</td><td>{e((o.get('triage') or {}).get('summary_zh') or (o.get('description') or '')[:120])}</td>"
            f"<td>{e((o.get('triage') or {}).get('score','—'))}</td></tr>" for o in result["others"])
        h.append(f"<h2>四、其他值得关注（未进入深度分析）</h2><div class='card'><table><tr><th>项目</th><th>来源</th><th>赛道</th><th>概述</th><th>初筛分</th></tr>{rows}</table></div>")

    refs = [r for r in result["references"] if r["source"] == "yc" and r.get("sector")]
    if refs:
        rows = "".join(f"<tr data-sector='{e(r['sector'])}'><td>{link(r['url'], r['title'])}</td><td>{sector_tag(r['sector'])}</td>"
                       f"<td>{e((r.get('extra') or {}).get('batch'))}</td><td>{e((r.get('description') or '')[:160])}</td></tr>" for r in refs[:60])
        h.append(f"<h2>五、最新 YC 同赛道公司（已融资对照）</h2><div class='card'><table><tr><th>公司</th><th>赛道</th><th>批次</th><th>简介</th></tr>{rows}</table></div>")

    # 方法
    wrows = "".join(f"<tr><td>{SECTORS[sk]['zh']}</td>" + "".join(f"<td>{int(SECTORS[sk]['weights'][d]*100)}%</td>" for d in DIMENSIONS)
                    + f"<td class='ev'>{e(SECTORS[sk]['success'])}</td></tr>" for sk in SECTOR_ORDER)
    h.append(
        "<h2>六、方法说明</h2><div class='card'>"
        f"<table><tr><th>赛道</th>{''.join(f'<th>{DIM_ZH[d]}</th>' for d in DIMENSIONS)}<th>回测“成功”定义</th></tr>{wrows}</table>"
        "<ul><li><b>新颖性</b> = AI 事实题（创新类型、是否已有同类、跨领域、对比实验）× 60% + TF-IDF 语义距离 × 40%。</li>"
        "<li><b>可行性</b> = 赛道专属检查清单逐项回答（风险项反向计分）+ 测试/CI 等代码质量信号。</li>"
        "<li><b>竞争格局</b> = 大公司进度基础分 ± 路线差异 − 近 90 天同赛道拥挤度。</li>"
        "<li><b>个人/团队</b> = 客观产出（持续交付、给他人项目贡献、外部认可、成长广度、年轻高产加分）× 50% + AI 锚点评分 × 50%。学校不计分。</li>"
        "<li><b>动量</b> = 同来源增速百分位 + 外部提 issue 人数 + 贡献者数 + 跨平台出现。纯数据，不用 AI。</li>"
        "<li>AI 评分必须附依据，没有依据的单项最高 5 分；同一项目评估多次取中位数，分差大则标“低置信度”。</li>"
        "<li>分档：A = 综合分 ≥ 7 且赛道内前 20%；B = ≥ 5.5；观察 = 人分 ≥ 7.5 但项目分一般，或置信度低；C = 其余。</li>"
        "<li>综合分是<b>相对排序</b>，不是投资成功概率。运行 3–6 个月后用 <code>python radar.py backtest</code> 检验并校准权重。</li></ul>"
        f"<h4>数据源状态</h4><table><tr><th>来源</th><th>抓取</th><th>新增</th><th>错误</th></tr>{src_rows}</table>"
        f"<div class='muted'>GitHub 认证：{'是' if st.get('github_authed') else '否（建议配置 GITHUB_TOKEN）'} · GitHub 请求 {st.get('github_calls',0)} 次"
        + (f" · AI 调用 {usage['calls']} 次，输入 {usage['input']:,} tokens，输出 {usage['output']:,} tokens" if usage else "")
        + "</div>"
        + (f"<div class='muted'>模型分工：{e(st.get('ai_models'))}</div>" if st.get("ai_models") else "")
        + ("<table><tr><th>模型</th><th>调用</th><th>输入 tokens</th><th>输出 tokens</th></tr>" + "".join(
            f"<tr><td>{e(k)}</td><td>{v['calls']}</td><td>{v['input']:,}</td><td>{v['output']:,}</td></tr>"
            for k, v in usage.get("by_model", {}).items()) + "</table>" if usage and usage.get("by_model") else "")
        + "</div>")
    h.append(f"</main><script>{JS}</script></body></html>")
    return "".join(h)
