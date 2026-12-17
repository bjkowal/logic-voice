"""Normalize recognizer text. Number words become digits. No I/O."""

from __future__ import annotations

import re

_WORD_ONES: tuple[str, ...] = (
    "zero",
    "one",
    "two",
    "three",
    "four",
    "five",
    "six",
    "seven",
    "eight",
    "nine",
    "ten",
    "eleven",
    "twelve",
    "thirteen",
    "fourteen",
    "fifteen",
    "sixteen",
    "seventeen",
    "eighteen",
    "nineteen",
)
_WORD_TENS: tuple[str, ...] = (
    "",
    "",
    "twenty",
    "thirty",
    "forty",
    "fifty",
    "sixty",
    "seventy",
    "eighty",
    "ninety",
)
_UNDER_20 = {word: index for index, word in enumerate(_WORD_ONES)}
_TENS = {word: index * 10 for index, word in enumerate(_WORD_TENS) if word}
_TOKEN_RE = re.compile(r"[^a-z0-9\[\]]+")


def normalize_transcript(text: str) -> str:
    """Lowercase, strip punctuation, and turn number words into digits."""
    cleaned = _TOKEN_RE.sub(" ", text.lower().replace("'", ""))
    return replace_number_words(" ".join(cleaned.split()))


def replace_number_words(text: str) -> str:
    tokens = text.split()
    output: list[str] = []
    index = 0
    while index < len(tokens):
        consumed, value = _parse_number(tokens, index)
        if consumed:
            output.append(str(value))
            index += consumed
        else:
            output.append(tokens[index])
            index += 1
    return " ".join(output)


def number_to_words(number: int) -> str:
    if number < 0 or number > 999:
        raise ValueError("number must be from 0 to 999")
    if number < 20:
        return _WORD_ONES[number]
    if number < 100:
        tens, ones = divmod(number, 10)
        word = _WORD_TENS[tens]
        return word if ones == 0 else f"{word} {_WORD_ONES[ones]}"
    hundreds, rest = divmod(number, 100)
    head = f"{_WORD_ONES[hundreds]} hundred"
    return head if rest == 0 else f"{head} {number_to_words(rest)}"


def _read_under_hundred(tokens: list[str], index: int) -> tuple[int, int | None]:
    if index >= len(tokens):
        return index, None
    token = tokens[index]
    if token in _TENS:
        value = _TENS[token]
        index += 1
        if index < len(tokens) and tokens[index] in _UNDER_20 and _UNDER_20[tokens[index]] < 10:
            value += _UNDER_20[tokens[index]]
            index += 1
        return index, value
    if token in _UNDER_20:
        return index + 1, _UNDER_20[token]
    return index, None


def _parse_number(tokens: list[str], start: int) -> tuple[int, int]:
    """Return (tokens_consumed, value). A consumed count of 0 means 'not a number'."""
    if start >= len(tokens):
        return 0, 0
    token = tokens[start]
    if (
        token in _UNDER_20
        and _UNDER_20[token] < 10
        and start + 1 < len(tokens)
        and tokens[start + 1] == "hundred"
    ):
        total = _UNDER_20[token] * 100
        index = start + 2
        if index < len(tokens) and tokens[index] == "and":
            end, value = _read_under_hundred(tokens, index + 1)
            if value is not None:
                return end - start, total + value
            return index - start, total
        end, value = _read_under_hundred(tokens, index)
        if value is None:
            return index - start, total
        return end - start, total + value
    end, value = _read_under_hundred(tokens, start)
    if value is None:
        return 0, 0
    return end - start, value
