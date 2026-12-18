"""One client for the Grok API. The key is never written into the repo.

Locally the key is XAI_API_KEY. On Streamlit Community Cloud it is the same
name inside the app secrets. Every JSON answer is checked, and a bad one is
sent back a single time.
"""

import json
import os
import re
from dataclasses import dataclass, field

from pydantic import BaseModel

from purecart.config import API_BASE, DEFAULT_MODEL

MISSING_KEY_MESSAGE = (
    "Connect your Grok API key to use this. "
    "Set XAI_API_KEY in your environment, or add it under Secrets on Streamlit Community Cloud."
)


class GrokError(Exception):
    def __init__(self, message: str):
        super().__init__(message)
        self.message = message


class MissingKeyError(GrokError):
    def __init__(self, message: str = MISSING_KEY_MESSAGE):
        super().__init__(message)


@dataclass
class ToolCall:
    id: str
    name: str
    arguments: str


@dataclass
class LLMMessage:
    content: str | None = None
    tool_calls: list[ToolCall] = field(default_factory=list)


@dataclass
class WebSearchReply:
    """Text from a Responses API call that was allowed to use web_search, plus cited URLs."""

    text: str
    urls: list[str] = field(default_factory=list)


def extract_json(text: str) -> dict:
    """Pull the JSON object out of a reply, including fenced blocks."""
    raw = (text or "").strip()
    if not raw:
        raise ValueError("empty reply")
    fenced = re.search(r"```(?:json)?\s*(\{.*\})\s*```", raw, re.DOTALL)
    if fenced:
        raw = fenced.group(1)
    else:
        start, end = raw.find("{"), raw.rfind("}")
        if start == -1 or end <= start:
            raise ValueError("no json object")
        raw = raw[start : end + 1]
    data = json.loads(raw)
    if not isinstance(data, dict):
        raise ValueError("json was not an object")
    return data


def get_api_key() -> str:
    key = os.environ.get("XAI_API_KEY", "").strip()
    if key:
        return key
    try:
        import streamlit as st

        if "XAI_API_KEY" in st.secrets:
            return str(st.secrets["XAI_API_KEY"]).strip()
    except Exception:
        return ""
    return ""


def get_model() -> str:
    model = os.environ.get("XAI_MODEL", "").strip()
    if model:
        return model
    try:
        import streamlit as st

        if "XAI_MODEL" in st.secrets:
            value = str(st.secrets["XAI_MODEL"]).strip()
            if value:
                return value
    except Exception:
        pass
    return DEFAULT_MODEL


class GrokClient:
    def __init__(self, api_key: str, model: str | None = None, timeout: float = 75, max_retries: int = 2):
        if not api_key:
            raise MissingKeyError()
        from openai import OpenAI

        self.model = model or DEFAULT_MODEL
        self.timeout = timeout
        self.max_retries = max_retries
        self._client = OpenAI(
            api_key=api_key, base_url=API_BASE, timeout=timeout, max_retries=max_retries
        )

    def complete(
        self,
        messages,
        *,
        tools=None,
        json_mode: bool = False,
        timeout: float | None = None,
        max_retries: int | None = None,
    ) -> LLMMessage:
        from openai import (
            APIConnectionError,
            APITimeoutError,
            AuthenticationError,
            BadRequestError,
            RateLimitError,
        )

        kwargs = {
            "model": self.model,
            "messages": messages,
            "temperature": 0.2,
            "max_tokens": 4096,
        }
        if tools:
            kwargs["tools"] = tools
            kwargs["tool_choice"] = "auto"
        elif json_mode:
            kwargs["response_format"] = {"type": "json_object"}

        try:
            response = self._create(kwargs, timeout=timeout, max_retries=max_retries)
        except APITimeoutError as exc:
            raise GrokError("Grok took too long to answer. Try again in a moment.") from exc
        except AuthenticationError as exc:
            raise GrokError("That API key was rejected. Check XAI_API_KEY and try again.") from exc
        except RateLimitError as exc:
            raise GrokError("Grok is busy right now. Wait a few seconds and try again.") from exc
        except APIConnectionError as exc:
            raise GrokError("Grok couldn't be reached. Check your connection and try again.") from exc
        except BadRequestError:
            if "response_format" in kwargs:
                kwargs.pop("response_format")
                try:
                    response = self._create(kwargs, timeout=timeout, max_retries=max_retries)
                except Exception as exc:
                    raise GrokError("Grok couldn't be reached. Check your connection and try again.") from exc
            else:
                raise GrokError("Grok couldn't answer that request. Try rephrasing it.")
        except Exception as exc:
            raise GrokError("Grok couldn't be reached. Check your connection and try again.") from exc

        choice = response.choices[0].message
        calls = []
        for call in choice.tool_calls or []:
            calls.append(
                ToolCall(
                    id=call.id,
                    name=call.function.name,
                    arguments=call.function.arguments or "{}",
                )
            )
        return LLMMessage(content=choice.content, tool_calls=calls)

    def _create(self, kwargs, timeout: float | None = None, max_retries: int | None = None):
        client = self._client
        if timeout is not None or max_retries is not None:
            client = self._client.with_options(
                timeout=self.timeout if timeout is None else timeout,
                max_retries=self.max_retries if max_retries is None else max_retries,
            )
        return client.chat.completions.create(**kwargs)

    def web_search(self, prompt: str, allowed_domains: list[str] | None = None) -> WebSearchReply:
        """Server-side web search on the Responses API. Model is grok-4.7 unless overridden.

        The tool is ``{"type": "web_search"}``. Domain filters, when used, are
        passed as ``filters.allowed_domains`` (at most five).
        """
        from openai import APIConnectionError, APITimeoutError, AuthenticationError, RateLimitError

        tool = {"type": "web_search"}
        if allowed_domains:
            tool["filters"] = {"allowed_domains": list(allowed_domains)[:5]}
        try:
            response = self._client.responses.create(
                model=self.model,
                input=[{"role": "user", "content": prompt}],
                tools=[tool],
            )
        except APITimeoutError as exc:
            raise GrokError("Grok took too long to answer. Try again in a moment.") from exc
        except AuthenticationError as exc:
            raise GrokError("That API key was rejected. Check XAI_API_KEY and try again.") from exc
        except RateLimitError as exc:
            raise GrokError("Grok is busy right now. Wait a few seconds and try again.") from exc
        except APIConnectionError as exc:
            raise GrokError("Grok couldn't be reached. Check your connection and try again.") from exc
        except Exception as exc:
            raise GrokError("Grok couldn't be reached. Check your connection and try again.") from exc
        payload = response.model_dump() if hasattr(response, "model_dump") else {}
        text = getattr(response, "output_text", None) or _response_text(payload)
        return WebSearchReply(text=text or "", urls=_response_urls(payload, text or ""))


