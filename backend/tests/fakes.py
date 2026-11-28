"""Shared scripted fakes for the AI SDK clients (no network)."""
import json
from types import SimpleNamespace

import anthropic
import httpx2
from google.genai import types as gt


class Block:
    def __init__(self, **kw):
        self.__dict__.update(kw)
        self._data = kw

    def model_dump(self, mode="json", exclude_none=True):
        return dict(self._data)


class Resp:
    def __init__(self, stop_reason, content):
        self.stop_reason = stop_reason
        self.content = content


def text(t):
    return Block(type="text", text=t)


def tool_use(id_, name, **inp):
    return Block(type="tool_use", id=id_, name=name, input=inp)


class FakeClient:
    """Scripted responses; records every request."""

    def __init__(self, script):
        self.script = list(script)
        self.requests = []
        self.beta = self
        self.messages = self

    def create(self, **kwargs):
        # snapshot: the loop mutates the messages list afterwards
        kwargs = dict(kwargs)
        kwargs["messages"] = [dict(m) for m in kwargs["messages"]]
        self.requests.append(kwargs)
        nxt = self.script.pop(0)
        if isinstance(nxt, Exception):
            raise nxt
        return nxt


# ----------------------------------------------------------------- Gemini
def gmodel(name, display, actions=("generateContent",), desc="d"):
    return SimpleNamespace(name=f"models/{name}", display_name=display, description=desc, supported_actions=list(actions))


GEMINI_LIST = [
    gmodel("gemini-2.5-pro", "Gemini 2.5 Pro"),  # 2.x is retired for new users: must be hidden
    gmodel("gemini-2.5-flash", "Gemini 2.5 Flash"),
    gmodel("gemini-2.5-flash-lite", "Gemini 2.5 Flash-Lite"),
    gmodel("gemini-3-flash-preview", "Gemini 3 Flash Preview"),
    gmodel("gemini-3.1-flash", "Gemini 3.1 Flash"),
    gmodel("gemini-3.1-flash-lite", "Gemini 3.1 Flash-Lite"),
    gmodel("gemini-3.2-flash-lite-preview", "Gemini 3.2 Flash-Lite Preview"),
    gmodel("gemini-embedding-001", "Embedding", actions=("embedContent",)),
    gmodel("gemini-2.5-flash-preview-tts", "TTS"),
    gmodel("gemini-2.5-flash-image", "Image gen"),
    gmodel("gemini-2.5-flash-live", "Live"),
    gmodel("gemini-2.5-flash-native-audio", "Audio"),
    gmodel("gemini-old-embed-only", "No generate", actions=("countTokens",)),
    gmodel("gemma-3-27b", "Gemma"),
    gmodel("imagen-4", "Imagen"),
]


class FakeGeminiClient:
    """Scripted generate_content responses; records every request (contents snapshot)."""

    def __init__(self, script=(), models=GEMINI_LIST):
        self.script = list(script)
        self.requests = []
        self.models = self
        self._models = models

    def list(self, config=None):
        return list(self._models)

    def generate_content(self, *, model, contents, config=None):
        self.requests.append({"model": model, "contents": list(contents), "config": config})
        nxt = self.script.pop(0)
        if isinstance(nxt, Exception):
            raise nxt
        return nxt


def reply(*parts, finish="STOP"):
    return gt.GenerateContentResponse(
        candidates=[gt.Candidate(content=gt.Content(role="model", parts=list(parts)), finish_reason=finish)]
    )


def call(name, id_=None, **args):
    return gt.Part(function_call=gt.FunctionCall(id=id_, name=name, args=args), thought_signature=b"sig-" + name.encode())


# ----------------------------------------------------------------- real SDK clients over a fake transport
def message_json(content, stop_reason="end_turn", model="claude-haiku-5-5"):
    """A Messages API response body."""
    return {
        "id": "msg_test", "type": "message", "role": "assistant", "model": model, "content": content,
        "stop_reason": stop_reason, "stop_sequence": None, "usage": {"input_tokens": 10, "output_tokens": 5},
    }


def error_json(error_type, message):
    return {"type": "error", "error": {"type": error_type, "message": message}}


class ScriptedAnthropicServer:
    """An httpx2 transport standing in for api.anthropic.com. Responses are consumed in order.

    An item is a dict (200 JSON body), a `(status, body)` tuple, or an Exception instance (raised by the transport).
    Every request is recorded with its decoded JSON body. `GET /v1/models` answers 200 unless `models_status` is set.
    """

    def __init__(self, script=(), models_status=200):
        self.script = list(script)
        self.requests: list[dict] = []
        self.models_status = models_status

    def __call__(self, request: httpx2.Request) -> httpx2.Response:
        body = json.loads(request.content) if request.content else None
        self.requests.append({"method": request.method, "path": request.url.path, "headers": dict(request.headers), "json": body})
        if request.url.path.endswith("/models"):
            if self.models_status == 200:
                return httpx2.Response(200, json={"data": [], "has_more": False, "first_id": None, "last_id": None})
            return httpx2.Response(self.models_status, json=error_json("error", "models failed"))
        nxt = self.script.pop(0)
        if isinstance(nxt, Exception):
            raise nxt
        if isinstance(nxt, tuple):
            return httpx2.Response(nxt[0], json=nxt[1])
        return httpx2.Response(200, json=nxt)

    @property
    def messages_calls(self) -> list[dict]:
        return [r for r in self.requests if r["path"].endswith("/messages")]

    def client(self, api_key="fake-placeholder-key-0000") -> anthropic.Anthropic:
        return anthropic.Anthropic(
            api_key=api_key, base_url="http://anthropic.test", max_retries=0,
            http_client=httpx2.Client(transport=httpx2.MockTransport(self)),
        )
