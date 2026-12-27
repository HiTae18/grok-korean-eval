import json
from collections import Counter
from typing import get_args

import pytest
from conftest import SEED
from typer.testing import CliRunner

from grok_korean_eval.cli import app
from grok_korean_eval.schema import Category
from grok_korean_eval.validation import validate_file, validate_text


def rules(result):
    return {(v.where, v.rule) for v in result.violations}


@pytest.fixture
def pair(make_item):
    return [make_item("p1-a"), make_item("p1-b", answer="B")]


def test_dataset_has_36_reviewed_and_216_draft_items():
    result = validate_file(SEED)
    assert result.ok, result.violations
    statuses = Counter(i.review_status for i in result.items)
    assert statuses == {"reviewed": 36, "draft": 216}
    # Items are counted, so each pair adds 2.
    assert Counter(
        (i.category, i.review_status, i.pair_type) for i in result.items
    ) == {
        (category, status, pair_type): 2 * pairs
        for category in get_args(Category)
        for status, pair_type, pairs in (
            ("reviewed", "flip", 2),
            ("reviewed", "hold", 1),
            ("draft", "flip", 12),
            ("draft", "hold", 6),
        )
    }


def test_pair_members_share_the_same_choices():
    choices = {}
    for item in validate_file(SEED).items:
        assert choices.setdefault(item.pair_id, item.choices) == item.choices


def test_valid_pair(pair, jsonl):
    assert validate_text(jsonl(pair)).ok


@pytest.mark.parametrize(
    "change",
    [
        {"category": "grammar"},
        {"pair_type": "swap"},
        {"answer": "D"},
        {"choices": {"A": "가", "B": "나"}},
        {"choices": {"A": "가", "B": "가", "C": "다"}},
        {"review_status": "done"},
        {"prompt_ko": " "},
        {"extra": 1},
    ],
)
def test_schema_violation_names_only_the_bad_item(pair, jsonl, change):
    pair[1] |= change
    assert rules(validate_text(jsonl(pair))) == {("p1-b", "schema")}


@pytest.mark.parametrize("field", ["rationale_ko", "rationale_en"])
@pytest.mark.parametrize("blank", [True, False])
def test_missing_rationale(pair, jsonl, field, blank):
    if blank:
        pair[0][field] = "  "
    else:
        del pair[0][field]
    assert rules(validate_text(jsonl(pair))) == {("p1-a", "rationale")}


def test_pair_needs_exactly_two(pair, make_item, jsonl):
    assert rules(validate_text(jsonl(pair[:1]))) == {("p1-a", "pair")}
    pair.append(make_item("p1-c", answer="C"))
    assert rules(validate_text(jsonl(pair))) == {("p1-a, p1-b, p1-c", "pair")}


def test_duplicate_id(pair, jsonl):
    pair[1]["id"] = "p1-a"
    assert ("p1-a", "duplicate_id") in rules(validate_text(jsonl(pair)))


def test_flip_must_change_the_answer(pair, jsonl):
    pair[1]["answer"] = "A"
    assert rules(validate_text(jsonl(pair))) == {("p1-a, p1-b", "pair")}


def test_hold_compares_choice_text_not_letter(pair, jsonl):
    for row in pair:
        row["pair_type"] = "hold"
    assert rules(validate_text(jsonl(pair))) == {("p1-a, p1-b", "pair")}
    pair[1]["choices"] = {"A": "나", "B": "가", "C": "다"}
    assert validate_text(jsonl(pair)).ok


@pytest.mark.parametrize(
    ("pair_type", "second"),
    [
        # Different letters, same text.
        ("flip", {"answer": "B", "choices": {"A": "나", "B": "가", "C": "다"}}),
        # Same letter, different text.
        ("hold", {"answer": "A", "choices": {"A": "나", "B": "가", "C": "다"}}),
    ],
)
def test_pair_check_follows_choice_text_and_names_the_pair(
    make_item, jsonl, tmp_path, pair_type, second
):
    rows = [
        make_item("first", "pair-x", pair_type=pair_type),
        make_item("second", "pair-x", pair_type=pair_type, **second),
    ]
    result = validate_text(jsonl(rows))
    assert rules(result) == {("first, second", "pair")}
    assert "pair-x" in result.violations[0].message

    path = tmp_path / "bad.jsonl"
    path.write_text(jsonl(rows), encoding="utf-8")
    cli = CliRunner().invoke(app, ["validate", str(path)])
    assert cli.exit_code == 1
    assert "pair-x" in cli.output


@pytest.mark.parametrize(
    "change",
    [{"category": "honorifics"}, {"pair_type": "hold"}, {"prompt_ko": "질문 p1-a"}],
)
def test_pair_members_must_agree(pair, jsonl, change):
    pair[1] |= change
    assert rules(validate_text(jsonl(pair))) == {("p1-a, p1-b", "pair")}


def _pairs(make_item, answers):
    return [
        make_item(f"p{i}-{side}", f"p{i}", answer=letter)
        for i, two in enumerate(answers)
        for side, letter in zip("ab", two)
    ]


def test_balance_is_enforced_from_twelve_items(make_item, jsonl):
    assert validate_text(jsonl(_pairs(make_item, ["AB"] * 5))).ok
    skewed = validate_text(jsonl(_pairs(make_item, ["AB"] * 6)))
    assert rules(skewed) == {("dataset", "answer_distribution")}
    assert validate_text(jsonl(_pairs(make_item, ["AB", "BC", "CA"] * 2))).ok


def test_bad_json_and_empty():
    assert rules(validate_text("{oops")) == {("line 1", "json")}
    assert rules(validate_text("[]")) == {("line 1", "json")}
    assert rules(validate_text("\n")) == {("file", "empty")}


def test_file_encoding_and_hash(tmp_path, pair, jsonl):
    text = jsonl(pair)
    lf, crlf, cp949 = (tmp_path / n for n in ("lf", "crlf", "cp949"))
    lf.write_bytes(text.encode("utf-8"))
    crlf.write_bytes(text.replace("\n", "\r\n").encode("utf-8"))
    cp949.write_bytes(text.encode("cp949"))
    assert validate_file(crlf).ok
    assert validate_file(lf).sha256 == validate_file(crlf).sha256
    assert rules(validate_file(cp949)) == {("file", "encoding")}


def test_cli_exit_codes(tmp_path, pair):
    runner = CliRunner()
    assert runner.invoke(app, ["validate", str(SEED)]).exit_code == 0
    bad = tmp_path / "bad.jsonl"
    bad.write_text(json.dumps(pair[0], ensure_ascii=False), encoding="utf-8")
    result = runner.invoke(app, ["validate", str(bad)])
    assert result.exit_code == 1
    assert "p1-a" in result.output
