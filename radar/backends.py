"""大模型后端：Claude（Anthropic）和 GPT（OpenAI）。

两个后端提供同样的两个方法：
  json(system, prompt, schema, effort, max_tokens)  按 JSON Schema 返回结构化结果
  research(prompt, max_uses)                         联网搜索后返回文字笔记

config.toml 里用 "provider:model" 指定，例如 "claude:claude-opus-5-5"、"openai:gpt-6.3-astra"。
"""
import json
import os


class AIUnavailable(Exception):
    pass


def parse_spec(spec):
    spec = spec.strip()
    if ":" in spec:
        provider, model = spec.split(":", 1)
        return provider.strip().lower(), model.strip()
    if spec.lower().startswith(("gpt", "o1", "o3", "o4", "chatgpt")):
        return "openai", spec
    return "claude", spec


def make_backend(spec):
    provider, model = parse_spec(spec)
    if provider in ("claude", "anthropic"):
        return ClaudeBackend(model)
    if provider in ("openai", "gpt", "chatgpt"):
        return OpenAIBackend(model)
    raise AIUnavailable(f"不认识的模型提供方：{provider}")


class _Base:
    provider = ""

    def __init__(self, model):
        self.model = model
        self.spec = f"{self.provider}:{model}"
        self.usage = {"calls": 0, "input": 0, "output": 0}
        self.resolved = None  # 实际响应的模型版本（chat-latest 这类别名会指向具体版本）

    def label(self):
        return self.spec if not self.resolved or self.resolved == self.model else f"{self.spec}（实际：{self.resolved}）"

    def _count(self, inp, out):
        self.usage["calls"] += 1
        self.usage["input"] += inp or 0
        self.usage["output"] += out or 0

    @staticmethod
    def _loads(text):
        if not text:
            return None
        try:
            return json.loads(text)
        except json.JSONDecodeError:
            return None


# ---------------------------------------------------------------- Claude
class ClaudeBackend(_Base):
    provider = "claude"
    FALLBACK_BETA = "server-side-fallback-2026-07-01"
    # 这些型号支持服务端拒答兜底（被安全分类器拒绝时自动换模型重试）
    FALLBACK_PREFIXES = ("claude-opus-5", "claude-sonnet-5-5", "claude-fable", "claude-mythos")

    def __init__(self, model):
        super().__init__(model)
        try:
            import anthropic
        except ImportError as e:
            raise AIUnavailable("未安装 anthropic：pip install anthropic") from e
        if not (os.getenv("ANTHROPIC_API_KEY") or os.getenv("ANTHROPIC_AUTH_TOKEN")
                or os.path.isdir(os.path.expanduser("~/.config/anthropic"))):
            raise AIUnavailable("未配置 ANTHROPIC_API_KEY")
        self.sdk = anthropic
        self.client = anthropic.Anthropic()
        self.fallback = model.startswith(self.FALLBACK_PREFIXES)

    def _create(self, **kw):
        try:
            if self.fallback:
                resp = self.client.beta.messages.create(model=self.model, betas=[self.FALLBACK_BETA],
                                                        fallbacks="default", **kw)
            else:
                resp = self.client.messages.create(model=self.model, **kw)
        except self.sdk.AuthenticationError as e:
            raise AIUnavailable("Claude API 凭据无效") from e
        except self.sdk.PermissionDeniedError as e:
            raise AIUnavailable(f"Claude API 权限不足：{e.message}") from e
        except self.sdk.NotFoundError as e:
            raise AIUnavailable(f"Claude 找不到模型 {self.model}，请检查 config.toml") from e
        self._count(getattr(resp.usage, "input_tokens", 0), getattr(resp.usage, "output_tokens", 0))
        self.resolved = getattr(resp, "model", None) or self.resolved
        return resp

    def check(self):
        """确认账号能调用这个模型。返回 (是否可用, 说明)。"""
        try:
            m = self.client.models.retrieve(self.model)
            return True, getattr(m, "display_name", None) or self.model
        except self.sdk.NotFoundError:
            return False, "账号无法使用或型号不存在"
        except self.sdk.AuthenticationError:
            return False, "API key 无效"
        except self.sdk.APIError as e:
            return False, f"查询失败：{str(e)[:120]}"

    def list_models(self):
        return sorted(m.id for m in self.client.models.list())

    def json(self, system, prompt, schema, effort, max_tokens=16000):
        resp = self._create(max_tokens=max_tokens, system=system,
                            messages=[{"role": "user", "content": prompt}],
                            output_config={"effort": effort, "format": {"type": "json_schema", "schema": schema}})
        if resp.stop_reason == "refusal":
            return None
        return self._loads(next((b.text for b in resp.content if b.type == "text"), None))

    def research(self, prompt, max_uses=4):
        messages = [{"role": "user", "content": prompt}]
        tools = [{"type": "web_search_20260318", "name": "web_search", "max_uses": max_uses}]
        parts = []
        for _ in range(3):
            resp = self._create(max_tokens=6000, tools=tools, messages=messages, output_config={"effort": "medium"})
            parts += [b.text for b in resp.content if b.type == "text"]
            if resp.stop_reason != "pause_turn":
                break
            messages = messages + [{"role": "assistant", "content": resp.content}]
        return "".join(parts).strip()


