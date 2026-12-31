"""Client for the university's OpenAI-compatible model gateway (experiment branch only).

It has the same `complete` method as LLMJudgementService, so AIService can use it without any change
to the frozen V1 and V2 files. The API key is read from SKILLALIGN_GATEWAY_KEY and is never stored,
printed or included in an error. Requests go only to the hosts below: proxies and redirects are off,
because either could send the text to another machine without notice.
"""
from __future__ import annotations

import json
import os
import socket
import types
from contextlib import contextmanager
from urllib.error import HTTPError
from urllib.parse import urlparse
from urllib.request import HTTPRedirectHandler, ProxyHandler, Request, build_opener

ALLOWED_HOSTS = {"ai-gpu-01", "ai-gpu-01.utm.my", "localhost", "127.0.0.1"}
KEY_VARIABLE = "SKILLALIGN_GATEWAY_KEY"


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None  # urllib then raises HTTPError for the 3xx response


class GatewayLLM:
    def __init__(self, base_url: str, model: str, *, max_new_tokens: int, request_options: dict | None = None,
                 timeout: float = 60):
        url = urlparse(base_url)
        if url.scheme not in ("http", "https") or url.hostname not in ALLOWED_HOSTS:
            raise ValueError(f"The gateway host must be one of {sorted(ALLOWED_HOSTS)}")
        self.key = os.environ.get(KEY_VARIABLE, "").strip()
        if not self.key:
            raise ValueError(f"Set {KEY_VARIABLE} to your gateway API key")
        self.base_url, self.host, self.model = base_url.rstrip("/"), url.hostname, model
        self.options, self.timeout = request_options or {}, timeout
        self.config = types.SimpleNamespace(max_new_tokens=max_new_tokens)
        self.opener = build_opener(ProxyHandler({}), NoRedirect)

    def send(self, path: str, body: dict | None = None) -> tuple[dict, dict]:
        """One request: the JSON reply and the response headers."""
        request = Request(self.base_url + path, data=None if body is None else json.dumps(body).encode(),
                          headers={"Content-Type": "application/json", "Authorization": f"Bearer {self.key}"})
        try:
            with self.opener.open(request, timeout=self.timeout) as response:
                return json.load(response), dict(response.headers)
        except HTTPError as exc:
            detail = exc.read(500).decode("utf-8", "replace").replace(self.key, "[KEY]")
            raise RuntimeError(f"Gateway returned HTTP {exc.code}: {detail}") from None

    def complete(self, messages: list[dict], generation_budget: int) -> tuple[str, dict, str]:
        """One reply at temperature 0: the raw text, the token counts and the finish reason."""
        reply, _ = self.send("/chat/completions", {"model": self.model, "messages": messages, "temperature": 0,
                                                   "max_tokens": generation_budget, **self.options})
        choice, usage = reply["choices"][0], reply.get("usage") or {}
        return (choice["message"].get("content") or "",
                {k: usage.get(k) for k in ("prompt_tokens", "completion_tokens")}, choice.get("finish_reason"))


@contextmanager
def only_host(host: str | None, blocked: list[str]):
    """Refuse and record every connection except to this machine and, if given, the gateway host."""
    allowed = {"127.0.0.1", "::1", "localhost"}
    if host:
        allowed |= {host} | {info[4][0] for info in socket.getaddrinfo(host, None)}
    originals = socket.socket.connect, socket.socket.connect_ex

    def guard(original):
        def checked(sock, address):
            if sock.family in (socket.AF_INET, socket.AF_INET6) and address[0] not in allowed:
                blocked.append(sock.family.name)
                raise ConnectionRefusedError("Only the gateway may be contacted during the experiment")
            return original(sock, address)
        return checked

    socket.socket.connect, socket.socket.connect_ex = map(guard, originals)
    try:
        yield
    finally:
        socket.socket.connect, socket.socket.connect_ex = originals
