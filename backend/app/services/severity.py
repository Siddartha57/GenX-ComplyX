"""Severity rubric, enforced in code on top of the AI's suggestion.

| Severity | Rule                                                                               |
|----------|------------------------------------------------------------------------------------|
| critical | gap AND (due within 30 days / overdue OR regulatory reporting/notification duty)   |
| high     | gap otherwise                                                                      |
| medium   | partial coverage                                                                   |
| low      | covered (only documentation / reference updates)                                   |

The AI may rate a finding *higher* than the rubric floor (e.g. a partial gap it judges high
risk), but never lower; covered findings are always low and partial at most high.
"""
import re
from datetime import date

from ..models import Coverage, Severity

URGENT_DAYS = 30
_ORDER = [Severity.low, Severity.medium, Severity.high, Severity.critical]
_REPORTING = re.compile(
    r"\b(report|intimat|notif|submit|furnish|inform)\w*\b.{0,120}?"
    r"\b(Reserve Bank|RBI|SEBI|IRDAI|regulator|Data Protection Board|the Board|authority)\b",
    re.I | re.S,
)


def is_reporting_obligation(text: str) -> bool:
    return bool(_REPORTING.search(text))


def apply_rubric(coverage: Coverage, ai_severity: Severity, due: date | None,
                 obligation_text: str, today: date) -> tuple[Severity, str]:
    """-> (final severity, explanation of any change made to the AI's rating)"""
    if coverage == Coverage.covered:
        floor, cap = Severity.low, Severity.low
        reason = "covered obligations are rated Low"
    elif coverage == Coverage.partial:
        floor, cap = Severity.medium, Severity.high
        reason = "partial coverage is rated Medium to High"
    else:
        urgent = due is not None and (due - today).days <= URGENT_DAYS
        reporting = is_reporting_obligation(obligation_text)
        if urgent or reporting:
            floor = cap = Severity.critical
            why = []
            if urgent:
                days = (due - today).days
                why.append("deadline already passed" if days < 0 else f"due in {days} days")
            if reporting:
                why.append("regulatory reporting obligation")
            reason = "gap with " + " and ".join(why)
        else:
            floor, cap = Severity.high, Severity.critical
            reason = "gaps are rated at least High"

    rank = min(max(_ORDER.index(ai_severity), _ORDER.index(floor)), _ORDER.index(cap))
    final = _ORDER[rank]
    note = "" if final == ai_severity else \
        f"Severity changed from {ai_severity.value} to {final.value} by rubric: {reason}"
    return final, note
