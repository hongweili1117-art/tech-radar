"""四个赛道的定义：关键词、数据源参数、评分权重和可行性检查清单。

评分维度（每项 0-10 分）：
  person       个人与团队潜力（权重最高；学校背景只展示、不计分）
  novelty      新颖性（AI 回答事实题 + 算法语义距离）
  feasibility  可行性（赛道专属检查清单）
  competition  竞争格局（大公司进度、路线差异、赛道拥挤度）
  momentum     动量（纯数据：增速百分位、外部用户、跨平台）
"""

DIMENSIONS = ["person", "novelty", "feasibility", "competition", "momentum"]
DIM_ZH = {
    "person": "个人/团队",
    "novelty": "新颖性",
    "feasibility": "可行性",
    "competition": "竞争格局",
    "momentum": "动量",
}
DIM_EN = {
    "person": "Team",
    "novelty": "Novelty",
    "feasibility": "Feasibility",
    "competition": "Competition",
    "momentum": "Momentum",
}
SECTOR_EN = {"ai": "AI", "robotics": "Robotics", "hardware": "Hardware", "biotech": "Biotech"}

# 检查清单问题的英文版（英文报告用）
CHECK_EN = {
    "working_demo": "Is there a runnable demo, code or prototype?",
    "experiments": "Are experiments, benchmarks or measured results reported?",
    "unsolved_science": "Does it depend on unsolved scientific/engineering problems?",
    "small_team_resources": "Are the required resources (compute, money, equipment, approvals) within a small team's reach?",
    "compute_heavy": "Does training or inference need large-scale compute?",
    "data_moat": "Does it have unique data, a data flywheel or hard-to-copy data sources?",
    "api_wrapper_only": "Is the core capability just a call to a third-party model API (a wrapper)?",
    "real_robot": "Validated on a real robot/hardware (not only in simulation)?",
    "low_cost_hardware": "Uses low-cost or easily available hardware?",
    "safety_certification": "Does deployment need heavy safety certification or regulatory approval?",
    "physical_prototype": "Is there a physical prototype, tape-out result or production-ready design files?",
    "supply_chain_risk": "Depends on hard-to-source parts, costly processes or a single supplier?",
    "manufacturability": "Does the design consider mass production (cost, yield, manufacturability)?",
    "wet_lab_validation": "Validated by wet-lab experiments or real biological data?",
    "regulatory_burden": "Does deployment need long clinical/regulatory approval?",
    "data_access": "Can the required biological/medical data be obtained legally and reliably?",
}

# 每条检查：key, 中文问题, 权重, 是否为“负向”（答 yes 表示风险）
_COMMON_CHECKS = [
    ("working_demo", "是否有可运行的 demo、代码或原型？", 2.0, False),
    ("experiments", "是否给出实验数据、benchmark 或实测结果？", 1.5, False),
    ("unsolved_science", "是否依赖尚未解决的科学/工程难题才能成立？", 2.0, True),
    ("small_team_resources", "所需资源（算力、资金、设备、审批）是否在小团队能力范围内？", 1.5, False),
]

