"""An uploaded PDF, turned into something the panel can argue over.

The only module that touches PDF bytes. Everything downstream — the
orchestrator, the persona writer, the mock driver — sees a `Brief`: plain text
plus enough provenance to name it out loud. Nothing else in the codebase has to
learn what a page is.

The text rides back and forth through the browser rather than living in a
server-side cache, the same way `cast` already does: this is a single-user local
app, and a cache would need a lifetime, an eviction policy, and an id nobody
asked for. `MAX_CHARS` is therefore enforced on the way in *and* on the model,
so a hand-rolled POST can't push an unbounded prompt through.
"""

import io
import re

from pydantic import BaseModel, Field

# A brief is a brief. Ten megabytes is already a scanned monster, and the text
# cap below is what actually decides the bill.
MAX_BYTES = 10 * 1024 * 1024
MAX_PAGES = 60

# The brief sits in *every* agent's context on *every* turn — that is what makes
# them argue over the document rather than a summary of it — so this number is
# multiplied by the turn cap on the invoice. 10k characters is roughly four
# dense pages and about 2.5k tokens a turn. Raise it knowing what it costs.
MAX_CHARS = 10_000

# Casting is a separate, shorter job: eight sequential calls that only need to
# know what the document is about, not what it says on page nine.
EXCERPT_CHARS = 1_500

_BLANK_LINES = re.compile(r"\n{3,}")
_TRAILING_SPACE = re.compile(r"[ \t]+$", re.MULTILINE)
# pypdf faithfully reproduces the soft hyphen a PDF used to break a word across
# lines. Left in, agents quote "infrastruc- ture" back at each other.
_HYPHEN_BREAK = re.compile(r"(\w)-\n(\w)")


class Brief(BaseModel):
    """A document the panel has been handed."""

    filename: str = Field(min_length=1, max_length=260)
    pages: int = Field(ge=0)          # pages we actually read
    total_pages: int = Field(ge=0)    # pages in the file
    text: str = Field(min_length=1, max_length=MAX_CHARS + 200)  # + the truncation marker
    truncated: bool = False


def read_pdf(data: bytes, filename: str) -> Brief:
    """Extract a brief from PDF bytes, or explain why we can't.

    Every failure here is a `ValueError` with a sentence a person can act on —
    the caller turns them into a 422. A PDF that fails to parse is an ordinary
    thing a user does, not a bug worth a stack trace.
    """
    import pypdf

    if not data:
        raise ValueError("that file is empty")
    if len(data) > MAX_BYTES:
        raise ValueError(f"that PDF is {len(data) // 1024 // 1024}MB — keep it under {MAX_BYTES // 1024 // 1024}MB")

    try:
        reader = pypdf.PdfReader(io.BytesIO(data))
    except Exception as exc:
        raise ValueError(f"that doesn't read as a PDF ({str(exc)[:120]})") from exc

    if reader.is_encrypted:
        # Plenty of PDFs are "encrypted" with an empty owner password purely to
        # set permissions; those open fine and are worth trying before refusing.
        try:
            opened = reader.decrypt("")
        except Exception:
            opened = 0
        if not opened:
            raise ValueError("that PDF is password-protected — unlock it and try again")

    total_pages = len(reader.pages)
    if not total_pages:
        raise ValueError("that PDF has no pages")

    chunks: list[str] = []
    read = 0
    for page in reader.pages[:MAX_PAGES]:
        read += 1
        try:
            chunks.append(page.extract_text() or "")
        except Exception:
            chunks.append("")  # one unreadable page shouldn't lose the other fifty
        if sum(len(c) for c in chunks) > MAX_CHARS:
            break  # no point extracting pages we are about to cut

    text = _tidy("\n\n".join(c for c in chunks if c.strip()))
    if not text:
        raise ValueError(
            "no selectable text in that PDF — it looks like a scan. "
            "Run it through OCR, or paste the text into the topic box."
        )

    truncated = len(text) > MAX_CHARS or read < total_pages
    if len(text) > MAX_CHARS:
        text = text[:MAX_CHARS].rstrip() + "\n\n[…the brief continues past this point.]"

    return Brief(
        filename=filename[:260],
        pages=read,
        total_pages=total_pages,
        text=text,
        truncated=truncated,
    )


def render(brief: Brief) -> str:
    """The block that goes into an agent's context, every turn.

    The instruction lives here rather than in `TURN_SYSTEM` so that a run
    without a brief carries no trace of the feature in its prompts.
    """
    return "\n".join([
        f'THE BRIEF ON THE TABLE — "{brief.filename}" ({_pages(brief)})',
        "Everyone in this room has read it. It is the document you are here to review, "
        "not background colour: argue about what it actually says. Quote or cite the "
        "specific line you are reacting to, test its claims and assumptions, and name "
        "what it gets wrong, leaves out, or assumes without evidence. Every proposal "
        "must answer this document rather than a general version of the topic. Where "
        "the brief and the topic pull apart, say so out loud instead of quietly "
        "picking one.",
        "",
        "--- begin brief ---",
        brief.text,
        "--- end brief ---",
    ])


def excerpt(brief: Brief) -> str:
    """The short version, for casting a panel that suits the document."""
    text = brief.text[:EXCERPT_CHARS].rstrip()
    if len(brief.text) > EXCERPT_CHARS:
        text += " […]"
    return f'From the brief they will be reviewing, "{brief.filename}":\n{text}'


def parse(payload: dict | None) -> Brief | None:
    """A brief that came back through the browser, or None.

    Invalid shapes raise `ValueError`; the caller maps that to a 422 the same
    way a bad cast is handled.
    """
    if not payload:
        return None
    try:
        return Brief(**payload)
    except Exception as exc:
        raise ValueError("that isn't a valid brief") from exc


def _pages(brief: Brief) -> str:
    if brief.pages < brief.total_pages:
        return f"first {brief.pages} of {brief.total_pages} pages"
    return "1 page" if brief.total_pages == 1 else f"{brief.total_pages} pages"


def _tidy(text: str) -> str:
    """Undo the artefacts of reading text out of a page layout."""
    text = text.replace("\r\n", "\n").replace("\r", "\n").replace("\xa0", " ")
    text = _HYPHEN_BREAK.sub(r"\1\2", text)
    text = _TRAILING_SPACE.sub("", text)
    return _BLANK_LINES.sub("\n\n", text).strip()
