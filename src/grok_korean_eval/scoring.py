"""Pure scoring functions: no I/O. Definitions: docs/methodology.md."""

import re
import unicodedata
from collections.abc import Mapping, Sequence
from typing import Literal

from pydantic import BaseModel, computed_field

from .schema import CATEGORIES, Category, Item, Letter, PairType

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


class CategoryMetrics(BaseModel):
    overall_success_rate: Rate
    pair_pass_rate: Rate


class RateChange(BaseModel):
    before: Rate
    after: Rate

    def __str__(self) -> str:
        """Change in the count and in percentage points, never in relative %."""
        if self.before.value is None or self.after.value is None:
            return "N/A"
        count = self.after.numerator - self.before.numerator
        points = (self.after.value - self.before.value) * 100
        return f"{count:+d} ({points:+.1f} pp)" if count else "0 (0.0 pp)"


class GroupChange(BaseModel):
    pairs: RateChange
    items: RateChange


class Comparison(BaseModel):
    groups: dict[str, GroupChange]  # all, flip, hold, then each category
    pass_to_fail: list[str]  # pair ids, in dataset order
    fail_to_pass: list[str]


class Score(BaseModel):
    metrics: Metrics
    categories: dict[Category, CategoryMetrics]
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


def _success_rate(scored: Sequence[ItemScore]) -> Rate:
    correct = sum(s.outcome == "correct" for s in scored)
    return Rate(numerator=correct, denominator=len(scored))


def failed_pairs(scored: Sequence[ItemScore]) -> list[list[ItemScore]]:
    """The members of each pair that did not pass, in dataset order."""
    pairs: dict[str, list[ItemScore]] = {}
    for s in scored:
        pairs.setdefault(s.pair_id, []).append(s)
    return [
        members
        for members in pairs.values()
        if any(m.outcome != "correct" for m in members)
    ]


def _pair_rate(scored: Sequence[ItemScore]) -> Rate:
    total = len({s.pair_id for s in scored})
    return Rate(numerator=total - len(failed_pairs(scored)), denominator=total)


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

    by_category: dict[Category, list[ItemScore]] = {c: [] for c in CATEGORIES}
    for item, s in zip(items, scored):
        by_category[item.category].append(s)

    return Score(
        metrics=Metrics(
            response_rate=Rate(numerator=responded, denominator=total),
            valid_answer_rate=Rate(numerator=valid, denominator=responded),
            accuracy=Rate(numerator=correct, denominator=valid),
            overall_success_rate=_success_rate(scored),
            pair_pass_rate=_pair_rate(scored),
            flip_pair_pass_rate=_pair_rate([s for s in scored if s.pair_type == "flip"]),
            hold_pair_pass_rate=_pair_rate([s for s in scored if s.pair_type == "hold"]),
        ),
        categories={
            category: CategoryMetrics(
                overall_success_rate=_success_rate(members),
                pair_pass_rate=_pair_rate(members),
            )
            for category, members in by_category.items()
        },
        items=scored,
    )


def _group_metrics(result: Score) -> dict[str, CategoryMetrics]:
    groups = {
        "all": result.items,
        "flip": [s for s in result.items if s.pair_type == "flip"],
        "hold": [s for s in result.items if s.pair_type == "hold"],
    }
    return {
        name: CategoryMetrics(
            overall_success_rate=_success_rate(members),
            pair_pass_rate=_pair_rate(members),
        )
        for name, members in groups.items()
    } | dict(result.categories)


def compare(before: Score, after: Score) -> Comparison:
    """Compare two scores of the same dataset."""
    if [s.item_id for s in before.items] != [s.item_id for s in after.items]:
        raise ValueError("the two scores do not cover the same items")
    old, new = _group_metrics(before), _group_metrics(after)
    old_failed, new_failed = (
        [members[0].pair_id for members in failed_pairs(result.items)]
        for result in (before, after)
    )
    return Comparison(
        groups={
            name: GroupChange(
                pairs=RateChange(
                    before=old[name].pair_pass_rate, after=new[name].pair_pass_rate
                ),
                items=RateChange(
                    before=old[name].overall_success_rate,
                    after=new[name].overall_success_rate,
                ),
            )
            for name in old
        },
        pass_to_fail=[p for p in new_failed if p not in old_failed],
        fail_to_pass=[p for p in old_failed if p not in new_failed],
    )
