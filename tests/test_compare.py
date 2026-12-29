"""All raw files here are synthetic and exist only in tmp_path."""

import json

import pytest
from conftest import SEED
from typer.testing import CliRunner

from grok_korean_eval.cli import app
from grok_korean_eval.report import MOCK_BANNER, UNVERIFIED_BANNER
from grok_korean_eval.scoring import Rate, RateChange

runner = CliRunner()


def compare(before, after, *options):
    return runner.invoke(
        app, ["compare", str(before), str(after), "--dataset", str(SEED), *options]
    )


@pytest.fixture
def rows(tmp_path):
    """Every answer correct, so every pair passes."""
    out = tmp_path / "source"
    args = ["run", str(SEED), "--mock", "--mock-script", "correct", "--out", str(out)]
    assert runner.invoke(app, args).exit_code == 0
    text = (out / "raw.jsonl").read_text(encoding="utf-8")
    return [json.loads(line) for line in text.splitlines()]


@pytest.fixture
def write(tmp_path, jsonl):
    def _write(name, rows):
        path = tmp_path / name
        path.write_text(jsonl(rows), encoding="utf-8")
        return path

    return _write


def with_responses(rows, responses):
    assert responses.keys() <= {r["item_id"] for r in rows}
    return [
        r | {"response_text": responses.get(r["item_id"], r["response_text"])}
        for r in rows
    ]


def table(output, title):
    """Rows of the table whose first header cell starts with `title`."""
    body = output.partition(f"| {title}")[2].partition("\n\n")[0]
    cells = [line.strip("| ").split(" | ") for line in body.splitlines()[2:]]
    return {name: rest for name, *rest in cells}


def section(output, title):
    return output.partition(f"## {title} ")[2].partition("\n\n")[2].partition("\n\n")[0]


def test_same_file_has_no_change(rows, write):
    # A partly wrong file, so the zero is not only 100% against 100%.
    raw = write("a.jsonl", with_responses(rows, {"particles-001-a": None}))
    before = raw.read_bytes()
    result = compare(raw, raw)
    assert result.exit_code == 0, result.output
    pairs = table(result.output, "Passed / all pairs")
    items = table(result.output, "Correct / all items")
    assert pairs["all"] == ["99.2% (125/126)", "99.2% (125/126)", "0 (0.0 pp)"]
    assert items["all"] == ["99.6% (251/252)", "99.6% (251/252)", "0 (0.0 pp)"]
    assert len(pairs) == len(items) == 9
    for a, b, change in [*pairs.values(), *items.values()]:
        assert a == b and change == "0 (0.0 pp)"
    assert section(result.output, "Pass to fail").strip() == "None."
    assert section(result.output, "Fail to pass").strip() == "None."
    assert raw.read_bytes() == before


def test_changed_pairs_and_rates(rows, write):
    # -001 is a flip pair and -003 a hold pair in both categories.
    types = {
        item["pair_id"]: item["pair_type"]
        for item in map(json.loads, SEED.read_text(encoding="utf-8").splitlines())
    }
    assert types["particles-001"] == types["honorifics-001"] == "flip"
    assert types["particles-003"] == types["honorifics-003"] == "hold"
    a = write(
        "a.jsonl",
        with_responses(rows, {"honorifics-001-a": None, "honorifics-002-a": None}),
    )
    b = write(
        "b.jsonl",
        with_responses(
            rows,
            {
                "honorifics-002-b": None,  # fails in both runs
                "particles-001-a": "잘 모르겠습니다.",
                "particles-003-a": None,
                "particles-003-b": None,
            },
        ),
    )
    result = compare(a, b)
    assert result.exit_code == 0, result.output

    pairs = table(result.output, "Passed / all pairs")
    assert pairs["all"] == ["98.4% (124/126)", "97.6% (123/126)", "-1 (-0.8 pp)"]
    assert pairs["flip"] == ["97.6% (82/84)", "97.6% (82/84)", "0 (0.0 pp)"]
    assert pairs["hold"] == ["100.0% (42/42)", "97.6% (41/42)", "-1 (-2.4 pp)"]
    assert pairs["particles"] == ["100.0% (21/21)", "90.5% (19/21)", "-2 (-9.5 pp)"]
    assert pairs["honorifics"] == ["90.5% (19/21)", "95.2% (20/21)", "+1 (+4.8 pp)"]
    assert pairs["uncertainty"] == ["100.0% (21/21)", "100.0% (21/21)", "0 (0.0 pp)"]

    items = table(result.output, "Correct / all items")
    assert items["all"] == ["99.2% (250/252)", "98.4% (248/252)", "-2 (-0.8 pp)"]
    assert items["flip"] == ["98.8% (166/168)", "98.8% (166/168)", "0 (0.0 pp)"]
    assert items["hold"] == ["100.0% (84/84)", "97.6% (82/84)", "-2 (-2.4 pp)"]
    assert items["particles"] == ["100.0% (42/42)", "92.9% (39/42)", "-3 (-7.1 pp)"]
    assert items["honorifics"] == ["95.2% (40/42)", "97.6% (41/42)", "+1 (+2.4 pp)"]

    lost, gained = "- particles-001\n- particles-003", "- honorifics-001"
    assert section(result.output, "Pass to fail").strip() == lost
    assert section(result.output, "Fail to pass").strip() == gained
    swapped = compare(b, a).output
    assert section(swapped, "Pass to fail").strip() == gained
    assert section(swapped, "Fail to pass").strip() == lost


