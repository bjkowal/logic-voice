"""The only module that opens a network socket.

``post_json`` is called from AIBrain.interpret, and only after the brain has
checked that it is enabled. Headers (which may hold an API key) are not logged.
"""

from __future__ import annotations

import json
from dataclasses import dataclass

from logic_voice.errors import AITransportError


@dataclass(frozen=True)
class HTTPRequest:
    url: str
    headers: dict[str, str]
    body: dict[str, object]


def post_json(request: HTTPRequest, timeout: float = 30.0) -> dict[str, object]:
    import urllib.error
    import urllib.request

    payload = json.dumps(request.body).encode("utf-8")
    outgoing = urllib.request.Request(
        request.url,
        data=payload,
        headers=request.headers,
        method="POST",
    )
    try:
        with urllib.request.urlopen(outgoing, timeout=timeout) as response:
            raw = response.read().decode("utf-8")
    except urllib.error.HTTPError as exc:
        raise AITransportError(f"AI request failed with HTTP {exc.code}") from exc
    except urllib.error.URLError as exc:
        raise AITransportError("AI request failed") from exc
    try:
        parsed = json.loads(raw)
    except json.JSONDecodeError as exc:
        raise AITransportError("AI response was not JSON") from exc
    if not isinstance(parsed, dict):
        raise AITransportError("AI response was not a JSON object")
    return parsed