SECTORS = {
    "ai": {
        "zh": "人工智能",
        "weights": {"person": 0.35, "novelty": 0.20, "feasibility": 0.10, "competition": 0.15, "momentum": 0.20},
        "keywords": [
            "llm", "large language model", "agent", "agents", "agentic", "transformer", "diffusion",
            "neural network", "machine learning", "deep learning", "inference", "rag", "embedding",
            "multimodal", "fine-tune", "fine-tuning", "finetuning", "vision-language", "vlm",
            "reinforcement learning", "rlhf", "language model", "gpt", "lora", "quantization",
            "mcp", "speech recognition", "text-to-speech", "tts", "computer vision", "reasoning model",
        ],
        "gh_topics": ["llm", "ai-agents", "machine-learning", "deep-learning", "generative-ai", "llm-inference"],
        "arxiv_cats": [],  # AI 论文量太大，改用 Hugging Face 每日论文
        "devpost_queries": ["ai agent", "llm"],
        "reddit_subs": ["LocalLLaMA", "MachineLearning"],
        "checks": _COMMON_CHECKS + [
            ("compute_heavy", "训练或推理是否需要大规模算力（小团队难以负担）？", 1.0, True),
            ("data_moat", "是否拥有独特数据、数据飞轮或难复制的数据来源？", 1.0, False),
            ("api_wrapper_only", "核心能力是否只是调用第三方大模型 API（套壳）？", 1.5, True),
        ],
        "success": "6 个月内 star/下载量增长 5 倍以上，或获得融资/进入加速器，或论文被顶会接收",
    },
    "robotics": {
        "zh": "机器人",
        "weights": {"person": 0.35, "novelty": 0.20, "feasibility": 0.20, "competition": 0.10, "momentum": 0.15},
        "keywords": [
            "robot", "robotics", "robotic", "ros", "ros2", "humanoid", "manipulator", "manipulation",
            "drone", "uav", "quadruped", "slam", "embodied", "gripper", "actuator", "teleoperation",
            "legged", "locomotion", "exoskeleton", "autonomous vehicle", "motion planning", "dexterous",
            "sim2real", "sim-to-real", "imitation learning", "isaac", "mujoco", "lerobot",
        ],
        "gh_topics": ["robotics", "ros2", "humanoid-robot", "embodied-ai", "drone", "robot-learning"],
        "arxiv_cats": ["cs.RO"],
        "devpost_queries": ["robot", "drone"],
        "reddit_subs": ["robotics", "ROS"],
        "checks": _COMMON_CHECKS + [
            ("real_robot", "是否在真实机器人/硬件上验证过（而不只是仿真）？", 2.0, False),
            ("low_cost_hardware", "是否使用低成本或易获得的硬件（便于复现和量产）？", 1.0, False),
            ("safety_certification", "落地是否需要较重的安全认证或法规审批？", 0.8, True),
        ],
        "success": "6 个月内出现真实部署/合作方，或 star 增长 5 倍，或获得融资",
    },
    "hardware": {
        "zh": "硬件",
        "weights": {"person": 0.35, "novelty": 0.15, "feasibility": 0.25, "competition": 0.10, "momentum": 0.15},
        "keywords": [
            "fpga", "risc-v", "riscv", "asic", "chip", "pcb", "embedded", "microcontroller", "esp32",
            "arduino", "firmware", "verilog", "vhdl", "systemverilog", "kicad", "semiconductor",
            "sensor", "battery", "hardware", "soc", "rtl", "open hardware", "open-source hardware",
            "iot", "stm32", "raspberry pi", "photonic", "wearable", "3d printer", "lidar",
        ],
        "gh_topics": ["fpga", "risc-v", "embedded", "pcb", "open-hardware", "verilog"],
        "arxiv_cats": ["cs.AR", "cs.ET"],
        "devpost_queries": ["hardware", "embedded"],
        "reddit_subs": ["FPGA", "embedded", "hardware"],
        "checks": _COMMON_CHECKS + [
            ("physical_prototype", "是否已有实物原型、流片结果或可生产的设计文件（原理图/PCB/RTL）？", 2.0, False),
            ("supply_chain_risk", "是否依赖难采购的元器件、昂贵制造工艺或单一供应商？", 1.0, True),
            ("manufacturability", "设计是否考虑了量产（成本、良率、可制造性）？", 1.0, False),
        ],
        "success": "6 个月内出现众筹/预售/量产，或获得融资，或开源硬件被广泛复刻",
    },
    "biotech": {
        "zh": "生物科技",
        "weights": {"person": 0.35, "novelty": 0.20, "feasibility": 0.25, "competition": 0.10, "momentum": 0.10},
        "keywords": [
            "protein", "genomic", "genomics", "gene", "crispr", "drug discovery", "molecule", "molecular",
            "single-cell", "scrna", "dna", "rna", "antibody", "enzyme", "microbiome", "bioinformatics",
            "biology", "biological", "biomedical", "biotech", "cell", "peptide", "sequencing", "pathology",
            "medical imaging", "clinical", "alphafold", "docking", "omics", "synthetic biology",
        ],
        "gh_topics": ["bioinformatics", "computational-biology", "protein-design", "genomics", "drug-discovery", "single-cell"],
        "arxiv_cats": ["q-bio.BM", "q-bio.GN", "q-bio.QM"],
        "devpost_queries": ["biotech", "healthcare ai"],
        "reddit_subs": ["bioinformatics", "biotech"],
        "checks": _COMMON_CHECKS + [
            ("wet_lab_validation", "是否有湿实验或真实生物数据验证（不只是计算预测）？", 2.0, False),
            ("regulatory_burden", "落地是否需要漫长的临床/监管审批？", 1.0, True),
            ("data_access", "所需生物/医疗数据是否可以合法、稳定地获取？", 1.0, False),
        ],
        "success": "6 个月内出现湿实验验证、合作实验室/药企，或获得融资，或论文被顶刊/顶会接收",
    },
}

