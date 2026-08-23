"""Thin wrapper around the Claude API."""

import json
import os

from anthropic import Anthropic
from dotenv import load_dotenv

load_dotenv()

PROVIDER = "anthropic"
MODEL = os.getenv("CLAUDE_MODEL", "claude-haiku-4-5")

# Writing a personality is a small, high-volume job — a dozen calls per session,
# each one a short character sketch. Same model by default; the split stays so a
# bigger deliberation model can be dropped in without touching the callers.
FAST_MODEL = os.getenv("CLAUDE_FAST_MODEL", MODEL)

# Every call here returns one small JSON object — a persona, a pitch, a turn, a
# vote. Nothing legitimately runs long, and a cap keeps a runaway reply cheap.
MAX_TOKENS = 4096

# Claude has no JSON mode to switch on, so the instruction rides on the system
# prompt and `_parse_json` cleans up the occasional fence or preamble.
JSON_RULE = "\n\nReply with a single JSON object and nothing else — no prose, no markdown fences."

_client = None


def configured() -> bool:
    return bool(os.getenv("ANTHROPIC_API_KEY"))


def client():
    global _client
    if _client is None:
        key = os.environ.get("ANTHROPIC_API_KEY")
        if not key:
            raise RuntimeError("ANTHROPIC_API_KEY is not set — grab one from console.anthropic.com")
        # A session is a dozen calls in tight sequence, so 429s are routine
        # rather than exceptional. The SDK backs off and retries them itself;
        # it just needs more headroom than the default two attempts.
        _client = Anthropic(api_key=key, max_retries=5)
    return _client


def complete_json(
    system: str,
    user: str,
    *,
    seed: int | None = None,
    temperature: float = 1.0,
    model: str = MODEL,
) -> dict:
    """One-shot completion that comes back as a JSON object.

    `seed` and `temperature` are accepted and ignored — neither exists on this
    API. Callers keep passing them because the thing that actually has to be
    reproducible, trait sampling, is seeded locally, and because a caller that
    wants a colder answer should be free to say so if a provider ever offers it
    again.
    """
    resp = client().messages.create(
        model=model,
        max_tokens=MAX_TOKENS,
        system=system + JSON_RULE,
        messages=[{"role": "user", "content": user}],
    )
    text = "".join(block.text for block in resp.content if block.type == "text")
    return _as_object(_parse_json(text))


def _parse_json(text: str) -> object:
    """Extract an object if a provider surrounds its JSON with prose/fences."""
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        start, end = text.find("{"), text.rfind("}")
        if start < 0 or end < start:
            raise
        return json.loads(text[start:end + 1])


def _as_object(data: object) -> dict:
    """Valid JSON is not the same as a top-level object.

    The model occasionally wraps a single result in an array, or in a
    one-key envelope it invented ({"panellists": [...]}), so unwrap those
    cases rather than letting callers trip over them.
    """
    if isinstance(data, list) and data and isinstance(data[0], dict):
        return _as_object(data[0])
    if isinstance(data, dict) and len(data) == 1:
        inner = next(iter(data.values()))
        if isinstance(inner, dict) or (isinstance(inner, list) and inner):
            return _as_object(inner)
    if not isinstance(data, dict):
        raise ValueError(f"expected a JSON object, got {type(data).__name__}: {data!r:.200}")
    return data
