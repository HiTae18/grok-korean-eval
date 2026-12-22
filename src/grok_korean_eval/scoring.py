"""Pure scoring functions: no I/O. Definitions: docs/methodology.md."""

import re
import unicodedata
from collections.abc import Mapping, Sequence
from typing import Literal

from pydantic import BaseModel, computed_field

from .schema import Item, Letter, PairType

UNPARSED = "unparsed"
Outcome = Literal["correct", "wrong", "unparsed", "no_response"]

_BARE = re.compile(r"[(\[]?([ABC])[)\]]?[.:]?", re.IGNORECASE)
_SENTENCE = re.compile(
    r"(?:최종\s*)?(?:정답|답|final answer|the answer|answer)\s*(?:은|는|is)?\s*:?\s*"
    r"[(\[]?([ABC])[)\]]?\s*(?:입니다|이다|이에요|예요)?\s*\.?",
    re.IGNORECASE,
)


def parse_answer(text: str) -> Letter | Literal["unparsed"]:
    """Accept a lone letter or a short 'the answer is X'; nothing is guessed."""
    cleaned = unicodedata.normalize("NFKC", text)
    cleaned = re.sub(r"[*`]", "", cleaned).strip()
    match = _BARE.fullmatch(cleaned) or _SENTENCE.fullmatch(cleaned)
    return match.group(1).upper() if match else UNPARSED  # type: ignore[return-value]


class Rate(BaseModel):
    numerator: int
    denominator: int

    @computed_field
    @property
    def value(self) -> float | None:
        return self.numerator / self.denominator if self.denominator else None

    def __str__(self) -> str:
        shown = "N/A" if self.value is None else f"{self.value:.1%}"
        return f"{shown} ({self.numerator}/{self.denominator})"


class ItemScore(BaseModel):
    item_id: str
    pair_id: str
    pair_type: PairType
    expected: Letter
    parsed: Letter | Literal["unparsed"] | None  # None: no response to parse
    outcome: Outcome


class Metrics(BaseModel):
    response_rate: Rate
    valid_answer_rate: Rate
    accuracy: Rate
    overall_success_rate: Rate
    pair_pass_rate: Rate
    flip_pair_pass_rate: Rate
    hold_pair_pass_rate: Rate


class Score(BaseModel):
    metrics: Metrics
    items: list[ItemScore]


def score_item(item: Item, response: str | None) -> ItemScore:
    parsed = None
    outcome: Outcome = "no_response"
    if response is not None and response.strip():
        parsed = parse_answer(response)
        if parsed == UNPARSED:
            outcome = "unparsed"
        else:
            outcome = "correct" if parsed == item.answer else "wrong"
    return ItemScore(
        item_id=item.id,
        pair_id=item.pair_id,
        pair_type=item.pair_type,
        expected=item.answer,
        parsed=parsed,
        outcome=outcome,
    )


def score(items: Sequence[Item], responses: Mapping[str, str | None]) -> Score:
    """Score a validated dataset. `responses` must cover exactly its item ids."""
    expected_ids = {item.id for item in items}
    if expected_ids != responses.keys():
        missing = sorted(expected_ids - responses.keys())
        unknown = sorted(responses.keys() - expected_ids)
        raise ValueError(f"responses do not match dataset: {missing=} {unknown=}")

    scored = [score_item(item, responses[item.id]) for item in items]
    total = len(scored)
    responded = sum(s.outcome != "no_response" for s in scored)
    valid = sum(s.outcome in ("correct", "wrong") for s in scored)
    correct = sum(s.outcome == "correct" for s in scored)

    pairs: dict[str, list[ItemScore]] = {}
    for s in scored:
        pairs.setdefault(s.pair_id, []).append(s)

    def pair_rate(pair_type: PairType | None = None) -> Rate:
        chosen = [
            members
            for members in pairs.values()
            if pair_type is None or members[0].pair_type == pair_type
        ]
        passed = sum(all(m.outcome == "correct" for m in members) for members in chosen)
        return Rate(numerator=passed, denominator=len(chosen))

    return Score(
        metrics=Metrics(
            response_rate=Rate(numerator=responded, denominator=total),
            valid_answer_rate=Rate(numerator=valid, denominator=responded),
            accuracy=Rate(numerator=correct, denominator=valid),
            overall_success_rate=Rate(numerator=correct, denominator=total),
            pair_pass_rate=pair_rate(),
            flip_pair_pass_rate=pair_rate("flip"),
            hold_pair_pass_rate=pair_rate("hold"),
        ),
        items=scored,
    )