class ScriptedClient:
    """Replies queued up by tests. Same methods as GrokClient."""

    def __init__(self, replies: list[LLMMessage], searches: list | None = None):
        self._replies = list(replies)
        self._searches = list(searches or [])
        self.calls = []

    def complete(
        self,
        messages,
        *,
        tools=None,
        json_mode: bool = False,
        timeout: float | None = None,
        max_retries: int | None = None,
    ) -> LLMMessage:
        self.calls.append(
            {
                "tools": bool(tools),
                "json_mode": json_mode,
                "timeout": timeout,
                "max_retries": max_retries,
            }
        )
        if not self._replies:
            raise GrokError("Grok sent a reply I couldn't read. Try rephrasing your request.")
        return self._replies.pop(0)

    def web_search(self, prompt: str, allowed_domains: list[str] | None = None) -> WebSearchReply:
        self.calls.append({"web_search": True, "domains": allowed_domains})
        if not self._searches:
            raise GrokError("Grok took too long to answer. Try again in a moment.")
        item = self._searches.pop(0)
        if isinstance(item, Exception):
            raise item
        return item


def _response_text(payload: dict) -> str:
    if payload.get("output_text"):
        return str(payload["output_text"])
    parts = []
    for item in payload.get("output") or []:
        if not isinstance(item, dict):
            continue
        if item.get("content") and isinstance(item["content"], str):
            parts.append(item["content"])
        for block in item.get("content") or []:
            if isinstance(block, dict) and block.get("text"):
                parts.append(str(block["text"]))
    return "\n".join(parts)


def _response_urls(payload: dict, text: str) -> list[str]:
    found = []

    def walk(node):
        if isinstance(node, dict):
            for key, value in node.items():
                if key in {"url", "uri"} and isinstance(value, str) and value.startswith("http"):
                    found.append(value)
                else:
                    walk(value)
        elif isinstance(node, list):
            for value in node:
                walk(value)

    walk(payload)
    # Keep order, drop duplicates.
    seen = set()
    urls = []
    for url in found:
        if url not in seen:
            seen.add(url)
            urls.append(url)
    return urls


def parse_model(message: LLMMessage, schema: type[BaseModel]) -> BaseModel:
    return schema.model_validate(extract_json(message.content or ""))


def assistant_dict(message: LLMMessage) -> dict:
    payload = {"role": "assistant", "content": message.content or ""}
    if message.tool_calls:
        payload["tool_calls"] = [
            {
                "id": call.id,
                "type": "function",
                "function": {"name": call.name, "arguments": call.arguments},
            }
            for call in message.tool_calls
        ]
    return payload


def build_client():
    key = get_api_key()
    if not key:
        return None
    return GrokClient(key, get_model())