@pytest.mark.parametrize("mock_side", ["both", "a", "b"])
def test_one_mock_side_marks_the_comparison(rows, write, mock_side):
    other = [r | {"mock": False} for r in rows]
    a = write("a.jsonl", other if mock_side == "b" else rows)
    b = write("b.jsonl", other if mock_side == "a" else rows)
    result = compare(a, b)
    assert result.exit_code == 0, result.output
    assert MOCK_BANNER in result.output
    # Every heading and table header repeats the label, so an excerpt keeps it.
    assert "# grok-korean-eval comparison (MOCK RUN)" in result.output
    assert "| Passed / all pairs (MOCK RUN) |" in result.output
    assert "| Correct / all items (MOCK RUN) |" in result.output
    assert "## Pass to fail (MOCK RUN)" in result.output
    assert "## Fail to pass (MOCK RUN)" in result.output
    unverified = 0 if mock_side == "both" else 1
    assert result.output.count("source: UNVERIFIED SOURCE") == unverified
    assert result.output.count("source: MOCK RUN") == 2 - unverified


@pytest.mark.parametrize("mock", [None, False])
def test_unmarked_sources_stay_unverified(rows, write, mock):
    raw = write("a.jsonl", [r | {"mock": mock} for r in rows])
    result = compare(raw, raw)
    assert result.exit_code == 0, result.output
    assert UNVERIFIED_BANNER in result.output
    assert "| Passed / all pairs (UNVERIFIED SOURCE) |" in result.output
    assert "MOCK" not in result.output


def add_unknown(rows):
    return [*rows, rows[0] | {"item_id": "zzz-001-a"}], "zzz-001-a"


def duplicate(rows):
    return [*rows, rows[5]], rows[5]["item_id"]


def drop(rows):
    return rows[:-1], rows[-1]["item_id"]


def other_dataset(rows):
    return [r | {"dataset_sha256": "other"} for r in rows], "different dataset"


@pytest.mark.parametrize("bad_side", ["a", "b"])
@pytest.mark.parametrize("change", [add_unknown, duplicate, drop, other_dataset])
def test_invalid_file_fails_on_either_side(rows, write, change, bad_side):
    changed, expected = change(rows)
    good, bad = write("good.jsonl", rows), write("bad.jsonl", changed)
    result = compare(bad, good) if bad_side == "a" else compare(good, bad)
    assert result.exit_code == 1
    assert expected in result.stderr
    assert "bad.jsonl" in result.stderr and "good.jsonl" not in result.stderr
    assert result.stdout == ""


def test_regression_without_the_flag_exits_zero(rows, write):
    a = write("a.jsonl", rows)
    b = write("b.jsonl", with_responses(rows, {"particles-001-a": None}))
    result = compare(a, b)
    assert result.exit_code == 0, result.output
    assert section(result.output, "Pass to fail").strip() == "- particles-001"


def test_flag_exits_three_on_regression_after_printing(rows, write):
    # One pair improves too, so the pass rate is level and must not hide the loss.
    a = write("a.jsonl", with_responses(rows, {"honorifics-001-a": None}))
    b = write("b.jsonl", with_responses(rows, {"particles-001-a": None}))
    result = compare(a, b, "--fail-on-regression")
    assert result.exit_code == 3
    assert result.stdout == compare(a, b).stdout
    assert section(result.stdout, "Pass to fail").strip() == "- particles-001"
    assert section(result.stdout, "Fail to pass").strip() == "- honorifics-001"
    assert result.stderr == ""


def test_flag_exits_zero_without_change(rows, write):
    # The pair that fails in both runs is not a regression.
    raw = write("a.jsonl", with_responses(rows, {"particles-001-a": None}))
    result = compare(raw, raw, "--fail-on-regression")
    assert result.exit_code == 0, result.output
    assert section(result.output, "Pass to fail").strip() == "None."


def test_flag_exits_zero_with_only_improvements(rows, write):
    a = write("a.jsonl", with_responses(rows, {"particles-001-a": None}))
    b = write("b.jsonl", rows)
    result = compare(a, b, "--fail-on-regression")
    assert result.exit_code == 0, result.output
    assert section(result.output, "Pass to fail").strip() == "None."
    assert section(result.output, "Fail to pass").strip() == "- particles-001"


def test_flag_keeps_the_invalid_file_exit_code(rows, write):
    good, bad = write("good.jsonl", rows), write("bad.jsonl", add_unknown(rows)[0])
    result = compare(good, bad, "--fail-on-regression")
    assert result.exit_code == 1
    assert "zzz-001-a" in result.stderr
    assert result.stdout == ""


def test_change_is_not_available_without_a_denominator():
    empty = Rate(numerator=0, denominator=0)
    assert str(RateChange(before=empty, after=empty)) == "N/A"
