"""Talk to an OpenAI-compatible chat completions endpoint, using only the standard library."""

import http.client
import json
import math
import re
import ssl
import time
import urllib.error
import urllib.request
from collections.abc import Mapping
from dataclasses import dataclass

ATTEMPTS = 3  # for one application
RATE_LIMIT_ATTEMPTS = 5  # a rate limit usually passes, so it is given longer
DEFAULT_TIMEOUT = 60.0  # seconds
LONGEST_WAIT = 60.0  # seconds, however long a rate limit asks for
RATE_LIMIT_WAITS = [10.0, 30.0, 60.0, 60.0]  # seconds, when the endpoint does not say how long
OTHER_WAITS = [1.0, 2.0]
# HTTP errors about one request, such as text a filter refuses. They do not mean the endpoint is down.
REFUSED_REQUEST = {400, 413, 422}
# Some endpoints refuse these, so they are dropped if a request is called bad.
EXTRAS = {"temperature": 0, "response_format": {"type": "json_object"}}
BRACES_TRIED = 50  # places in a reply where the draft's object might start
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

    def __init__(self, why: str, endpoint_failed: bool):
        super().__init__(why)
        self.endpoint_failed = endpoint_failed  # the endpoint itself, not just this one request


class UnreadableReply(Exception):
    pass


@dataclass
class Problem:
    """What went wrong with one try, and what to do about it."""

    why: str
    endpoint_failed: bool
    attempts: int = ATTEMPTS  # tries worth making in all
    waits: tuple[float, ...] = tuple(OTHER_WAITS)  # before the second try, the third, and so on


def ask_model(settings: Settings, messages: list[dict]) -> dict:
    """The JSON object the model replies with, trying a few times. Raises ModelFailed."""
    extras = EXTRAS
    tries = 0
    while True:
        try:
            return read_reply(send_request(settings, {"model": settings.model, "messages": messages, **extras}))
        except UnreadableReply:
            problem = Problem("the reply could not be read", endpoint_failed=False)
        except urllib.error.HTTPError as error:
            if error.code == 400 and extras:
                extras = {}  # ask again at once without them; this does not count as a try
                continue
            problem = http_problem(error)
        except (OSError, http.client.HTTPException, ValueError) as error:
            problem = connection_problem(error)
        tries += 1
        if tries >= problem.attempts:
            raise ModelFailed(problem.why, problem.endpoint_failed)
        time.sleep(problem.waits[min(tries, len(problem.waits)) - 1])


def http_problem(error: urllib.error.HTTPError) -> Problem:
    why = f"the endpoint answered with HTTP {error.code}"
    if error.code == 429:
        asked = asked_wait(error)
        waits = tuple(RATE_LIMIT_WAITS) if asked is None else (asked,)
        return Problem("the endpoint's rate limit was reached", True, RATE_LIMIT_ATTEMPTS, waits)
    if error.code == 408 or error.code >= 500:
        return Problem(why, endpoint_failed=True)
    # Asking the same thing again would not help.
    return Problem(why, endpoint_failed=error.code not in REFUSED_REQUEST, attempts=1)


def connection_problem(error: Exception) -> Problem:
    cause = getattr(error, "reason", error)  # urllib wraps the real error in a URLError
    if isinstance(cause, ssl.SSLCertVerificationError):
        why = "the endpoint's certificate could not be verified (see Certificate errors in README.md)"
        return Problem(why, endpoint_failed=True, attempts=1)  # it would fail the same way again
    timed_out = isinstance(cause, TimeoutError)
    why = "the endpoint did not answer in time" if timed_out else "the endpoint could not be reached"
    return Problem(why, endpoint_failed=True)


def send_request(settings: Settings, payload: dict) -> bytes:
    headers = {"Content-Type": "application/json", "User-Agent": "brasswork"}
    if settings.api_key:
        headers["Authorization"] = f"Bearer {settings.api_key}"
    request = urllib.request.Request(
        f"{settings.base_url}/chat/completions", json.dumps(payload).encode("ascii"), headers
    )
    # urlopen's timeout covers each wait for more data, so a slow trickle needs its own limit.
    deadline = time.monotonic() + settings.timeout
    body = bytearray()
    with urllib.request.urlopen(request, timeout=settings.timeout) as response:
        while len(body) <= LARGEST_REPLY and (chunk := response.read1(65536)):
            body += chunk
            if time.monotonic() > deadline:
                raise TimeoutError
    return bytes(body)


def asked_wait(error: urllib.error.HTTPError) -> float | None:
    """The seconds the endpoint's Retry-After header asks for, within reason, if it gives any."""
    try:
        seconds = float(error.headers.get("Retry-After", ""))
    except ValueError:
        return None
    return min(max(seconds, 0.0), LONGEST_WAIT) if math.isfinite(seconds) else None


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
    for _ in range(BRACES_TRIED):  # a limit, because each failed try on a long reply is slow
        if start < 0:
            break
        try:
            value, end = json.JSONDecoder().raw_decode(content, start)
        except (ValueError, RecursionError):
            end = start + 1
        else:
            if isinstance(value.get("summary"), str) or isinstance(value.get("tags"), list):
                return value
        start = content.find("{", end)
    raise UnreadableReply
