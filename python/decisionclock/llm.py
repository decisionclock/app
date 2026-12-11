"""One request to a language model, in one of two wire formats. Standard library only.

The model is optional. Nothing here calculates anything: the application uses a model only
to read free text into fields a person then checks, and to word facts the planner has
already computed. With no provider set everything works without it.

Settings come from the environment of the server process:

    DECISIONCLOCK_LLM_PROVIDER   "" (off, the default), "anthropic", "openai", "mock" or "mock-openai"
    DECISIONCLOCK_LLM_MODEL      model id; required for "openai", optional otherwise
    DECISIONCLOCK_LLM_BASE_URL   where the API is, for an OpenAI-compatible server or a proxy
    DECISIONCLOCK_LLM_API_KEY    the key; read here at the moment of the request and nowhere else

The key is never returned, stored or logged. "mock" and "mock-openai" talk to the llm-mock
container of the compose project: a stand-in with fixed rules, for demos and tests.

The Anthropic format is written by hand, not with the anthropic package, because the
package in the SCO image predates the current request parameters and cannot be upgraded there.
"""
import json
import os
import re
import socket
import urllib.error
import urllib.request

PROVIDERS = {
    "anthropic": {"format": "anthropic", "baseUrl": "https://api.anthropic.com", "model": "claude-opus-5-5", "needsKey": True},
    "openai": {"format": "openai", "baseUrl": "https://api.openai.com/v1", "model": "", "needsKey": True},
    "mock": {"format": "anthropic", "baseUrl": "http://llm-mock:8080", "model": "mock-extractor", "needsKey": False},
    "mock-openai": {"format": "openai", "baseUrl": "http://llm-mock:8080/v1", "model": "mock-extractor", "needsKey": False},
}
ANTHROPIC_VERSION = "2026-10-21"
# Models that take a server-side fallback when a safety classifier declines a request.
FALLBACK_BETA = "server-side-fallback-2026-07-01"
FALLBACK_MODELS = ("claude-opus-5-5", "claude-opus-5", "claude-fable-5-2", "claude-fable-5-1", "claude-sonnet-5-5")
TIMEOUT_SECONDS = 20
MAX_OUTPUT_TOKENS = 16000


def settings(overrides=None, environ=None):
    """Which model is in use, without the key:
    {"available", "provider", "format", "model", "baseUrl", "mock", "reason"}.
    overrides = {"provider", "model", "baseUrl"} take precedence over the environment."""
    environ = os.environ if environ is None else environ
    overrides = overrides or {}

    def pick(name, variable):
        return str(overrides.get(name) or environ.get(variable) or "").strip()

    provider = pick("provider", "DECISIONCLOCK_LLM_PROVIDER").lower()
    result = {"available": False, "provider": provider or "disabled", "format": None, "model": None, "baseUrl": None, "mock": False, "reason": None}
    if provider in ("", "disabled", "none", "off"):
        result.update(provider="disabled", reason="No model provider is set.")
        return result
    known = PROVIDERS.get(provider)
    if not known:
        result["reason"] = "Unknown provider '%s': use anthropic, openai, mock or mock-openai." % provider
        return result
    result.update(format=known["format"], mock=provider.startswith("mock"),
                  model=pick("model", "DECISIONCLOCK_LLM_MODEL") or known["model"],
                  baseUrl=(pick("baseUrl", "DECISIONCLOCK_LLM_BASE_URL") or known["baseUrl"]).rstrip("/"))
    if not result["model"]:
        result["reason"] = "DECISIONCLOCK_LLM_MODEL is not set."
    elif known["needsKey"] and not str(environ.get("DECISIONCLOCK_LLM_API_KEY") or "").strip():
        result["reason"] = "DECISIONCLOCK_LLM_API_KEY is not set."
    else:
        result["available"] = True
    return result


def post_json(url, headers, body, timeout):
    """(HTTP status, parsed body or None). Status 0 with "timeout" or "unreachable" when no answer came."""
    request = urllib.request.Request(url, data=json.dumps(body).encode("utf-8"), headers=headers, method="POST")
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            return response.status, json.loads(response.read().decode("utf-8"))
    except urllib.error.HTTPError as error:
        error.close()
        return error.code, None
    except (socket.timeout, TimeoutError):
        return 0, "timeout"
    except urllib.error.URLError as error:
        return 0, "timeout" if isinstance(error.reason, (socket.timeout, TimeoutError)) else "unreachable"
    except (OSError, ValueError):
        return 0, "unreachable"


