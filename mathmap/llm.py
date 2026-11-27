"""智谱 BigModel / OpenAI 兼容的流式客户端。"""

from __future__ import annotations

import json
import threading
import time
from dataclasses import dataclass, field
from typing import Any, Callable

import requests

from .config import AppConfig


class LLMError(Exception):
    """API 调用失败。"""


class CancelledError(Exception):
    """用户取消。"""


@dataclass
class LLMResponse:
    content: str = ""
    tool_calls: list[dict] = field(default_factory=list)
    finish_reason: str = ""
    usage: dict | None = None


def clean_messages(messages: list[dict]) -> list[dict]:
    """去掉 UI 元数据，只保留 API 接受的字段。"""
    cleaned: list[dict] = []
    for message in messages:
        if not isinstance(message, dict):
            continue
        role = message.get("role")
        if role not in {"system", "user", "assistant", "tool"}:
            continue
        item: dict[str, Any] = {"role": role}
        content = message.get("content")
        if content is None:
            content = ""
        item["content"] = str(content)
        if message.get("tool_calls"):
            item["tool_calls"] = message["tool_calls"]
            if role == "assistant" and not item["content"]:
                item["content"] = ""
        if message.get("tool_call_id"):
            item["tool_call_id"] = message["tool_call_id"]
        if message.get("name"):
            item["name"] = message["name"]
        cleaned.append(item)
    return cleaned


def trim_messages(messages: list[dict], max_chars: int = 60000) -> list[dict]:
    """按用户轮次裁剪历史，保留 system 和最近若干轮。"""
    if not messages:
        return []
    system = messages[0] if messages[0].get("role") == "system" else None
    rest = messages[1:] if system else messages
    groups: list[list[dict]] = []
    current: list[dict] = []
    for message in rest:
        if message.get("role") == "user" and current:
            groups.append(current)
            current = [message]
        else:
            current.append(message)
    if current:
        groups.append(current)
    if not groups:
        return ([system] if system else []) + rest

    base = [system] if system else []
    total = len(json.dumps(base, ensure_ascii=False))
    selected: list[list[dict]] = []
    for group in reversed(groups):
        size = len(json.dumps(group, ensure_ascii=False))
        if selected and total + size > max_chars:
            break
        selected.insert(0, group)
        total += size
    return base + [message for group in selected for message in group]


