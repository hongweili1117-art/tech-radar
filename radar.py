"""技术与人才雷达 · 命令行入口

  python radar.py run                 完整流程：采集 → 分析 → 生成报告（并自动打开）
  python radar.py run --no-ai         只算客观指标，不调用 Claude（不花钱，适合试跑）
  python radar.py run --sources github,hackernews --top 10
  python radar.py report              用数据库里最近一次的结果重新生成报告（不重新采集）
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
    b = sub.add_parser("backtest", help="回测评分的预测力")
    b.add_argument("--min-age", type=int, default=90, help="只回测多少天以前分析的项目")
    b.add_argument("--growth", type=float, default=5.0, help="star 增长多少倍算成功")
    args = ap.parse_args()

    from radar.pipeline import run, dump_json
    from radar.report import render
    from radar.backtest import run_backtest

    if args.cmd == "backtest":
        run_backtest(cfg, args.min_age, args.growth)
        return

    if getattr(args, "days", None):
        cfg["general"]["lookback_days"] = args.days
    sources = set(args.sources.split(",")) if getattr(args, "sources", None) else None
    result = run(cfg, use_ai=not args.no_ai, sources=sources, deep_top_n=args.top,
                 skip_collect=(args.cmd == "report"))
    os.makedirs(cfg["general"]["report_dir"], exist_ok=True)
    stamp = datetime.now().strftime("%Y-%m-%d_%H%M")
    html_path = os.path.join(cfg["general"]["report_dir"], f"radar_{stamp}.html")
    with open(html_path, "w", encoding="utf-8") as f:
        f.write(render(result))
    dump_json(result, html_path.replace(".html", ".json"))
    print(f"\n报告已生成：{html_path}")
    if not args.no_open:
        webbrowser.open("file:///" + html_path.replace("\\", "/"))


if __name__ == "__main__":
    main()
