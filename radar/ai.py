"""第二、三层：AI 快速分类、联网竞品调研、按评分标准深度分析、技术动向聚类。

设计原则：AI 只回答“事实题”（枚举选项 + 证据），分数由 scoring.py 的固定公式计算。
"""
import json
from concurrent.futures import ThreadPoolExecutor

from .backends import AIUnavailable, make_backend  # noqa: F401  (AIUnavailable 供其他模块导入)
from .sectors import SECTORS


SCHEMA_VERSION = 3  # 深度分析结构的版本；旧版本或语言不同的缓存结果会重新分析
LANG_NAME = {"zh": "简体中文", "en": "English"}

# 通俗写作要求：读者是聪明但不懂这个领域的人（例如投资人、其他专业的学生）
PLAIN_RULES = (
    "通俗写作要求：plain 部分的读者是聪明但不懂这个领域的人。不用缩写和行话；必须用到的术语，"
    "第一次出现时用括号加一句白话解释；优先用生活中的类比；句子短，一句只说一件事；"
    "不要堆砌形容词，不要夸大。"
)


def _as_list(v):
    return [x for x in (v if isinstance(v, list) else [v]) if x]


class AI:
    """按角色选择模型。每个角色可以写一个或多个 "provider:model"：
    - triage / research / trends：用列表里第一个可用的
    - deep：列表里所有可用的轮流使用（多次评估分给不同模型 = 跨模型交叉验证）
    没配 key 的模型会被自动跳过。"""

    def __init__(self, cfg):
        m = cfg["models"]
        self.lang = cfg["general"].get("language", "zh")
        self.lang_name = LANG_NAME.get(self.lang, "简体中文")
        self.effort = m.get("deep_effort", "high")
        self.warnings = []
        self._cache = {}
        deep_specs = _as_list(m["deep"])
        self.deep_bs = [b for b in (self._get(s) for s in deep_specs) if b]
        if not self.deep_bs:
            raise AIUnavailable("没有可用的深度分析模型：" + "；".join(self.warnings))
        self.triage_b = self._first(_as_list(m.get("triage")), self.deep_bs[0])
        self.research_b = self._first(_as_list(m.get("research") or deep_specs), self.deep_bs[0])
        self.trends_b = self._first(_as_list(m.get("trends") or deep_specs), self.deep_bs[0])

    def _get(self, spec):
        if spec not in self._cache:
            try:
                self._cache[spec] = make_backend(spec)
            except AIUnavailable as e:
                self.warnings.append(f"{spec} 已跳过（{e}）")
                self._cache[spec] = None
        return self._cache[spec]

    def _first(self, specs, default):
        for s in specs:
            b = self._get(s)
            if b:
                return b
        return default

    @property
    def usage(self):
        bs = [b for b in self._cache.values() if b]
        return {"calls": sum(b.usage["calls"] for b in bs), "input": sum(b.usage["input"] for b in bs),
                "output": sum(b.usage["output"] for b in bs),
                "by_model": {b.spec: dict(b.usage) for b in bs if b.usage["calls"]}}

    def describe(self):
        return (f"快速分类：{self.triage_b.spec}；深度评估：{', '.join(b.spec for b in self.deep_bs)}；"
                f"联网调研：{self.research_b.spec}；技术动向：{self.trends_b.spec}")

    # ------------------------------------------------------------ 第二层：快速分类
    TRIAGE_SYSTEM = (
        "你是科技投资机构的早期项目筛选员，负责从开源项目、论文、黑客松作品中找出真正的技术创新。"
        "赛道只有四个：ai（人工智能）、robotics（机器人）、hardware（硬件/芯片/嵌入式）、biotech（生物科技/医疗）。"
        "不属于这四个赛道的标 none。\n"
        "innovation_type 判断标准：wrapper=只是调用现成 API/模型的套壳或简单整合；new_application=已有技术用于新场景；"
        "new_engineering=有实质性的新工程方案/系统设计；new_method=提出新算法或新方法；new_principle=新原理或新范式。\n"
        "score 为 0-10 的整数，表示值得进一步深度分析的程度，重点看技术含量和创新性，而不是名气。"
        "summary_zh 用一句外行也能看懂的话说清楚它做了什么、新在哪里（少用行话，必要的术语加括号解释）。信息不足时如实说明，不要编造。\n"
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
            system = self.TRIAGE_SYSTEM + f"\n所有文字字段（summary_zh、reason_zh）用{self.lang_name}书写。"
            data = self.triage_b.json(system, prompt, self.TRIAGE_SCHEMA, "low", 8000)
            for r in (data or {}).get("items", []):
                r["score"] = max(0, min(10, int(r.get("score", 0))))
                results[r["id"]] = r
        return results

    # ------------------------------------------------------------ 联网竞品调研
    def research(self, it, max_uses=4):
        prompt = (
            f"项目：{it['title']}\n链接：{it.get('url')}\n描述：{(it.get('description') or '')[:1500]}\n\n"
            f"请联网搜索并用{self.lang_name}简要回答（总共不超过 400 字/300 words，附上来源链接）：\n"
            "1. 有没有功能相同或相近的开源项目或商业产品？列出最接近的 2-4 个。\n"
            "2. 大公司（如 Google、OpenAI、NVIDIA、Meta、Tesla、各大药企/芯片厂等）是否在做同类方向？"
            "进度是：没有 / 只发了论文 / 已发布产品？\n"
            "3. 这个项目和它们的技术路线有什么不同？\n只陈述查到的事实，查不到就说查不到。"
        )
        return self.research_b.research(prompt, max_uses)

    # ------------------------------------------------------------ 第三层：深度评分
    DEEP_SYSTEM = (
        "你是一家早期科技投资机构的分析师，按照固定的评分标准评估年轻创新者的项目。规则：\n"
        "1. 只依据提供的材料和调研笔记作答；每个判断都要在 evidence 字段写出具体依据（引用材料里的事实），"
        "没有依据就选 unknown 或给低分，并在 evidence 写“无证据”。\n"
        "2. 人的评价看实际产出：做过什么、做成了什么、成长有多快、团队是否互补。"
        "学校、学历、名气不得作为加分或扣分依据。\n"
        "3. 所有文字字段用简洁的{lang}书写（字段名里的 _zh 只是历史命名，不代表语言）。\n"
        "4. red_flags 只列这个项目特有的风险，最多 4 条，每条一句话（不超过 40 个汉字或 25 个英文单词），按严重程度排序；severity=major 仅限会让项目不成立、"
        "不可信或无法投资的问题（例如疑似造假、核心结果无法复现、侵权、团队实际隶属大公司）。"
        "不要列“尚无独立创业主体”“缺少第三方复现”“未披露融资”这类几乎所有早期项目都有的通用情况。\n"
        "5. " + PLAIN_RULES + "plain.what_zh：2-3 句话说清它解决什么问题、怎么做到的（用类比）；"
        "plain.why_matters_zh：1-2 句话说清对谁有用、为什么现在值得关注；plain.jargon：列出报告里出现的 2-4 个关键术语，"
        "每个用一句白话解释。one_liner_zh 也要让外行能看懂。innovation_point_zh 可以写给专业读者。\n"
        "6. plain、investment、investment_view、red_flags 可能出现在公开版报告里：这些字段不要写个人姓名或账号名，用“团队”“作者”“开发者”代替。\n"
        "7. investment 部分：stage=idea 仅想法/prototype 有原型/product 有可用产品/traction 有真实用户或收入；"
        "market_size 指若做成产品可触达的市场规模；business_model=clear/plausible/unclear；"
        "independent_team=该团队能否作为独立主体接受投资（yes/partial/no/unknown，隶属大公司或大型实验室为 no 或 partial）。\n"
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
            "required": ["one_liner_zh", "plain", "subfield_zh", "innovation_point_zh", "novelty", "feasibility",
                         "feasibility_risk_zh", "competition", "person", "red_flags", "investment", "investment_view_zh"],
            "properties": {
                "one_liner_zh": s(), "subfield_zh": s(), "innovation_point_zh": s(),
                "plain": {"type": "object", "additionalProperties": False,
                          "required": ["what_zh", "why_matters_zh", "jargon"],
                          "properties": {"what_zh": s(), "why_matters_zh": s(),
                                         "jargon": {"type": "array", "items": {
                                             "type": "object", "additionalProperties": False,
                                             "required": ["term", "meaning_zh"],
                                             "properties": {"term": s(), "meaning_zh": s()}}}}},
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
                "red_flags": {"type": "array", "items": {
                    "type": "object", "additionalProperties": False, "required": ["text_zh", "severity"],
                    "properties": {"text_zh": s(), "severity": {"type": "string", "enum": ["major", "minor"]}}}},
                "investment": {"type": "object", "additionalProperties": False,
                               "required": ["stage", "market_size", "business_model", "independent_team", "evidence_zh"],
                               "properties": {
                                   "stage": {"type": "string", "enum": ["idea", "prototype", "product", "traction", "unknown"]},
                                   "market_size": {"type": "string", "enum": ["niche", "medium", "large", "unknown"]},
                                   "business_model": {"type": "string", "enum": ["clear", "plausible", "unclear"]},
                                   "independent_team": {"type": "string", "enum": ["yes", "partial", "no", "unknown"]},
                                   "evidence_zh": s()}},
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
        """同一项目评估多次（并行），多个模型轮流分配。"""
        schema = self.deep_schema(it["sector"])
        prompt = self.deep_prompt(it, research_notes)
        system = self.DEEP_SYSTEM.replace("{lang}", self.lang_name)
        bs = list(self.deep_bs)
        jobs = [bs[i % len(bs)] for i in range(max(1, samples, len(bs)))]

        def one(b):
            try:
                return b, b.json(system, prompt, schema, self.effort), None
            except AIUnavailable as e:
                return b, None, e

        with ThreadPoolExecutor(max_workers=len(jobs)) as ex:
            results = list(ex.map(one, jobs))
        outs, last_err = [], None
        for b, r, err in results:
            if err:  # 某个模型不可用时，剩下的模型继续
                last_err = err
                if b in self.deep_bs:
                    self.warnings.append(f"{b.spec} 停用（{err}）")
                    self.deep_bs.remove(b)
                continue
            if r:
                r["_model"], r["_lang"], r["_v"] = b.label(), self.lang, SCHEMA_VERSION
                outs.append(r)
        if not outs and not self.deep_bs and last_err:
            raise last_err
        return outs

    def cached_ok(self, analysis):
        """缓存的分析能否复用：版本一致、语言一致。"""
        return bool(analysis) and analysis[0].get("_v") == SCHEMA_VERSION and analysis[0].get("_lang", "zh") == self.lang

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
            "读者不是这个领域的专家：方向名称可以专业，但 description_zh、why_now_zh、overview_zh 要用白话写，"
            "术语第一次出现时用括号解释，多用类比，句子要短。\n"
            f"上一期识别出的方向：{prev}。status：上期没有的标 new，条目明显增多的标 rising，持平标 steady，减少标 cooling。\n\n"
            + "\n".join(lines)
        )
        return self.trends_b.json(f"你是科技趋势分析师，所有文字字段用{self.lang_name}书写，只依据给定条目归纳。",
                                  prompt, self.TREND_SCHEMA, "medium")
