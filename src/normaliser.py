import re

SPOKEN_DIGITS = {
    "zero": "0", "oh": "0",
    "one": "1", "two": "2", "three": "3", "four": "4",
    "five": "5", "six": "6", "seven": "7", "eight": "8", "nine": "9",
}

_SPOKEN_PATTERN = re.compile(
    r"\b(" + "|".join(SPOKEN_DIGITS.keys()) + r")\b",
    re.IGNORECASE,
)


def normalise_text(text: str) -> str:
    """Preserves original case, collapses whitespace, and converts spoken digits to numerals."""
    cleaned = _SPOKEN_PATTERN.sub(lambda m: SPOKEN_DIGITS[m.group(1).lower()], text)
    cleaned = re.sub(r"\s+", " ", cleaned).strip()
    return cleaned


def collapse_alnum_runs(text: str) -> str:
    """
    Collapses spaced/hyphenated single characters (e.g., 'A B C D E 1 2 3 4 F' -> 'ABCDE1234F'
    or '4532-0151-1283-0366' -> '4532015112830366') so obfuscated PII cannot bypass regex.
    """
    norm = normalise_text(text)
    # Join sequences of single letters/digits separated by spaces, dashes, or dots
    collapsed = re.sub(r"(?<=\b[A-Za-z0-9])[\s\-\.]+(?=[A-Za-z0-9]\b)", "", norm)
    # Also join 4-digit/grouped numeric blocks separated by spaces or hyphens
    collapsed = re.sub(r"(?<=\d)[\s\-]+(?=\d)", "", collapsed)
    return collapsed