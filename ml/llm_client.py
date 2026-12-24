"""国内开源大模型统一调用层(OpenAI 兼容协议, 仅用标准库)。

支持后端:
  mock       离线规则实现, 无网络也能跑通全流程(默认)
  dashscope  通义千问 Qwen 系列(阿里云百炼, OpenAI 兼容模式)
  deepseek   DeepSeek 系列(深度求索, 开源权重 + 官方 API)
  zhipu      智谱 GLM 系列(GLM-4 / GLM-4-9B 开源权重)
  local      本地 vLLM / Ollama 部署的开源模型(Qwen2.5-7B-Instruct 等)

环境变量:
  LLM_BACKEND=local LLM_BASE_URL=http://127.0.0.1:8000/v1 LLM_MODEL=Qwen2.5-7B-Instruct
  LLM_API_KEY=sk-xxx
"""
import json
import os
import re
import urllib.error
import urllib.request

PROFILES = {
    "dashscope": ("https://dashscope.aliyuncs.com/compatible-mode/v1", "qwen2.5-7b-instruct"),
    "deepseek": ("https://api.deepseek.com/v1", "deepseek-chat"),
    "zhipu": ("https://open.bigmodel.cn/api/paas/v4", "glm-4-9b-chat"),
    "local": ("http://127.0.0.1:8000/v1", "Qwen2.5-7B-Instruct"),
    "ollama": ("http://127.0.0.1:11434/v1", "qwen2.5:7b"),
}

EVIDENCE_PAT = re.compile(r"[\u4e00-\u9fa5]{2,8}(?:资料|答案|微信|论文|宿舍|身份证|手机号|住址)")

LABEL_EVIDENCE_PATTERNS = {
    "ad": re.compile(r"微信|代写|刷单|返利|代理|免费领|答案|私聊|出售|包过"),
    "abuse": re.compile(r"脑子|笑死|滚|丢人|没上过学|配"),
    "privacy": re.compile(r"身份证|手机号|住址|钥匙"),
}


def _post_json(url, payload, api_key, timeout=30):
    req = urllib.request.Request(
        url, data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json",
                 "Authorization": f"Bearer {api_key}"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.loads(r.read().decode("utf-8"))


def extract_evidence(text, label):
    """从原文中抽取包含触发标签关键词的连续证据片段。"""
    if label == "normal":
        return ""

    pattern = LABEL_EVIDENCE_PATTERNS.get(label)
    if pattern is None:
        return ""

    match = pattern.search(text)
    if match is None:
        return ""

    start = max(0, match.start() - 12)
    end = min(len(text), match.end() + 12)
    return text[start:end]


class LLMClient:
    def __init__(self, backend=None, base_url=None, model=None, api_key=None):
        self.backend = (backend or os.getenv("LLM_BACKEND", "mock")).lower()
        default_url, default_model = PROFILES.get(
            self.backend,
            PROFILES["mock"] if "mock" in PROFILES else PROFILES["local"]
        )
        self.base_url = (base_url or os.getenv("LLM_BASE_URL") or default_url).rstrip("/")
        self.model = model or os.getenv("LLM_MODEL") or default_model
        self.api_key = api_key or os.getenv("LLM_API_KEY", "EMPTY")
        self.calls = 0
        try:
            self.max_retries = max(0, int(os.getenv("LLM_MAX_RETRIES", "1")))
        except ValueError:
            self.max_retries = 1

    def chat(self, messages, temperature=0.2, max_tokens=512, raise_errors=False):
        self.calls += 1
        if self.backend == "mock":
            return self._mock(messages)

        payload = {"model": self.model, "messages": messages,
                   "temperature": temperature, "max_tokens": max_tokens}
        try:
            data = _post_json(f"{self.base_url}/chat/completions", payload, self.api_key)
            return data["choices"][0]["message"]["content"]
        except (urllib.error.URLError, TimeoutError, KeyError, ValueError, OSError) as exc:
            if raise_errors:
                raise
            return self._mock(messages)

    def _mock(self, messages):
        """离线替身: 用规则模拟结构化输出。"""
        system = messages[0]["content"] if messages else ""
        text = messages[-1]["content"]
        if "解释生成器" in system:
            m = re.search(r"依据: (.+)$", text)
            return f"因为你关注{m.group(1) if m else '相关内容'}，所以为你推荐。"

        label = "ad" if re.search(r"微信|代写|刷单|返利|代理", text) else \
                "abuse" if re.search(r"脑子|笑死|滚|丢人|配", text) else \
                "privacy" if re.search(r"身份证|手机号|住址|钥匙", text) else "normal"
        evidence = extract_evidence(text, label)
        return json.dumps(
            {"label": label, "confidence": 0.62, "evidence": evidence},
            ensure_ascii=False
        )

    def _parse_audit_json(self, raw):
        if not isinstance(raw, str):
            raise ValueError("模型返回不是字符串")
        start = raw.find("{")
        end = raw.rfind("}")
        if start == -1 or end < start:
            raise ValueError("模型返回中没有 JSON 对象")

        obj = json.loads(raw[start:end + 1])
        if not isinstance(obj, dict):
            raise ValueError("模型返回的 JSON 不是对象")

        label = obj.get("label")
        if label not in {"normal", "ad", "abuse", "privacy"}:
            raise ValueError("label 不在允许的枚举范围内")

        try:
            confidence = float(obj.get("confidence", 0.0))
        except (TypeError, ValueError):
            confidence = 0.0

        obj["label"] = label
        obj["confidence"] = max(0.0, min(1.0, confidence))
        if not isinstance(obj.get("evidence", ""), str):
            obj["evidence"] = ""
        return obj

    def _evidence_for(self, text, label, fallback=""):
        if label == "normal":
            return ""
        evidence = extract_evidence(text, label)
        if evidence:
            return evidence
        if isinstance(fallback, str) and fallback and fallback in text:
            return fallback
        return ""

    def moderate(self, text):
        messages = [
            {"role": "system", "content": "你是校园社群内容审核员, 只输出 JSON, "
                                          "字段为 label(normal/ad/abuse/privacy), "
                                          "confidence(0-1), evidence(原文片段)。"},
            {"role": "user", "content": text},
        ]

        for attempt in range(self.max_retries + 1):
            try:
                raw = self.chat(messages, raise_errors=True)
                obj = self._parse_audit_json(raw)
            except (urllib.error.URLError, TimeoutError, KeyError, ValueError,
                    OSError, TypeError):
                continue

            obj["evidence"] = self._evidence_for(
                text, obj["label"], obj.get("evidence", "")
            )
            obj["retry_count"] = attempt
            obj["degraded"] = False
            return obj

        raw = self._mock(messages)
        try:
            obj = self._parse_audit_json(raw)
        except (ValueError, TypeError):
            obj = {"label": "normal", "confidence": 0.0, "evidence": ""}

        obj["evidence"] = self._evidence_for(
            text, obj["label"], obj.get("evidence", "")
        )
        obj["retry_count"] = self.max_retries
        obj["degraded"] = True
        return obj

    def explain(self, user_id, item_title, reason):
        raw = self.chat([
            {"role": "system", "content": "你是推荐系统解释生成器, 用一句中文说明推荐理由, "
                                          "不超过 40 字, 不要编造事实。"},
            {"role": "user", "content": f"用户 {user_id} 被推荐《{item_title}》, 依据: {reason}"},
        ], max_tokens=64)
        return raw.strip().strip('"')