"""Checks of a condition summary before it is shown to users (Vision & Scope, BL-8).

The system describes conditions and points to records; it must not diagnose
plant diseases or advise treatments, because that is the decision of a
qualified agronomist (AS-6). Summary text partly comes from names entered by
users (rules, plots), so even a template-built summary is checked.
"""

import re
from collections.abc import Iterable

# References look like E-12 (event), T-7 (task) or I-3 (inspection).
REF_PATTERN = re.compile(r"^(?P<kind>[ETI])-(?P<id>\d+)$")

# Regular expressions matched case-insensitively from the start of a word; a stem covers
# the word forms ("обприск" — обприскування, обприскати), endings are listed where a bare
# stem would also match harmless words ("доз" in "дозвіл").
FORBIDDEN_TERMS: dict[str, tuple[str, ...]] = {
    "uk": (
        "мілд",
        "оїдіум",
        "борошнист",
        "гниль",
        "антракноз",
        "хвороб",
        "діагноз",
        "фунгіцид",
        "пестицид",
        "інсектицид",
        "препарат",
        r"діюч\w* речовин",
        "обприск",
        "обробк",
        r"доз(а|и|у|ою|і|ування)\b",
        "мідний купорос",
        "бордоськ",
    ),
    "en": (
        "mildew",
        "oidium",
        "botrytis",
        r"rot\b",
        "anthracnose",
        "disease",
        "diagnos",
        "fungicide",
        "pesticide",
        "insecticide",
        "active ingredient",
        "spray",
        "treatment",
        r"dos(e|es|age)\b",
        "copper sulfate",
        "bordeaux",
    ),
}

_WORD_START = r"(?<![\w])"


def _patterns() -> list[tuple[str, re.Pattern[str]]]:
    # Matching from a word start avoids false alarms such as "rot" inside "carrot".
    return [
        (term, re.compile(_WORD_START + term, re.IGNORECASE))
        for terms in FORBIDDEN_TERMS.values()
        for term in terms
    ]


FORBIDDEN_PATTERNS = _patterns()


def forbidden_terms_in(text: str) -> list[str]:
    """Forbidden terms found in the text, in both languages regardless of the summary locale."""
    return [term for term, pattern in FORBIDDEN_PATTERNS if pattern.search(text)]


def parse_ref(ref: str) -> tuple[str, int] | None:
    """Split ``E-12`` into ``("E", 12)``; ``None`` for anything else."""
    match = REF_PATTERN.match(ref)
    return (match["kind"], int(match["id"])) if match else None


def summary_issues(
    texts_with_refs: Iterable[tuple[str, list[str]]], existing_refs: set[str]
) -> list[str]:
    """Problems that make a summary unusable: unknown references and forbidden terms."""
    issues = []
    for text, refs in texts_with_refs:
        issues += [f"unknown reference {ref}" for ref in refs if ref not in existing_refs]
        issues += [f"forbidden term '{term}'" for term in forbidden_terms_in(text)]
    return issues
