# Tech Radar · 技术与人才雷达

**Latest reports / 最新报告:** https://hongweili1117-art.github.io/tech-radar/

[English](#english) | [中文](#中文)

---

## English

**Tech Radar** is a local, on-demand scouting tool for early-stage innovation. It collects new projects from the places where young builders and new ideas concentrate, scores both the **technology** and the **people behind it**, and produces a self-contained HTML briefing.

Version 1 covers four sectors: **AI, Robotics, Hardware, Biotech**.

### What it does

1. **Collects** new projects, papers and hackathon entries from GitHub, Hacker News (Show HN), Hugging Face (models, Spaces, daily papers), arXiv, Devpost, Y Combinator (as a funded-company reference), Product Hunt and Reddit.
2. **Filters** forks, tutorials/curated lists, cracked-software and spam repos, and big-company releases (kept as competitor references).
3. **Measures objectively**: momentum (growth-rate percentile within the same source, external users, cross-platform presence), algorithmic novelty (TF-IDF semantic distance from everything seen before), and star-farming detection.
4. **Triages with AI** (a fast model): sector, genuine innovation or not, innovation type.
5. **Profiles people** using only public professional information: shipping record, contributions to other projects, growth, team composition. **School is displayed but never scored.**
6. **Deep-analyses with AI** (a strong model with web search): the model answers sector-specific fact questions with evidence; scores are computed by fixed formulas. Each project is evaluated 3 times and the median is used; high disagreement lowers confidence.
7. **Reports**: fine-grained technology trends (compared with the previous run), a ranked project list, people and team cards, same-sector YC companies, and a methodology section.

### Scoring model

Five dimensions, each 0–10:

| Dimension | How it is computed |
|---|---|
| Person / team | 50% objective output metrics + 50% AI rating against anchored rubrics. School is not scored. |
| Novelty | 60% AI fact questions (innovation type, prior art, cross-domain combination, benchmarks) + 40% semantic distance |
| Feasibility | Sector-specific checklist (risk items scored in reverse) + code-quality signals |
| Competition | Big-company progress + route-difference verdict − sector crowdedness |
| Momentum | Pure data, no AI |

Sector weights (person is weighted highest everywhere):

| Sector | Person | Novelty | Feasibility | Competition | Momentum |
|---|---|---|---|---|---|
| AI | 35% | 20% | 10% | 15% | 20% |
| Robotics | 35% | 20% | 20% | 10% | 15% |
| Hardware | 35% | 15% | 25% | 10% | 15% |
| Biotech | 35% | 20% | 25% | 10% | 10% |

Scores are shown as percentages (0–100%). Without verifiable individual data (typically paper authors), the person dimension counts at half weight. Only *major* red flags reduce the score.

**Investment potential** is shown separately and is not part of the overall score: stage 25% + market size 25% + business model 15% + independently investable 15% + overall score 20%.

**Tiers** are relative to each edition with absolute floors: A = top 20% and overall ≥ 60%; B = top 60% and ≥ 50%; Watch = verifiable person score ≥ 75% or low confidence; C = the rest.

**Selection**: releases by big companies (matched by account or organization name) and papers with more than 8 authors are kept as references, not ranked. Papers are capped at 25% of deep analyses so that individual builders on GitHub, Devpost and HN get room.

Any AI sub-score without evidence is capped at 5. The final score is a **relative ranking, not a probability of investment success**. After 3–6 months of runs, `python radar.py backtest` checks how well past scores predicted real outcomes and suggests recalibrated weights.

### Quick start

```bash
pip install -r requirements.txt
cp .env.example .env      # then fill in your keys
python radar.py run
```

`.env` keys:
- `ANTHROPIC_API_KEY` and/or `OPENAI_API_KEY`: at least one is required for AI analysis
- `GITHUB_TOKEN`: strongly recommended (free). Without it GitHub allows only 60 requests per hour.
- `PRODUCTHUNT_TOKEN`: optional

### Models: Claude and GPT

Each AI role in `config.toml` takes a list of `provider:model` entries (`claude:` or `openai:`); models without a key are skipped automatically.

| Role | Default | Rule |
|---|---|---|
| `triage` | `claude:claude-haiku-5-5`, `openai:gpt-6-luna` | first available (cheap model, high volume) |
| `deep` | `claude:claude-opus-5-5`, `openai:chat-latest` | **all available, rotating across evaluations** |
| `research` (web search) | `claude:claude-opus-5-5`, `openai:chat-latest` | first available |
| `trends` | `claude:claude-opus-5-5`, `openai:chat-latest` | first available |

`openai:chat-latest` is the model ChatGPT currently uses; OpenAI updates the version behind it from time to time. For a pinned, stronger reasoning model use `openai:gpt-6.3-astra`. Run `python radar.py models` to check which models your account can use.

With both keys set, each project is scored by both Claude and GPT. Disagreement between them lowers the confidence label. Each model's token usage is listed at the bottom of the report.

| Command | Purpose |
|---|---|
| `python radar.py run` | Collect, analyse and generate a report |
| `python radar.py run --no-ai` | Objective metrics only, no AI calls |
| `python radar.py run --sources github,hackernews --top 10` | Selected sources, 10 deep analyses |
| `python radar.py run --days 3` | Look back 3 days |
| `python radar.py report` | Re-analyse existing data without collecting |
| `python radar.py run --lang en` | English report; AI analysis is also written in English (or set `general.language` in `config.toml`) |
| `python radar.py report --public` | Also write a public edition to `reports/public/`: no people cards and no ratings of individuals |
| `python radar.py publish --lang en` | Copy the latest public edition into `docs/` for GitHub Pages, then commit and push |
| `python radar.py models` | Check whether the configured models are available to your account |
| `python radar.py backtest` | Check how projects scored 90+ days ago performed |

Settings: models, number of deep analyses, sample count and web search are in `config.toml`. Rubrics and weights are in `radar/sectors.py`, and formulas in `radar/scoring.py`.

### Privacy

- Only public, self-published professional information is used. No emails, addresses or locations are collected.
- Accounts are linked across platforms only through links the person published themselves. The tool never guesses identities by name.
- All data stays in a local SQLite file (`data/radar.db`). Personal profiles are not sent anywhere else.
- Only publish the `--public` edition. The full report rates named individuals with AI-generated, possibly wrong judgements and is meant for private use.

---

## 中文

**技术与人才雷达**是一个在本机按需运行的早期创新发现工具。它从年轻开发者和新想法集中的平台抓取新项目，同时评估**技术本身**和**背后的人**，最后生成一份单文件 HTML 简报。

第一版覆盖四个赛道：**人工智能、机器人、硬件、生物科技**。

### 功能

1. **采集**：GitHub、Hacker News（Show HN）、Hugging Face（模型、Space、每日论文）、arXiv、Devpost 黑客松、YC（作为已融资公司参照）、Product Hunt、Reddit。
2. **过滤**：去掉 fork、教程和资料列表、破解与引流仓库；大公司发布的项目转为竞品参照。
3. **客观指标**：动量（同来源增速百分位、外部用户数、跨平台出现）、算法新颖性（与历史内容的 TF-IDF 语义距离）、刷星检测。
4. **AI 快速分类**（快速模型）：判断赛道、是否真创新、创新类型。
5. **人物画像**：只使用本人公开的职业信息，包括持续交付记录、给他人项目的贡献、成长速度、团队构成。**学校只展示，不计分。**
6. **AI 深度分析**（强模型 + 联网搜索）：AI 回答各赛道专属的事实题并附证据，分数由固定公式计算。同一项目评估 3 次取中位数，分歧大则降低置信度。
7. **报告**：细分技术方向（与上期对比）、项目榜单、人物与团队、同赛道 YC 公司对照、方法说明。

### 评分模型

五个维度，每项 0–10 分：

| 维度 | 计算方式 |
|---|---|
| 个人/团队 | 客观产出 50% + AI 锚点评分 50%，学校不计分 |
| 新颖性 | AI 事实题 60%（创新类型、是否已有同类、跨领域组合、对比实验）+ 语义距离 40% |
| 可行性 | 赛道专属检查清单（风险项反向计分）+ 代码质量信号 |
| 竞争格局 | 大公司进度 + 路线差异判断 − 赛道拥挤度 |
| 动量 | 纯数据，不用 AI |

各赛道权重（人的权重在所有赛道都最高）：

| 赛道 | 个人/团队 | 新颖性 | 可行性 | 竞争格局 | 动量 |
|---|---|---|---|---|---|
| 人工智能 | 35% | 20% | 10% | 15% | 20% |
| 机器人 | 35% | 20% | 20% | 10% | 15% |
| 硬件 | 35% | 15% | 25% | 10% | 15% |
| 生物科技 | 35% | 20% | 25% | 10% | 10% |

报告中所有分数以百分比显示（0–100%）。没有可核实的个人数据时（常见于论文作者），个人/团队维度只按一半权重计。只有严重（major）风险才扣分。

**投资潜力**单独展示，不计入综合分：阶段 25% + 市场规模 25% + 商业模式 15% + 能否独立投资 15% + 综合分 20%。

**分档**按本期相对排名，并设绝对下限：A = 本期前 20% 且综合分 ≥ 60%；B = 本期前 60% 且 ≥ 50%；观察 = 可核实的人分 ≥ 75% 或置信度低；C = 其余。

**选题**：大公司发布的内容（按账号或机构名称识别）和作者超过 8 人的论文只作竞品参照，不进榜单；深度分析名单里论文最多占 25%，给 GitHub、Devpost、HN 上的个人和小团队留位置。

没有证据的 AI 单项最高 5 分。综合分是**相对排序，不是投资成功概率**。运行 3–6 个月后，`python radar.py backtest` 会检验过去的评分是否预测了实际结果，并给出校准后的建议权重。

### 快速开始

```bash
pip install -r requirements.txt
cp .env.example .env      # 然后填入你的密钥
python radar.py run
```

`.env` 中的密钥：
- `ANTHROPIC_API_KEY` 和/或 `OPENAI_API_KEY`：AI 分析至少需要其中一个
- `GITHUB_TOKEN`：强烈建议填写（免费），不填时 GitHub 每小时只允许 60 次请求
- `PRODUCTHUNT_TOKEN`：可选

### 模型：Claude 和 GPT

`config.toml` 里每个 AI 角色都可以写多个 `提供方:型号`（`claude:` 或 `openai:`），没配 key 的会自动跳过。

| 角色 | 默认 | 规则 |
|---|---|---|
| `triage` 快速分类 | `claude:claude-haiku-5-5`、`openai:gpt-6-luna` | 用第一个可用的（量大，用便宜模型） |
| `deep` 深度评估 | `claude:claude-opus-5-5`、`openai:chat-latest` | **所有可用模型轮流评估** |
| `research` 联网查竞品 | `claude:claude-opus-5-5`、`openai:chat-latest` | 用第一个可用的 |
| `trends` 技术动向 | `claude:claude-opus-5-5`、`openai:chat-latest` | 用第一个可用的 |

`openai:chat-latest` 就是 ChatGPT 当前使用的模型，OpenAI 会不定期更换它背后的版本；想要版本固定、推理更强的，可改成 `openai:gpt-6.3-astra`。运行 `python radar.py models` 可检查你的账号能用哪些模型。

两个 key 都填时，每个项目会同时由 Claude 和 GPT 打分，两者分歧大则置信度降低。报告底部会分别列出每个模型的 token 用量。

| 命令 | 作用 |
|---|---|
| `python radar.py run` | 采集、分析并生成报告 |
| `python radar.py run --no-ai` | 只算客观指标，不调用 AI |
| `python radar.py run --sources github,hackernews --top 10` | 只跑指定来源，深度分析 10 个 |
| `python radar.py run --days 3` | 只看最近 3 天 |
| `python radar.py report` | 不重新采集，用已有数据重新分析 |
| `python radar.py run --lang en` | 英文报告，AI 分析内容也用英文写（也可以在 `config.toml` 设 `general.language`） |
| `python radar.py report --public` | 另外生成公开版到 `reports/public/`：不含人物卡片和对个人的评分 |
| `python radar.py publish --lang en` | 把最新公开版复制到 `docs/`，提交并推送后在 GitHub Pages 上线 |
| `python radar.py models` | 检查配置的模型你的账号能否使用 |
| `python radar.py backtest` | 回测 90 天前评过分的项目 |

配置：模型、深度分析数量、评估次数、联网开关都在 `config.toml`；评分清单和权重在 `radar/sectors.py`；换算公式在 `radar/scoring.py`。

### 隐私

- 只使用本人公开发布的职业信息，不采集邮箱、住址、地理位置。
- 跨平台关联只依据本人主动留下的链接，不根据名字猜测身份。
- 所有数据保存在本机的 SQLite 文件（`data/radar.db`）里，不对外发送个人档案。
- 对外发布只用 `--public` 公开版。完整版包含 AI 对具体个人的评分，可能有误，只供自己使用。
