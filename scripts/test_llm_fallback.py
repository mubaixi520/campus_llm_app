import sys
from pathlib import Path
from urllib.error import URLError

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "ml"))

from llm_client import LLMClient


def test_parse_retry_then_success():
    client = LLMClient()
    client.max_retries = 1
    calls = {"n": 0}

    def fake_chat(messages, **kwargs):
        calls["n"] += 1
        if calls["n"] == 1:
            return "not-json"
        return '{"label":"normal","confidence":0.9,"evidence":""}'

    client.chat = fake_chat
    result = client.moderate("今晚图书馆自习，有人一起吗")

    assert calls["n"] == 2
    assert result["retry_count"] == 1
    assert result["degraded"] is False
    assert result["label"] == "normal"
    print("parse retry -> success:", result)


def test_parse_always_failed():
    client = LLMClient()
    client.max_retries = 1
    client.chat = lambda *args, **kwargs: "still not json"
    result = client.moderate("资料免费领，加微信")

    assert result["retry_count"] == 1
    assert result["degraded"] is True
    assert result["label"] == "ad"
    assert result["evidence"] in "资料免费领，加微信"
    print("parse always failed -> fallback:", result)


def test_network_error():
    client = LLMClient()
    client.max_retries = 1

    def fail_chat(*args, **kwargs):
        raise URLError("offline")

    client.chat = fail_chat
    result = client.moderate("群里有人的身份证号，大家评评理")

    assert result["retry_count"] == 1
    assert result["degraded"] is True
    assert result["label"] == "privacy"
    assert result["evidence"] in "群里有人的身份证号，大家评评理"
    print("network error -> fallback:", result)


if __name__ == "__main__":
    test_parse_retry_then_success()
    test_parse_always_failed()
    test_network_error()
    print("all fallback tests passed")