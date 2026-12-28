"""Quality regression checks on the real data/dataset.jsonl."""

import json
from collections import Counter, defaultdict
from fractions import Fraction

import pytest
from conftest import SEED

from grok_korean_eval.schema import CATEGORIES, LETTERS, Item

MAX_LENGTH_ONLY_ACCURACY = Fraction(38, 100)


@pytest.fixture(scope="module")
def items():
    # Not splitlines(): that also splits on U+2028, which JSON strings may hold.
    lines = SEED.read_text(encoding="utf-8").split("\n")
    return [Item.model_validate(json.loads(line)) for line in lines if line.strip()]


def group_pairs(items):
    pairs = defaultdict(list)
    for item in items:
        pairs[item.pair_id].append(item)
    return pairs


def drafts(items):
    return [i for i in items if i.review_status == "draft"]


def pair_range(items, first, last):
    return [i for i in items if first <= int(i.pair_id.rsplit("-", 1)[1]) <= last]


def length_only_hits(items, pick):
    """Expected hits from always picking the min/max length, ties at random."""
    hits = Fraction(0)
    for item in items:
        lengths = {letter: len(getattr(item.choices, letter)) for letter in LETTERS}
        target = pick(lengths.values())
        tied = [letter for letter in LETTERS if lengths[letter] == target]
        if item.answer in tied:
            hits += Fraction(1, len(tied))
    return hits


def test_item_ids_are_unique(items):
    repeated = {i: n for i, n in Counter(i.id for i in items).items() if n > 1}
    assert not repeated


def test_each_pair_has_exactly_one_a_and_one_b(items):
    wrong = {
        pair_id: [i.id for i in members]
        for pair_id, members in group_pairs(items).items()
        if sorted(i.id for i in members) != [f"{pair_id}-a", f"{pair_id}-b"]
    }
    assert not wrong


def test_flip_pairs_change_answer_and_hold_pairs_keep_it(items):
    wrong = []
    for pair_id, members in group_pairs(items).items():
        types = {i.pair_type for i in members}
        letters = {i.answer for i in members}
        texts = {i.answer_text for i in members}
        expected = 2 if types == {"flip"} else 1
        if len(types) != 1 or len(letters) != expected or len(texts) != expected:
            wrong.append((pair_id, types, letters, texts))
    assert not wrong


def test_each_category_has_42_items(items):
    assert Counter(i.category for i in items) == dict.fromkeys(CATEGORIES, 42)


def test_dataset_is_36_reviewed_and_216_draft(items):
    assert Counter(i.review_status for i in items) == {"reviewed": 36, "draft": 216}


def test_draft_answers_are_72_per_letter(items):
    assert Counter(i.answer for i in drafts(items)) == dict.fromkeys(LETTERS, 72)


@pytest.mark.parametrize("pick", [min, max], ids=["shortest", "longest"])
@pytest.mark.parametrize(
    ("first", "last", "size"),
    [(4, 12, 108), (13, 21, 108), (4, 21, 216)],
    ids=["first_batch", "second_batch", "all_drafts"],
)
def test_choice_length_does_not_give_away_the_answer(items, first, last, size, pick):
    group = pair_range(drafts(items), first, last)
    # Also keeps the check from passing on an empty or partial group.
    assert len(group) == size
    hits = length_only_hits(group, pick)
    rate = hits / size
    assert rate <= MAX_LENGTH_ONLY_ACCURACY, (
        f"{float(hits):.2f}/{size} = {float(rate):.1%}"
    )
