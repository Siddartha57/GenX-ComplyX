"""Citation verifier: a cited quote must really appear in the cited clause.

This is plain code, not AI: it is the guard that stops hallucinated citations from
reaching the compliance officer looking trustworthy.
"""
import re
import unicodedata
from dataclasses import dataclass

from ..models import Clause

MIN_QUOTE_CHARS = 12
UNVERIFIED_CONFIDENCE_CAP = 0.5

_PUNCT_MAP = str.maketrans({
    "‘": "'", "’": "'", "“": '"', "”": '"',
    "–": "-", "—": "-", "−": "-", " ": " ",
})


def normalise(text: str) -> str:
    """Case-, whitespace- and typographic-quote-insensitive form used for matching."""
    text = unicodedata.normalize("NFKC", text).translate(_PUNCT_MAP)
    return re.sub(r"\s+", " ", text).strip().casefold()


@dataclass
class CitationCheck:
    clause: Clause | None      # clause the quote actually belongs to (None if not found anywhere)
    verified: bool
    corrected_from: str = ""   # the AI's clause_ref, when the quote was found in a different clause

    @property
    def note(self) -> str:
        if not self.verified:
            return (f"Citation could not be verified: quote not found in the circular - "
                    f"confidence capped at {UNVERIFIED_CONFIDENCE_CAP}")
        if self.corrected_from:
            return f"Clause reference corrected from {self.corrected_from} to {self.clause.clause_ref}"
        return ""


def verify(clause_ref: str, quote: str, clauses: list[Clause]) -> CitationCheck:
    by_ref = {c.clause_ref: c for c in clauses}
    q = normalise(quote)
    if len(q) < MIN_QUOTE_CHARS:
        return CitationCheck(by_ref.get(clause_ref), False)

    cited = by_ref.get(clause_ref)
    if cited and q in normalise(cited.text):
        return CitationCheck(cited, True)

    # The quote is real but the AI pointed at the wrong clause -> re-point it.
    for c in clauses:
        if q in normalise(c.text):
            return CitationCheck(c, True, corrected_from=clause_ref)

    return CitationCheck(cited, False)


def capped_confidence(confidence: float, verified: bool) -> float:
    c = min(max(float(confidence), 0.0), 1.0)
    return c if verified else min(c, UNVERIFIED_CONFIDENCE_CAP)
