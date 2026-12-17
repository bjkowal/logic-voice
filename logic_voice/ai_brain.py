"""Optional natural-language planner.

Off by default. When it is off, ``interpret`` raises before any request object
is handed to the transport, and ``ai_transport`` is not imported.

The model may only return allowlisted actions. The validator drops everything else.
"""

from __future__ import annotations

import json

from logic_voice.actions import Action, allowlist_prompt, validate_payload
from logic_voice.ai_transport import HTTPRequest
from logic_voice.errors import AIDisabled, ValidationError

_PROVIDERS = ("ollama", "openai", "anthropic")


class AIBrain:
    def __init__(
        self,
        *,
        enabled: bool,
        provider: str = "ollama",
        base_url: str = "http://127.0.0.1:11434",
        model: str = "llama3.2",
        api_key: str = "",
        api_key_env: str = "LOGIC_VOICE_AI_API_KEY",
        timeout_s: float = 30.0,
        transport=None,
    ) -> None:
        if provider not in _PROVIDERS:
            raise ValueError("AI provider must be ollama, openai, or anthropic")
        self.enabled = enabled
        self.provider = provider
        self.base_url = base_url
        self.model = model
        self.api_key = api_key
        self.api_key_env = api_key_env
        self.timeout_s = timeout_s
        self.transport = transport

    def interpret(self, transcript: str) -> tuple[Action, ...]:
        if not self.enabled:
            raise AIDisabled("AI brain is off; no request was sent")
        text = transcript.strip()
        if not text:
            return ()
        if len(text) > 500:
            raise ValidationError("transcript is too long for the AI brain")
        request = build_request(
            provider=self.provider,
            base_url=self.base_url,
            model=self.model,
            api_key=self._key(),
            transcript=text,
        )
        send = self.transport
        if send is None:
            from logic_voice.ai_transport import post_json

            send = lambda outgoing: post_json(outgoing, timeout=self.timeout_s)  # noqa: E731
        body = send(request)
        message = message_text(self.provider, body)
        return validate_payload(extract_json_object(message))

    def _key(self) -> str:
        if self.api_key:
            return self.api_key
        if not self.api_key_env:
            return ""
        import os

        return os.environ.get(self.api_key_env, "")


def build_request(
    *,
    provider: str,
    base_url: str,
    model: str,
    api_key: str,
    transcript: str,
) -> HTTPRequest:
    prompt = allowlist_prompt()
    root = base_url.rstrip("/")
    if provider == "ollama":
        return HTTPRequest(
            url=root + "/api/chat",
            headers={"Content-Type": "application/json"},
            body={
                "model": model,
                "stream": False,
                "format": "json",
                "messages": [
                    {"role": "system", "content": prompt},
                    {"role": "user", "content": transcript},
                ],
            },
        )
    if provider == "openai":
        headers = {"Content-Type": "application/json"}
        if api_key:
            headers["Authorization"] = f"Bearer {api_key}"
        endpoint = root[:-3] if root.endswith("/v1") else root
        return HTTPRequest(
            url=endpoint + "/v1/chat/completions",
            headers=headers,
            body={
                "model": model,
                "temperature": 0,
                "messages": [
                    {"role": "system", "content": prompt},
                    {"role": "user", "content": transcript},
                ],
            },
        )
    if provider == "anthropic":
        headers = {
            "content-type": "application/json",
            "anthropic-version": "2023-06-01",
        }
        if api_key:
            headers["x-api-key"] = api_key
        endpoint = root[:-3] if root.endswith("/v1") else root
        return HTTPRequest(
            url=endpoint + "/v1/messages",
            headers=headers,
            body={
                "model": model,
                "max_tokens": 800,
                "system": prompt,
                "messages": [{"role": "user", "content": transcript}],
            },
        )
    raise ValueError("AI provider must be ollama, openai, or anthropic")


def message_text(provider: str, body: object) -> str:
    if not isinstance(body, dict):
        raise ValidationError("AI response must be a JSON object")
    if provider == "ollama":
        message = body.get("message")
        if isinstance(message, dict) and isinstance(message.get("content"), str):
            return message["content"]
    elif provider == "openai":
        choices = body.get("choices")
        if isinstance(choices, list) and choices:
            message = choices[0].get("message") if isinstance(choices[0], dict) else None
            if isinstance(message, dict) and isinstance(message.get("content"), str):
                return message["content"]
    elif provider == "anthropic":
        blocks = body.get("content")
        if isinstance(blocks, list):
            parts = [
                block.get("text", "")
                for block in blocks
                if isinstance(block, dict) and block.get("type") == "text"
            ]
            if parts:
                return "\n".join(parts)
    raise ValidationError("AI response did not include assistant text")


def extract_json_object(text: str) -> dict[str, object]:
    cleaned = text.strip()
    if cleaned.startswith("```"):
        lines = cleaned.splitlines()
        if lines and lines[0].startswith("```"):
            lines = lines[1:]
        if lines and lines[-1].startswith("```"):
            lines = lines[:-1]
        cleaned = "\n".join(lines).strip()
    start = cleaned.find("{")
    end = cleaned.rfind("}")
    if start < 0 or end < start:
        raise ValidationError("AI response did not contain a JSON object")
    try:
        parsed = json.loads(cleaned[start : end + 1])
    except json.JSONDecodeError as exc:
        raise ValidationError("AI response was not valid JSON") from exc
    if not isinstance(parsed, dict):
        raise ValidationError("AI response JSON must be an object")
    return parsed
