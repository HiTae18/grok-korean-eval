import pytest

from grok_korean_eval.schema import Item
from grok_korean_eval.scoring import parse_answer, score


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("A", "A"),
        (" b \n", "B"),
        ("(C)", "C"),
        ("**B**", "B"),
        ("A.", "A"),
        ("Ｂ", "B"),
        ("정답: C", "C"),
        ("답은 B입니다.", "B"),
        ("The answer is A.", "A"),
        ("", "unparsed"),
        ("D", "unparsed"),
        ("A 또는 B", "unparsed"),
        ("정답은 A가 아닙니다", "unparsed"),
        ("A는 틀리고 B가 맞습니다", "unparsed"),
        ("A cat", "unparsed"),
        ("잘 모르겠습니다.", "unparsed"),
    ],
)
def test_parse_answer(text, expected):
    assert parse_answer(text) == expected


@pytest.fixture
def items(make_item):
    hold = {"pair_type": "hold"}
    return [
        Item(**row)
        for row in [
            make_item("f1-a", "f1", answer="A"),
            make_item("f1-b", "f1", answer="B"),
            make_item("f2-a", "f2", answer="B"),
            make_item("f2-b", "f2", answer="C"),
            make_item("h1-a", "h1", answer="C", **hold),
            make_item("h1-b", "h1", answer="C", **hold),
        ]
    ]


def fractions(result):
    return {
        name: (rate["numerator"], rate["denominator"])
        for name, rate in result.metrics.model_dump().items()
    }


def test_each_metric_has_its_own_denominator(items):
    result = score(
        items,
        {
            "f1-a": "A",
            "f1-b": "B",
            "f2-a": "B",
            "f2-b": "A",  # wrong
            "h1-a": "모름",  # unparsed
            "h1-b": None,  # no response
        },
    )
    assert fractions(result) == {
        "response_rate": (5, 6),
        "valid_answer_rate": (4, 5),
        "accuracy": (3, 4),
        "overall_success_rate": (3, 6),
        "pair_pass_rate": (1, 3),
        "flip_pair_pass_rate": (1, 2),
        "hold_pair_pass_rate": (0, 1),
    }
    assert str(result.metrics.accuracy) == "75.0% (3/4)"


def test_always_a_never_passes_a_flip_pair(items):
    result = score(items, {i.id: "A" for i in items})
    assert result.metrics.flip_pair_pass_rate.numerator == 0


def test_zero_denominator_is_na_not_zero(items):
    result = score(items[:2], {"f1-a": None, "f1-b": "  "})
    metrics = result.metrics
    assert metrics.response_rate.value == 0
    for rate in (
        metrics.valid_answer_rate,
        metrics.accuracy,
        metrics.hold_pair_pass_rate,
    ):
        assert rate.value is None
        assert str(rate) == "N/A (0/0)"


def test_incomplete_or_unknown_responses_are_rejected(items):
    with pytest.raises(ValueError, match="f1-b"):
        score(items[:2], {"f1-a": "A"})
    with pytest.raises(ValueError, match="zzz"):
        score(items[:1], {"f1-a": "A", "zzz": "A"})