def anthropic_request(config, key, system, user):
    """(url, headers, body) of a Messages API request."""
    headers = {"Content-Type": "application/json", "x-api-key": key, "anthropic-version": ANTHROPIC_VERSION}
    body = {"model": config["model"], "max_tokens": MAX_OUTPUT_TOKENS, "system": system,
            "messages": [{"role": "user", "content": user}]}
    if not config["model"].startswith("claude-haiku-4"):
        # The tasks here are short and well specified.
        body["output_config"] = {"effort": "low"}
    if config["model"] in FALLBACK_MODELS:
        headers["anthropic-beta"] = FALLBACK_BETA
        body["fallbacks"] = "default"
    return config["baseUrl"] + "/v1/messages", headers, body


def anthropic_text(answer):
    """(text, reason) from a Messages API response."""
    if answer.get("stop_reason") == "refusal":
        return None, "refusal"
    text = "".join(block.get("text", "") for block in answer.get("content") or [] if isinstance(block, dict) and block.get("type") == "text")
    return (text, "ok") if text.strip() else (None, "empty")


def openai_request(config, key, system, user):
    """(url, headers, body) of a chat completions request."""
    headers = {"Content-Type": "application/json", "Authorization": "Bearer " + key}
    body = {"model": config["model"], "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}]}
    return config["baseUrl"] + "/chat/completions", headers, body


def openai_text(answer):
    """(text, reason) from a chat completions response."""
    choices = answer.get("choices") or []
    message = choices[0].get("message") if choices and isinstance(choices[0], dict) else None
    if not isinstance(message, dict):
        return None, "bad_response"
    if message.get("refusal"):
        return None, "refusal"
    text = message.get("content")
    return (text, "ok") if isinstance(text, str) and text.strip() else (None, "empty")


FORMATS = {"anthropic": (anthropic_request, anthropic_text), "openai": (openai_request, openai_text)}


def complete(config, system, user, environ=None, post=post_json, timeout=TIMEOUT_SECONDS):
    """(text, reason): one answer of the model to one message, or (None, why not).
    reason is "ok", "unavailable", "timeout", "unreachable", "http_<status>", "refusal",
    "empty" or "bad_response". One request, no retries, never raises for a failed call."""
    if not config.get("available"):
        return None, "unavailable"
    environ = os.environ if environ is None else environ
    key = str(environ.get("DECISIONCLOCK_LLM_API_KEY") or "").strip() or "mock"
    build, read = FORMATS[config["format"]]
    url, headers, body = build(config, key, system, user)
    status, answer = post(url, headers, body, timeout)
    if status == 0:
        return None, answer
    if status != 200:
        return None, "http_%d" % status
    if not isinstance(answer, dict):
        return None, "bad_response"
    return read(answer)


NUMBER = re.compile(r"(?<![\w.])\d[\d,]*(?:\.\d+)?(?![\w])")
DATE = re.compile(r"\b\d{4}-\d{2}-\d{2}\b")
IDENTIFIER = re.compile(r"\b[A-Z][A-Z0-9]*(?:[-|_][A-Z0-9]+)+\b")


def claims(text):
    """The checkable tokens of a text: ISO dates, identifiers such as SHIP-0042, and numbers."""
    text = str(text)
    found = set(DATE.findall(text)) | set(IDENTIFIER.findall(text))
    rest = IDENTIFIER.sub(" ", DATE.sub(" ", text))
    for number in NUMBER.findall(rest):
        value = float(number.replace(",", ""))
        found.add(str(int(value)) if value.is_integer() else repr(value))
    return found


def ungrounded(text, facts):
    """The dates, identifiers and numbers of the text that are not among the facts, sorted.
    A text a model wrote is shown only when this is empty; otherwise the template stands.
    facts is any JSON-like value, or a text."""
    known = claims(facts if isinstance(facts, str) else json.dumps(facts, ensure_ascii=False))
    return sorted(claims(text) - known)
