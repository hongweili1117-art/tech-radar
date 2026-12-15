"""把公开版报告发布到 docs/（GitHub Pages 从这个文件夹提供网页）。

只复制 reports/public/ 里的公开版（不含人物卡片和个人评分），完整版永远不会进入 docs/。
"""
import glob
import os
import re
import shutil
from html import escape

INDEX_CSS = """
body{margin:0;font:15px/1.6 -apple-system,"Segoe UI","Microsoft YaHei",sans-serif;background:#f6f7f9;color:#1d2330}
header{background:#111827;color:#fff;padding:32px}header h1{margin:0 0 6px;font-size:24px}header p{margin:0;color:#cbd5e1}
main{max-width:860px;margin:0 auto;padding:24px}.card{background:#fff;border:1px solid #e5e7eb;border-radius:10px;padding:18px 20px;margin:14px 0}
a{color:#2f5bea}table{border-collapse:collapse;width:100%}td,th{border-bottom:1px solid #e5e7eb;padding:8px 6px;text-align:left}
th{color:#6b7280;font-weight:500}.muted{color:#6b7280;font-size:13px}.btn{display:inline-block;background:#2f5bea;color:#fff;
padding:8px 16px;border-radius:8px;text-decoration:none;margin-top:6px}
"""

_NAME = re.compile(r"radar_(\d{4}-\d{2}-\d{2})_(\d{4})(?:_(\w+))?\.html$")


def publish(report_dir, docs_dir, which="latest", lang=None):
    """which = "latest"：只发布每种语言最新的一份；"all"：发布全部公开版。lang：只发布某种语言。"""
    pub = sorted(glob.glob(os.path.join(report_dir, "public", "radar_*.html")))
    if lang:
        pub = [p for p in pub if ((_NAME.search(os.path.basename(p)) or [None] * 4)[3] or "zh") == lang]
    if not pub:
        raise SystemExit("reports/public/ 里没有公开版报告。先运行：python radar.py run --public（或 report --public）")
    if which == "latest":
        latest = {}
        for p in pub:
            m = _NAME.search(os.path.basename(p))
            if m:
                latest[m.group(3) or "zh"] = p
        pub = list(latest.values())
    ed_dir = os.path.join(docs_dir, "editions")
    os.makedirs(ed_dir, exist_ok=True)
    copied = []
    for p in pub:
        dst = os.path.join(ed_dir, os.path.basename(p))
        shutil.copyfile(p, dst)
        copied.append(dst)
    open(os.path.join(docs_dir, ".nojekyll"), "w").close()
    build_index(docs_dir)
    return copied


def build_index(docs_dir):
    eds = []
    for p in glob.glob(os.path.join(docs_dir, "editions", "radar_*.html")):
        m = _NAME.search(os.path.basename(p))
        if m:
            eds.append((m.group(1), m.group(2), m.group(3) or "zh", os.path.basename(p)))
    eds.sort(reverse=True)
    latest_en = next((e for e in eds if e[2] == "en"), None)
    latest_zh = next((e for e in eds if e[2] == "zh"), None)
    rows = "".join(
        f"<tr><td>{d} {t[:2]}:{t[2:]}</td><td>{'English' if lang == 'en' else '中文'}</td>"
        f"<td><a href='editions/{escape(f)}'>Open / 打开</a></td></tr>" for d, t, lang, f in eds)
    btns = ""
    if latest_en:
        btns += f"<a class='btn' href='editions/{escape(latest_en[3])}'>Latest edition (English)</a> "
    if latest_zh:
        btns += f"<a class='btn' href='editions/{escape(latest_zh[3])}'>最新一期（中文）</a>"
    html = f"""<!DOCTYPE html><html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><title>Tech &amp; Talent Radar</title>
<style>{INDEX_CSS}</style></head><body>
<header><h1>Tech &amp; Talent Radar</h1><p>Early technical innovation in AI, robotics, hardware and biotech, collected from GitHub, Hacker News, Hugging Face, arXiv and Devpost.</p></header>
<main>
<div class="card">{btns or "<span class='muted'>No editions yet.</span>"}
<p class="muted">Each edition ranks new projects by novelty, feasibility, competition, momentum and team, and summarises fine-grained technology trends in plain language. Scores are relative rankings, not investment advice. The analysis is AI-generated from public sources and may contain errors.</p>
<p class="muted">每期报告按新颖性、可行性、竞争格局、动量和团队为新项目排序，并用通俗语言总结细分技术动向。分数是相对排序，不构成投资建议；分析由 AI 根据公开资料生成，可能有误。</p></div>
<div class="card"><h3 style="margin-top:0">All editions / 往期</h3><table><tr><th>Date</th><th>Language</th><th></th></tr>{rows}</table></div>
<p class="muted">Public edition: no personal profiles and no ratings of individuals. Source code and methodology: <a href="https://github.com/hongweili1117-art/tech-radar">GitHub</a>.</p>
</main></body></html>"""
    with open(os.path.join(docs_dir, "index.html"), "w", encoding="utf-8") as f:
        f.write(html)
