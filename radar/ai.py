"""第二、三层：AI 快速分类、联网竞品调研、按评分标准深度分析、技术动向聚类。

设计原则：AI 只回答“事实题”（枚举选项 + 证据），分数由 scoring.py 的固定公式计算。
"""
import json
import os

from .sectors import SECTORS

FALLBACK_BETA = "server-side-fallback-2026-07-01"


class AIUnavailable(Exception):
    pass


def has_credentials():
    if os.getenv("ANTHROPIC_API_KEY") or os.getenv("ANTHROPIC_AUTH_TOKEN"):
        return True
    return os.path.isdir(os.path.expanduser("~/.config/anthropic"))  # `ant auth login` 的登录信息


class AI:
    def __init__(self, cfg):
        try:
            import anthropic
        except ImportError as e:
            raise AIUnavailable("未安装 anthropic：pip install anthropic") from e
        if not has_credentials():
            raise AIUnavailable("未找到 Claude API 凭据（.env 中的 ANTHROPIC_API_KEY）")
        self.anthropic = anthropic
        self.client = anthropic.Anthropic()
        m = cfg["models"]
        self.triage_model, self.deep_model = m["triage"], m["deep"]
        self.effort = m.get("deep_effort", "high")
        self.usage = {"input": 0, "output": 0, "calls": 0}

    # ------------------------------------------------------------ 底层调用
    def _call(self, model, deep, **kw):
        try:
            if deep:
                resp = self.client.beta.messages.create(model=model, betas=[FALLBACK_BETA], fallbacks="default", **kw)
            else:
                resp = self.client.messages.create(model=model, **kw)
        except self.anthropic.AuthenticationError as e:
            raise AIUnavailable("Claude API 凭据无效") from e
        except self.anthropic.PermissionDeniedError as e:
            raise AIUnavailable(f"Claude API 权限不足：{e.message}") from e
        self.usage["calls"] += 1
        self.usage["input"] += getattr(resp.usage, "input_tokens", 0) or 0
        self.usage["output"] += getattr(resp.usage, "output_tokens", 0) or 0
        return resp

    def _json(self, model, deep, system, prompt, schema, effort, max_tokens=16000):
        resp = self._call(model, deep, max_tokens=max_tokens, system=system,
                          messages=[{"role": "user", "content": prompt}],
                          output_config={"effort": effort, "format": {"type": "json_schema", "schema": schema}})
        if resp.stop_reason == "refusal":
            return None
        text = next((b.text for b in resp.content if b.type == "text"), None)
        if not text:
            return None
        try:
            return json.loads(text)
        except json.JSONDecodeError:
            return None

    # ------------------------------------------------------------ 第二层：快速分类
    TRIAGE_SYSTEM = (
        "你是科技投资机构的早期项目筛选员，负责从开源项目、论文、黑客松作品中找出真正的技术创新。"
        "赛道只有四个：ai（人工智能）、robotics（机器人）、hardware（硬件/芯片/嵌入式）、biotech（生物科技/医疗）。"
        "不属于这四个赛道的标 none。\n"
        "innovation_type 判断标准：wrapper=只是调用现成 API/模型的套壳或简单整合；new_application=已有技术用于新场景；"
        "new_engineering=有实质性的新工程方案/系统设计；new_method=提出新算法或新方法；new_principle=新原理或新范式。\n"
        "score 为 0-10 的整数，表示值得进一步深度分析的程度，重点看技术含量和创新性，而不是名气。"
        "summary_zh 用一句中文说清楚它做了什么、创新点在哪里。信息不足时如实说明，不要编造。\n"
        "疑似破解软件、盗版或恶意软件诱饵的仓库（例如仓库名就是某个商业软件名，描述只是在介绍该商业软件本身）、"
        "刷流量引流仓库、纯营销页面，一律 sector 标 none、genuine_innovation 为 false，并在 reason_zh 说明。"
    )

    TRIAGE_SCHEMA = {
        "type": "object", "additionalProperties": False, "required": ["items"],
        "properties": {"items": {"type": "array", "items": {
            "type": "object", "additionalProperties": False,
            "required": ["id", "sector", "genuine_innovation", "innovation_type", "summary_zh", "score", "reason_zh"],
            "properties": {
                "id": {"type": "string"},
                "sector": {"type": "string", "enum": ["ai", "robotics", "hardware", "biotech", "none"]},
                "genuine_innovation": {"type": "boolean"},
                "innovation_type": {"type": "string", "enum": ["wrapper", "new_application", "new_engineering",
                                                              "new_method", "new_principle"]},
                "summary_zh": {"type": "string"},
                "score": {"type": "integer"},
                "reason_zh": {"type": "string"},
            }}}},
    }

    def triage(self, items, batch=20):
        results = {}
        for i in range(0, len(items), batch):
            chunk = items[i:i + batch]
            lines = []
            for it in chunk:
                lines.append(json.dumps({
                    "id": it["id"], "source": it["source"], "title": it["title"],
                    "description": (it.get("description") or "")[:700], "tags": (it.get("tags") or [])[:10],
                }, ensure_ascii=False))
            prompt = "请逐条评估以下条目（每行一个 JSON），每条都必须返回：\n" + "\n".join(lines)
            data = self._json(self.triage_model, False, self.TRIAGE_SYSTEM, prompt, self.TRIAGE_SCHEMA, "low", 8000)
            for r in (data or {}).get("items", []):
                r["score"] = max(0, min(10, int(r.get("score", 0))))
                results[r["id"]] = r
        return results

    # ------------------------------------------------------------ 联网竞品调研
    def research(self, it, max_uses=4):
        prompt = (
            f"项目：{it['title']}\n链接：{it.get('url')}\n描述：{(it.get('description') or '')[:1500]}\n\n"
            "请联网搜索并用中文简要回答（总共不超过 400 字，附上来源链接）：\n"
            "1. 有没有功能相同或相近的开源项目或商业产品？列出最接近的 2-4 个。\n"
            "2. 大公司（如 Google、OpenAI、NVIDIA、Meta、Tesla、各大药企/芯片厂等）是否在做同类方向？"
            "进度是：没有 / 只发了论文 / 已发布产品？\n"
            "3. 这个项目和它们的技术路线有什么不同？\n只陈述查到的事实，查不到就说查不到。"
        )
        messages = [{"role": "user", "content": prompt}]
        tools = [{"type": "web_search_20260318", "name": "web_search", "max_uses": max_uses}]
        text_parts = []
        for _ in range(3):
            resp = self._call(self.deep_model, True, max_tokens=6000, tools=tools, messages=messages,
                              output_config={"effort": "medium"})
            text_parts += [b.text for b in resp.content if b.type == "text"]
            if resp.stop_reason != "pause_turn":
                break
            messages = messages + [{"role": "assistant", "content": resp.content}]
        return "".join(text_parts).strip()

    # ------------------------------------------------------------ 第三层：深度评分
    DEEP_SYSTEM = (
        "你是一家早期科技投资机构的分析师，按照固定的评分标准评估年轻创新者的项目。规则：\n"
        "1. 只依据提供的材料和调研笔记作答；每个判断都要在 evidence 字段写出具体依据（引用材料里的事实），"
        "没有依据就选 unknown 或给低分，并在 evidence 写“无证据”。\n"
        "2. 人的评价看实际产出：做过什么、做成了什么、成长有多快、团队是否互补。"
        "学校、学历、名气不得作为加分或扣分依据。\n"
        "3. 所有文字字段用简洁的中文。\n"
        "人物打分锚点（1-10 整数）：\n"
        "technical_depth：1-3 只有胶水代码/教程级；4-6 在成熟领域有扎实工程能力；7-8 能做非平凡的系统或算法，"
        "明显超出一般学生；9-10 有研究级或稀缺的专业能力且有作品证明。\n"
        "execution：1-3 项目多半没做完；4-6 能做出可运行的项目；7-8 持续交付完成度高、有真实用户的项目；"
        "9-10 多个项目获得大量采用。\n"
        "learning_velocity：1-3 看不出成长；4-6 稳步成长；7-8 短时间进入新领域并做出高质量成果；9-10 极快的成长轨迹。"
    )

    def deep_schema(self, sector):
        checks = SECTORS[sector]["checks"]
        ans = {"type": "object", "additionalProperties": False, "required": ["answer", "evidence_zh"],
               "properties": {"answer": {"type": "string", "enum": ["yes", "partial", "no", "unknown"]},
                              "evidence_zh": {"type": "string"}}}
        rating = {"type": "object", "additionalProperties": False, "required": ["score", "evidence_zh"],
                  "properties": {"score": {"type": "integer"}, "evidence_zh": {"type": "string"}}}
        s = lambda: {"type": "string"}  # noqa: E731
        return {
            "type": "object", "additionalProperties": False,
            "required": ["one_liner_zh", "subfield_zh", "innovation_point_zh", "novelty", "feasibility",
                         "feasibility_risk_zh", "competition", "person", "red_flags_zh", "investment_view_zh"],
            "properties": {
                "one_liner_zh": s(), "subfield_zh": s(), "innovation_point_zh": s(),
                "novelty": {"type": "object", "additionalProperties": False,
                            "required": ["innovation_type", "prior_art", "cross_domain", "benchmark", "evidence_zh"],
                            "properties": {
                                "innovation_type": {"type": "string", "enum": ["wrapper", "new_application",
                                                    "new_engineering", "new_method", "new_principle"]},
                                "prior_art": {"type": "string", "enum": ["identical_exists", "similar_different_route", "none_found"]},
                                "cross_domain": {"type": "boolean"},
                                "benchmark": {"type": "string", "enum": ["none", "claimed", "measured"]},
                                "evidence_zh": s()}},
                "feasibility": {"type": "object", "additionalProperties": False,
                                "required": [c[0] for c in checks], "properties": {c[0]: ans for c in checks}},
                "feasibility_risk_zh": s(),
                "competition": {"type": "object", "additionalProperties": False,
                                "required": ["big_company_status", "players", "route_difference_zh", "route_verdict"],
                                "properties": {
                                    "big_company_status": {"type": "string", "enum": ["none", "research_only", "product_launched", "unknown"]},
                                    "players": {"type": "array", "items": {
                                        "type": "object", "additionalProperties": False, "required": ["name", "what_zh", "url"],
                                        "properties": {"name": s(), "what_zh": s(), "url": s()}}},
                                    "route_difference_zh": s(),
                                    "route_verdict": {"type": "string", "enum": ["advantage", "neutral", "disadvantage"]}}},
                "person": {"type": "object", "additionalProperties": False,
                           "required": ["technical_depth", "execution", "learning_velocity", "team_complementarity",
                                        "team_note_zh", "summary_zh"],
                           "properties": {"technical_depth": rating, "execution": rating, "learning_velocity": rating,
                                          "team_complementarity": {"type": "string", "enum": ["solo", "partial", "complementary", "unknown"]},
                                          "team_note_zh": s(), "summary_zh": s()}},
                "red_flags_zh": {"type": "array", "items": s()},
                "investment_view_zh": s(),
            },
        }

    def deep_prompt(self, it, research_notes):
        sector = it["sector"]
        sec = SECTORS[sector]
        repo = dict(it.get("repo") or {})
        readme = repo.pop("readme", "")
        repo.pop("files_top", None)
        people = []
        for p in (it.get("people") or {}).get("members", []):
            q = {k: p.get(k) for k in ("role", "platform", "login", "name", "bio", "company", "account_years",
                                        "followers", "own_repos", "repos_last_year", "shipped_last_year",
                                        "total_stars", "merged_prs_external", "languages_recent", "top_repos",
                                        "karma", "orgs") if p.get(k) not in (None, [], "")}
            people.append(q)
        checks = "\n".join(f"- {k}：{q}" + ("（答 yes 代表有风险）" if neg else "") for k, q, _, neg in sec["checks"])
        neighbors = (it.get("novelty") or {}).get("neighbors", [])
        parts = [
            f"# 赛道：{sec['zh']}（{sector}）",
            f"# 项目\n标题：{it['title']}\n来源：{it['source']}\n链接：{it.get('url')}\n"
            f"描述：{(it.get('description') or '')[:2500]}\n标签：{', '.join((it.get('tags') or [])[:15])}",
            f"# 仓库数据\n{json.dumps(repo, ensure_ascii=False)[:3000]}" if repo else "",
            f"# README 节选\n{readme[:6000]}" if readme else "",
            f"# 其他信息\n{json.dumps(it.get('extra') or {}, ensure_ascii=False)[:800]}",
            f"# 动量数据\n{json.dumps(it.get('momentum') or {}, ensure_ascii=False)}",
            f"# 人物与团队（公开职业信息）\n{json.dumps(people, ensure_ascii=False)[:5000]}\n"
            f"团队：{json.dumps((it.get('people') or {}).get('team', {}), ensure_ascii=False)[:1500]}",
            f"# 数据库中最相似的条目\n{json.dumps(neighbors, ensure_ascii=False)}\n"
            f"近 90 天同赛道相似条目数：{(it.get('novelty') or {}).get('crowd', 0)}",
            f"# 联网调研笔记\n{research_notes or '（未进行联网调研）'}",
            f"# 本赛道可行性检查清单（feasibility 中逐项回答）\n{checks}",
            "请按评分标准完成评估。",
        ]
        return "\n\n".join(p for p in parts if p)

    def deep(self, it, research_notes, samples=1):
        schema = self.deep_schema(it["sector"])
        prompt = self.deep_prompt(it, research_notes)
        outs = []
        for _ in range(max(1, samples)):
            r = self._json(self.deep_model, True, self.DEEP_SYSTEM, prompt, schema, self.effort)
            if r:
                outs.append(r)
        return outs

    # ------------------------------------------------------------ 技术动向
    TREND_SCHEMA = {
        "type": "object", "additionalProperties": False, "required": ["overview_zh", "themes"],
        "properties": {
            "overview_zh": {"type": "string"},
            "themes": {"type": "array", "items": {
                "type": "object", "additionalProperties": False,
                "required": ["name_zh", "description_zh", "status", "item_ids", "why_now_zh"],
                "properties": {
                    "name_zh": {"type": "string"}, "description_zh": {"type": "string"},
                    "status": {"type": "string", "enum": ["new", "rising", "steady", "cooling"]},
                    "item_ids": {"type": "array", "items": {"type": "string"}},
                    "why_now_zh": {"type": "string"}}}},
        },
    }

    def trends(self, sector, items, previous):
        lines = [json.dumps({"id": it["id"], "title": it["title"],
                             "summary": (it.get("triage") or {}).get("summary_zh") or (it.get("description") or "")[:200]},
                            ensure_ascii=False) for it in items[:80]]
        prev = json.dumps([t["name_zh"] for t in (previous or {}).get("themes", [])], ensure_ascii=False)
        prompt = (
            f"以下是本期在「{SECTORS[sector]['zh']}」赛道抓到的新项目/论文（每行一个 JSON）。\n"
            "请归纳出 3-7 个具体的细分技术方向（要细，例如“端侧语音大模型”“灵巧手触觉仿真”，不要“AI 应用”这种大类），"
            "每个方向列出属于它的条目 id，说明为什么现在出现。overview_zh 用 3-5 句话概括本期动向。\n"
            f"上一期识别出的方向：{prev}。status：上期没有的标 new，条目明显增多的标 rising，持平标 steady，减少标 cooling。\n\n"
            + "\n".join(lines)
        )
        return self._json(self.deep_model, True, "你是科技趋势分析师，用中文回答，只依据给定条目归纳。",
                          prompt, self.TREND_SCHEMA, "medium")