SECTOR_ORDER = ["ai", "robotics", "hardware", "biotech"]

# 机构名称里出现这些词，就视为大公司（论文的 organization 字段是自由文本，例如 “KlingAI Research”）
BIG_ORG_KEYWORDS = [
    "google", "deepmind", "meta ai", "facebook", "microsoft", "openai", "nvidia", "apple", "amazon",
    "anthropic", "alibaba", "qwen", "tongyi", "deepseek", "mistral", "ibm", "intel", "baidu", "tencent",
    "hunyuan", "bytedance", "doubao", "moonshot", "kimi", "zhipu", "minimax", "xai", "salesforce",
    "samsung", "sony", "huawei", "xiaomi", "kuaishou", "kling", "klingai", "meituan", "ant group", "antgroup",
    "jd.com", "netease", "shanghai ai lab", "shanghai ai laboratory", "stepfun", "sensetime", "megvii",
    "iflytek", "oppo", "vivo", "honor", "lenovo", "qualcomm", "amd", "arm ltd", "tesla", "uber", "adobe",
    "snap inc", "linkedin", "oracle", "cisco", "siemens", "bosch", "toyota", "hyundai",
]

# 大机构账号：它们发布的模型/项目不进入人才榜，只作为竞品参照
BIG_ORGS = {
    "google", "google-deepmind", "deepmind", "meta-llama", "facebook", "facebookresearch", "microsoft",
    "openai", "nvidia", "apple", "amazon", "aws", "anthropic", "qwen", "alibaba", "deepseek-ai",
    "mistralai", "huggingface", "stabilityai", "ibm", "ibm-granite", "intel", "baidu", "tencent",
    "bytedance", "bytedance-seed", "moonshotai", "zai-org", "thudm", "minimaxai", "xai-org", "salesforce",
    "allenai", "black-forest-labs", "lmsys", "unsloth", "bartowski", "mlx-community", "lmstudio-community",
    "tencent-hunyuan", "baai", "internlm", "opengvlab", "nousresearch", "cohere", "cohereforai",
    "meta", "adobe", "samsung", "sony", "huawei", "xiaomi", "kuaishou", "meituan", "ant-group", "antgroup",
    "bytedance-seed", "google-research", "microsoft-research", "nvidia-research", "apple-research",
}

TUTORIAL_PATTERN = (
    r"\bawesome\b|tutorial|\bcourse\b|homework|assignment|lecture|cheat ?sheet|interview|leetcode|"
    r"learning notes|roadmap|curated list|list of|study notes|课程|作业|笔记|面试|教程|学习路线|资料合集"
)

# 破解软件、越狱提示词、引流仓库等垃圾内容
SPAM_PATTERN = (
    r"\bcrack(ed)?\b|keygen|license key|activation key|serial key|free download|full version|\bmod apk\b|"
    r"uncensored|jailbreak|\bcheat\b|\bhack tool\b|\bpatched\b|\bportable\b.*\bfree\b|unlocked|"
    r"\bpremium\b.*\bfree\b|\bfree\b.*\bpremium\b|torrent|激活码|破解|免费下载"
)

STUDENT_PATTERN = (
    r"student|undergrad|freshman|sophomore|\bjunior\b|class of 20\d\d|\b'2[5-9]\b|phd candidate|"
    r"ph\.?d\.? student|master'?s student|m\.?s\.? student|b\.?s\.? student|\bcs @|\bcs at\b|"
    r"大学|学院|本科|研究生|硕士|博士生|在读"
)
SCHOOL_PATTERN = r"([A-Z][\w&.\- ]{1,60}(University|College|Institute of Technology|Institute|School)[\w ]{0,30})|([一-龥]{2,15}(大学|学院))"