# ---------------------------------------------------------------- OpenAI
class OpenAIBackend(_Base):
    provider = "openai"
    EFFORT = {"minimal": "low", "low": "low", "medium": "medium", "high": "high", "xhigh": "high", "max": "high"}

    def __init__(self, model):
        super().__init__(model)
        try:
            import openai
        except ImportError as e:
            raise AIUnavailable("未安装 openai：pip install openai") from e
        if not os.getenv("OPENAI_API_KEY"):
            raise AIUnavailable("未配置 OPENAI_API_KEY")
        self.sdk = openai
        self.client = openai.OpenAI()
        # 有的模型不支持某些推理强度（例如 chat-latest 不支持 high），也有的完全不接受 reasoning 参数。
        # 报错后逐级降低并记住，之后的请求（包括并行的请求）直接用能用的那一档。
        self.effort_cap = None   # None = 未知；"" = 不发送 reasoning
        self._ladder = ["high", "medium", "low", ""]

    def _effort_for(self, effort):
        if not effort:
            return ""
        want = self.EFFORT.get(effort, "medium")
        if self.effort_cap is None:
            return want
        lad = self._ladder
        return lad[max(lad.index(want), lad.index(self.effort_cap))]

    def _create(self, effort=None, **kw):
        for _ in range(5):
            args = dict(kw)
            eff = self._effort_for(effort)
            if eff:
                args["reasoning"] = {"effort": eff}
            try:
                resp = self.client.responses.create(model=self.model, **args)
                break
            except self.sdk.BadRequestError as e:
                msg = str(e).lower()
                if eff and ("reasoning" in msg or "effort" in msg or f"'{eff}'" in msg):
                    nxt = self._ladder[self._ladder.index(eff) + 1]
                    if self.effort_cap is None or self._ladder.index(nxt) > self._ladder.index(self.effort_cap):
                        self.effort_cap = nxt
                    continue
                if "model" in msg and ("not exist" in msg or "not found" in msg):
                    raise AIUnavailable(f"OpenAI 找不到模型 {self.model}，请在 config.toml 里改成你账号可用的型号") from e
                raise
            except self.sdk.NotFoundError as e:
                raise AIUnavailable(f"OpenAI 找不到模型 {self.model}，请在 config.toml 里改成你账号可用的型号") from e
            except self.sdk.AuthenticationError as e:
                raise AIUnavailable("OpenAI API 凭据无效") from e
            except self.sdk.PermissionDeniedError as e:
                raise AIUnavailable(f"OpenAI API 权限不足：{e}") from e
        u = getattr(resp, "usage", None)
        self._count(getattr(u, "input_tokens", 0), getattr(u, "output_tokens", 0))
        self.resolved = getattr(resp, "model", None) or self.resolved
        return resp

    def check(self):
        try:
            m = self.client.models.retrieve(self.model)
            return True, m.id
        except self.sdk.NotFoundError:
            return False, "账号无法使用或型号不存在（新模型可能需要组织验证或达到用量等级）"
        except self.sdk.AuthenticationError:
            return False, "API key 无效"
        except self.sdk.APIError as e:
            return False, f"查询失败：{str(e)[:120]}"

    def list_models(self):
        ids = [m.id for m in self.client.models.list()]
        return sorted(i for i in ids if i.startswith(("gpt", "chat", "o")) and "audio" not in i
                      and "realtime" not in i and "tts" not in i and "transcribe" not in i and "image" not in i)

    def json(self, system, prompt, schema, effort, max_tokens=16000):
        resp = self._create(effort=effort, instructions=system, input=prompt, max_output_tokens=max_tokens,
                            text={"format": {"type": "json_schema", "name": "result", "schema": schema, "strict": True}})
        return self._loads(getattr(resp, "output_text", None))

    def research(self, prompt, max_uses=4):
        resp = self._create(effort="medium", input=prompt, max_output_tokens=6000, tools=[{"type": "web_search"}])
        return (getattr(resp, "output_text", None) or "").strip()
