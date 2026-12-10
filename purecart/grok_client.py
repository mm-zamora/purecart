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
    def __init__(self, api_key: str, model: str | None = None, timeout: float = 75):
        if not api_key:
            raise MissingKeyError()
        from openai import OpenAI

        self.model = model or DEFAULT_MODEL
        self._client = OpenAI(api_key=api_key, base_url=API_BASE, timeout=timeout)

    def complete(self, messages, *, tools=None, json_mode: bool = False) -> LLMMessage:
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
            response = self._create(kwargs)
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
                    response = self._create(kwargs)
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

    def _create(self, kwargs):
        return self._client.chat.completions.create(**kwargs)


class ScriptedClient:
    """Replies queued up by tests. Same methods as GrokClient."""

    def __init__(self, replies: list[LLMMessage]):
        self._replies = list(replies)
        self.calls = []

    def complete(self, messages, *, tools=None, json_mode: bool = False) -> LLMMessage:
        self.calls.append({"tools": bool(tools), "json_mode": json_mode})
        if not self._replies:
            raise GrokError("Grok sent a reply I couldn't read. Try rephrasing your request.")
        return self._replies.pop(0)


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
