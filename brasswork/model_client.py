"""Talk to an OpenAI-compatible chat completions endpoint, using only the standard library."""

import http.client
import json
import math
import re
import time
import urllib.error
import urllib.request
from collections.abc import Mapping
from dataclasses import dataclass

ATTEMPTS = 3  # for one application
DEFAULT_TIMEOUT = 60.0  # seconds
LONGEST_WAIT = 60.0  # seconds, however long a rate limit asks for
RATE_LIMIT_WAITS = [10.0, 30.0]  # seconds, when the endpoint does not say how long
OTHER_WAITS = [1.0, 2.0]
LARGEST_REPLY = 1_000_000  # bytes


@dataclass
class Settings:
    base_url: str
    model: str
    api_key: str
    timeout: float


def read_settings(environment: Mapping[str, str]) -> Settings:
    """Read the model settings. Raises ValueError, saying what to do, if they cannot be used."""
    base_url = environment.get("LLM_BASE_URL", "").strip()
    model = environment.get("LLM_MODEL", "").strip()
    missing = [name for name, value in [("LLM_BASE_URL", base_url), ("LLM_MODEL", model)] if not value]
    if missing:
        raise ValueError(f"{' and '.join(missing)} not set")
    if not base_url.lower().startswith(("http://", "https://")):
        raise ValueError("LLM_BASE_URL must start with http:// or https://")
    typed = environment.get("LLM_TIMEOUT_SECONDS", "").strip()
    try:
        timeout = float(typed) if typed else DEFAULT_TIMEOUT
    except ValueError:
        timeout = math.nan
    if not 0 < timeout < math.inf:
        raise ValueError("LLM_TIMEOUT_SECONDS must be a number of seconds above 0")
    api_key = environment.get("LLM_API_KEY", "").strip()
    return Settings(base_url.rstrip("/"), model, api_key, timeout)


class ModelFailed(Exception):
    """No usable reply. The message says why, without anything the applicant or the key holds."""

    def __init__(self, why: str, unreachable: bool):
        super().__init__(why)
        self.unreachable = unreachable  # the endpoint itself failed, not just this one reply


class UnreadableReply(Exception):
    pass


def ask_model(settings: Settings, messages: list[dict]) -> dict:
    """The JSON object the model replies with, trying a few times. Raises ModelFailed."""
    # Some endpoints refuse these extras, so they are dropped if the request is called bad.
    extras: dict = {"temperature": 0, "response_format": {"type": "json_object"}}
    for attempt in range(ATTEMPTS):
        wait = OTHER_WAITS[min(attempt, len(OTHER_WAITS) - 1)]
        try:
            return read_reply(post(settings, {"model": settings.model, "messages": messages, **extras}))
        except UnreadableReply:
            why, unreachable = "the reply could not be read", False
        except urllib.error.HTTPError as error:
            why, unreachable = f"the endpoint answered with HTTP {error.code}", True
            if error.code == 400 and extras:
                extras, wait = {}, 0.0
            elif error.code == 429:
                why = "the endpoint's rate limit was reached"
                wait = asked_wait(error, RATE_LIMIT_WAITS[min(attempt, len(RATE_LIMIT_WAITS) - 1)])
            elif error.code < 500 and error.code != 408:
                raise ModelFailed(why, unreachable) from error  # asking again would not help
        except (OSError, http.client.HTTPException, ValueError) as error:
            timed_out = isinstance(error, TimeoutError) or isinstance(getattr(error, "reason", None), TimeoutError)
            why = "the endpoint did not answer in time" if timed_out else "the endpoint could not be reached"
            unreachable = True
        if attempt + 1 < ATTEMPTS:
            time.sleep(wait)
    raise ModelFailed(why, unreachable)


def post(settings: Settings, payload: dict) -> bytes:
    headers = {"Content-Type": "application/json", "User-Agent": "brasswork"}
    if settings.api_key:
        headers["Authorization"] = f"Bearer {settings.api_key}"
    request = urllib.request.Request(
        f"{settings.base_url}/chat/completions", json.dumps(payload).encode("ascii"), headers
    )
    with urllib.request.urlopen(request, timeout=settings.timeout) as response:
        return response.read(LARGEST_REPLY)


def asked_wait(error: urllib.error.HTTPError, otherwise: float) -> float:
    """The seconds the endpoint's Retry-After header asks for, within reason."""
    try:
        seconds = float(error.headers.get("Retry-After", ""))
    except ValueError:
        return otherwise
    return min(max(seconds, 0.0), LONGEST_WAIT) if math.isfinite(seconds) else otherwise


def read_reply(body: bytes) -> dict:
    """Dig the draft out of a chat completions response.

    Models often wrap the object in words, code fences or thinking, so the first complete
    object that looks like a draft is taken.
    """
    try:
        content = json.loads(body)["choices"][0]["message"]["content"]
        content = re.sub(r"(?s)<think>.*?</think>", "", content)
    except (ValueError, KeyError, IndexError, TypeError, RecursionError) as error:
        raise UnreadableReply from error
    start = content.find("{")
    if start >= 0:
        try:
            value, _ = json.JSONDecoder().raw_decode(content, start)
        except (ValueError, RecursionError) as error:
            raise UnreadableReply from error
        if isinstance(value.get("summary"), str) or isinstance(value.get("tags"), list):
            return value
    raise UnreadableReply