class BigModelClient:
    def __init__(self, config: AppConfig, timeout: tuple[float, float] = (15.0, 180.0)):
        self.base_url = config.base_url.rstrip("/")
        self.api_key = config.api_key
        self.model = config.model
        self.timeout = timeout

    @property
    def endpoint(self) -> str:
        if self.base_url.endswith("/chat/completions"):
            return self.base_url
        return self.base_url + "/chat/completions"

    def _headers(self) -> dict[str, str]:
        return {
            "Authorization": f"Bearer {self.api_key}",
            "Content-Type": "application/json",
        }

    @staticmethod
    def _error_message(response: requests.Response) -> str:
        try:
            payload = response.json()
            if isinstance(payload, dict):
                error = payload.get("error")
                if isinstance(error, dict):
                    message = error.get("message") or error.get("code")
                    if message:
                        return f"API 错误（{response.status_code}）：{message}"
                message = payload.get("message")
                if message:
                    return f"API 错误（{response.status_code}）：{message}"
        except ValueError:
            pass
        text = (response.text or "").strip()
        if text:
            return f"API 错误（{response.status_code}）：{text[:500]}"
        return f"API 错误（HTTP {response.status_code}）"

    def stream_chat(
        self,
        messages: list[dict],
        tools: list[dict] | None = None,
        on_delta: Callable[[str], None] | None = None,
        cancel_event: threading.Event | None = None,
        temperature: float = 0.6,
        max_tokens: int = 4096,
    ) -> LLMResponse:
        if not self.api_key:
            raise LLMError("未配置 API Key，请在设置中填写 BIGMODEL_API_KEY")
        payload: dict[str, Any] = {
            "model": self.model,
            "messages": clean_messages(trim_messages(messages)),
            "stream": True,
            "temperature": temperature,
            "max_tokens": max_tokens,
        }
        if tools:
            payload["tools"] = tools
            payload["tool_choice"] = "auto"

        content_parts: list[str] = []
        tool_slots: dict[int, dict] = {}
        finish_reason = ""
        usage: dict | None = None
        response: requests.Response | None = None
        try:
            response = requests.post(
                self.endpoint,
                headers=self._headers(),
                json=payload,
                stream=True,
                timeout=self.timeout,
            )
            if response.status_code != 200:
                raise LLMError(self._error_message(response))
            for raw_line in response.iter_lines(decode_unicode=True):
                if cancel_event is not None and cancel_event.is_set():
                    raise CancelledError()
                if not raw_line:
                    continue
                line = raw_line.strip()
                if line.startswith(":"):
                    continue
                if line.startswith("data:"):
                    line = line[5:].strip()
                if not line or line == "[DONE]":
                    continue
                try:
                    chunk = json.loads(line)
                except json.JSONDecodeError:
                    continue
                if isinstance(chunk, dict) and chunk.get("error"):
                    error = chunk["error"]
                    message = error.get("message") if isinstance(error, dict) else str(error)
                    raise LLMError(f"API 流错误：{message}")
                if isinstance(chunk, dict) and chunk.get("usage"):
                    usage = chunk["usage"]
                choices = chunk.get("choices") or []
                for choice in choices:
                    if not isinstance(choice, dict):
                        continue
                    if choice.get("finish_reason"):
                        finish_reason = str(choice["finish_reason"])
                    delta = choice.get("delta") or {}
                    text = delta.get("content")
                    if isinstance(text, str) and text:
                        content_parts.append(text)
                        if on_delta is not None:
                            on_delta(text)
                    tool_calls = delta.get("tool_calls") or []
                    if not isinstance(tool_calls, list):
                        continue
                    for position, tool_call in enumerate(tool_calls):
                        if not isinstance(tool_call, dict):
                            continue
                        index = tool_call.get("index", position)
                        try:
                            index = int(index)
                        except (TypeError, ValueError):
                            index = position
                        slot = tool_slots.setdefault(
                            index,
                            {
                                "id": "",
                                "type": "function",
                                "function": {"name": "", "arguments": ""},
                            },
                        )
                        if tool_call.get("id"):
                            slot["id"] = str(tool_call["id"])
                        if tool_call.get("type"):
                            slot["type"] = str(tool_call["type"])
                        function = tool_call.get("function") or {}
                        name = function.get("name")
                        if name:
                            if not slot["function"]["name"]:
                                slot["function"]["name"] = str(name)
                            elif slot["function"]["name"] != str(name):
                                slot["function"]["name"] = str(name)
                        arguments = function.get("arguments")
                        if isinstance(arguments, str):
                            slot["function"]["arguments"] += arguments
                        elif isinstance(arguments, (dict, list)):
                            slot["function"]["arguments"] += json.dumps(
                                arguments, ensure_ascii=False
                            )
            if cancel_event is not None and cancel_event.is_set():
                raise CancelledError()
        except CancelledError:
            raise
        except requests.Timeout as exc:
            raise LLMError("请求超时，请检查网络后重试") from exc
        except requests.RequestException as exc:
            raise LLMError(f"网络请求失败：{exc}") from exc
        finally:
            if response is not None:
                response.close()

        tool_calls = []
        for index in sorted(tool_slots):
            slot = tool_slots[index]
            if not slot["function"]["name"]:
                continue
            if not slot["id"]:
                slot["id"] = f"call_{index}"
            tool_calls.append(slot)
        content = "".join(content_parts)
        if not content and not tool_calls and finish_reason not in {"length", "content_filter"}:
            raise LLMError("模型没有返回内容，请重试")
        return LLMResponse(
            content=content,
            tool_calls=tool_calls,
            finish_reason=finish_reason,
            usage=usage,
        )

    def test_connection(self) -> tuple[bool, str, float]:
        if not self.api_key:
            return False, "未配置 API Key", 0.0
        payload = {
            "model": self.model,
            "messages": [{"role": "user", "content": "请只回复：连接成功"}],
            "stream": False,
            "temperature": 0.1,
            "max_tokens": 32,
        }
        start = time.monotonic()
        try:
            response = requests.post(
                self.endpoint,
                headers=self._headers(),
                json=payload,
                timeout=(10, 30),
            )
            elapsed = time.monotonic() - start
            if response.status_code != 200:
                return False, self._error_message(response), elapsed
            data = response.json()
            message = (data.get("choices") or [{}])[0].get("message") or {}
            text = str(message.get("content") or "").strip()
            if not text:
                return False, "API 返回成功，但内容为空", elapsed
            return True, text[:200], elapsed
        except requests.Timeout:
            return False, "连接超时", time.monotonic() - start
        except requests.RequestException as exc:
            return False, f"网络错误：{exc}", time.monotonic() - start
        except (ValueError, KeyError, IndexError) as exc:
            return False, f"响应解析失败：{exc}", time.monotonic() - start
