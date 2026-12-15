"""技术与人才雷达 · 命令行入口

  python radar.py run                 完整流程：采集 → 分析 → 生成报告（并自动打开）
  python radar.py run --no-ai         只算客观指标，不调用 Claude（不花钱，适合试跑）
  python radar.py run --sources github,hackernews --top 10
  python radar.py report              用数据库里最近一次的结果重新生成报告（不重新采集）
  python radar.py run --lang en       英文报告（AI 分析内容也用英文写；之前的中文分析会重新生成）
  python radar.py report --public     另外生成一份公开版（不含人物和个人评分），放在 reports/public/
  python radar.py publish --lang en   把最新的公开版复制到 docs/（GitHub Pages 网站），然后 git push 即可上线
  python radar.py backtest            回测：检查 90 天前评过分的项目现在的表现
"""
import argparse
import os
import sys
import tomllib
import webbrowser
from datetime import datetime

ROOT = os.path.dirname(os.path.abspath(__file__))


def load_env():
    path = os.path.join(ROOT, ".env")
    if not os.path.exists(path):
        return
    with open(path, encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if line and not line.startswith("#") and "=" in line:
                k, v = line.split("=", 1)
                v = v.strip().strip('"').strip("'")
                if v and not os.getenv(k.strip()):
                    os.environ[k.strip()] = v


def load_config():
    with open(os.path.join(ROOT, "config.toml"), "rb") as f:
        cfg = tomllib.load(f)
    for k in ("db_path", "report_dir"):
        if not os.path.isabs(cfg["general"][k]):
            cfg["general"][k] = os.path.join(ROOT, cfg["general"][k])
    return cfg


ROLE_ZH = {"triage": "快速分类", "deep": "深度评估", "research": "联网调研", "trends": "技术动向"}


def check_models(cfg, show_all=False):
    from radar.backends import make_backend, AIUnavailable
    roles = {}
    for role in ROLE_ZH:
        v = cfg["models"].get(role) or []
        for spec in (v if isinstance(v, list) else [v]):
            roles.setdefault(spec, []).append(ROLE_ZH[role])
    print("检查 config.toml 中配置的模型：\n")
    clients = {}
    for spec, rs in roles.items():
        try:
            b = make_backend(spec)
            ok, msg = b.check()
            clients.setdefault(b.provider, b)
        except AIUnavailable as e:
            ok, msg = False, str(e)
        print(f"  {'✔' if ok else '✘'} {spec:<32} {'/'.join(rs):<24} {msg}")
    for provider, b in clients.items():
        try:
            ids = b.list_models()
        except Exception as e:
            print(f"\n{provider} 模型列表获取失败：{str(e)[:120]}")
            continue
        shown = ids if show_all else ids[:40]
        print(f"\n你的 {provider} 账号可用的文本模型（{len(ids)} 个{'' if show_all or len(ids) <= 40 else '，只显示前 40 个，加 --all 看全部'}）：")
        for i in shown:
            print("   ", i)
    if not clients:
        print("\n没有可用的 API key：请在 .env 中填写 ANTHROPIC_API_KEY 和/或 OPENAI_API_KEY。")


def main():
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    load_env()
    cfg = load_config()
    ap = argparse.ArgumentParser(description="技术与人才雷达")
    sub = ap.add_subparsers(dest="cmd", required=True)
    r = sub.add_parser("run", help="采集 + 分析 + 报告")
    r.add_argument("--no-ai", action="store_true", help="不调用 Claude，只计算客观指标")
    r.add_argument("--sources", help="只跑指定来源，逗号分隔：" + ",".join(
        ["github", "hackernews", "huggingface", "arxiv", "devpost", "yc", "producthunt", "reddit"]))
    r.add_argument("--top", type=int, help="深度分析的项目数（默认读 config.toml）")
    r.add_argument("--days", type=int, help="回看天数（默认读 config.toml）")
    r.add_argument("--no-open", action="store_true", help="生成后不自动打开报告")
    rp = sub.add_parser("report", help="不重新采集，用已有数据重新分析并出报告")
    rp.add_argument("--no-ai", action="store_true")
    rp.add_argument("--top", type=int)
    rp.add_argument("--no-open", action="store_true")
    for p_ in (r, rp):
        p_.add_argument("--lang", choices=["zh", "en"], help="报告语言（默认读 config.toml 的 general.language）")
        p_.add_argument("--public", action="store_true", help="另外生成公开版：不含人物卡片和个人/团队评分")
    m = sub.add_parser("models", help="检查 config.toml 里的模型你的账号能不能用，并列出可用模型")
    m.add_argument("--all", action="store_true", help="列出账号可用的全部模型")
    pb = sub.add_parser("publish", help="把公开版报告复制到 docs/，供 GitHub Pages 发布")
    pb.add_argument("--lang", choices=["zh", "en"], help="只发布某种语言")
    pb.add_argument("--all", action="store_true", help="发布全部公开版，而不只是最新一份")
    b = sub.add_parser("backtest", help="回测评分的预测力")
    b.add_argument("--min-age", type=int, default=90, help="只回测多少天以前分析的项目")
    b.add_argument("--growth", type=float, default=5.0, help="star 增长多少倍算成功")
    args = ap.parse_args()

    from radar.pipeline import run, dump_json
    from radar.report import render
    from radar.backtest import run_backtest

    if args.cmd == "publish":
        from radar.publish import publish
        files = publish(cfg["general"]["report_dir"], os.path.join(ROOT, "docs"), "all" if args.all else "latest", args.lang)
        print("已发布到 docs/：\n  " + "\n  ".join(files))
        print("提交并推送后，网址为 https://<你的 GitHub 用户名>.github.io/tech-radar/（需在仓库 Settings → Pages 选 main 分支 /docs）")
        return
    if args.cmd == "backtest":
        run_backtest(cfg, args.min_age, args.growth)
        return
    if args.cmd == "models":
        check_models(cfg, args.all)
        return

    if getattr(args, "lang", None):
        cfg["general"]["language"] = args.lang
    lang = cfg["general"].get("language", "zh")
    if getattr(args, "days", None):
        cfg["general"]["lookback_days"] = args.days
    sources = set(args.sources.split(",")) if getattr(args, "sources", None) else None
    result = run(cfg, use_ai=not args.no_ai, sources=sources, deep_top_n=args.top,
                 skip_collect=(args.cmd == "report"))
    os.makedirs(cfg["general"]["report_dir"], exist_ok=True)
    stamp = datetime.now().strftime("%Y-%m-%d_%H%M")
    suffix = "" if lang == "zh" else f"_{lang}"
    html_path = os.path.join(cfg["general"]["report_dir"], f"radar_{stamp}{suffix}.html")
    with open(html_path, "w", encoding="utf-8") as f:
        f.write(render(result, lang))
    dump_json(result, html_path.replace(".html", ".json"))
    print(f"\n报告已生成：{html_path}")
    open_path = html_path
    if args.public:
        pub_dir = os.path.join(cfg["general"]["report_dir"], "public")
        os.makedirs(pub_dir, exist_ok=True)
        pub_path = os.path.join(pub_dir, f"radar_{stamp}{suffix}.html")
        with open(pub_path, "w", encoding="utf-8") as f:
            f.write(render(result, lang, public=True))
        dump_json(result, pub_path.replace(".html", ".json"), public=True)
        print(f"公开版已生成：{pub_path}")
        open_path = pub_path
    if not args.no_open:
        webbrowser.open("file:///" + os.path.abspath(open_path).replace("\\", "/"))


if __name__ == "__main__":
    main()
