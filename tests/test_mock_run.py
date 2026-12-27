import json

import pytest
from conftest import SEED
from typer.testing import CliRunner

from grok_korean_eval.cli import app
from grok_korean_eval.report import MOCK_BANNER, load_raw, score_raw
from grok_korean_eval.schema import CATEGORIES
from grok_korean_eval.validation import validate_file

runner = CliRunner()


def run_mock(out, *extra):
    return runner.invoke(app, ["run", str(SEED), "--mock", "--out", str(out), *extra])


def test_all_four_behaviors(tmp_path, make_item, jsonl):
    dataset = tmp_path / "four.jsonl"
    rows = [
        make_item(f"{p}-{side}", p, answer=answer)
        for p in ("p1", "p2")
        for side, answer in (("a", "A"), ("b", "B"))
    ]
    dataset.write_text(jsonl(rows), encoding="utf-8")
    out = tmp_path / "out"
    result = runner.invoke(app, ["run", str(dataset), "--mock", "--out", str(out)])
    assert result.exit_code == 0, result.output
    summary = json.loads((out / "summary.json").read_text(encoding="utf-8"))
    assert [i["outcome"] for i in summary["items"]] == [
        "correct",
        "wrong",
        "unparsed",
        "no_response",
    ]


def test_reports_carry_banner_and_na(tmp_path):
    result = run_mock(tmp_path)
    assert result.exit_code == 0, result.output
    report = (tmp_path / "report.md").read_text(encoding="utf-8")
    summary = json.loads((tmp_path / "summary.json").read_text(encoding="utf-8"))
    assert MOCK_BANNER in report
    assert MOCK_BANNER in result.output
    assert summary["mock"] is True and summary["banner"] == MOCK_BANNER
    assert "- Latency: N/A" in report
    assert "- Cost: N/A" in report


# The second script makes some pairs pass, and differs between categories.
@pytest.mark.parametrize(
    "script", ["correct,wrong,malformed,no_response", "correct,correct,correct,wrong,wrong"]
)
def test_category_breakdown_adds_up_to_the_totals(tmp_path, script):
    result = run_mock(tmp_path, "--mock-script", script)
    assert result.exit_code == 0, result.output
    summary = json.loads((tmp_path / "summary.json").read_text(encoding="utf-8"))
    report = (tmp_path / "report.md").read_text(encoding="utf-8")
    categories = summary["categories"]
    assert tuple(categories) == CATEGORIES
    for name in ("overall_success_rate", "pair_pass_rate"):
        for part in ("numerator", "denominator"):
            total = sum(c[name][part] for c in categories.values())
            assert total == summary["metrics"][name][part]

    assert "| Category (MOCK RUN) |" in report
    for category, rates in categories.items():
        items, pairs = rates["overall_success_rate"], rates["pair_pass_rate"]
        assert (items["denominator"], pairs["denominator"]) == (42, 21)
        row = next(x for x in report.splitlines() if x.startswith(f"| {category} |"))
        assert f"({items['numerator']}/42)" in row
        assert f"({pairs['numerator']}/21)" in row


def failed_section(out):
    report = (out / "report.md").read_text(encoding="utf-8")
    return report.partition("## Failed pairs (MOCK RUN)\n")[2].strip().splitlines()


def test_failed_pairs_are_listed_with_both_items(tmp_path):
    result = run_mock(tmp_path)
    assert result.exit_code == 0, result.output
    section = failed_section(tmp_path)
    assert section[0].startswith("126/126 pairs")
    assert "not evidence of a weakness in any model" in section[0]
    assert section[2].startswith("| Failed pair (MOCK RUN) |")
    rows = section[4:]
    assert len(rows) == 126
    assert rows[0] == (
        "| grounded_facts-001 | grounded_facts | flip "
        "| grounded_facts-001-a: expected A, response A "
        "| grounded_facts-001-b: expected B, response A |"
    )
    assert rows[1] == (
        "| grounded_facts-002 | grounded_facts | flip "
        "| grounded_facts-002-a: expected C, response unparsed "
        "| grounded_facts-002-b: expected A, response no_response |"
    )
    assert sum("| hold |" in row for row in rows) == 42
    summary = json.loads((tmp_path / "summary.json").read_text(encoding="utf-8"))
    assert set(summary) == {
        "mock", "banner", "dataset_sha256", "metrics", "categories", "items"
    }
    assert set(summary["items"][0]) == {
        "item_id", "pair_id", "pair_type", "expected", "parsed", "outcome"
    }


def test_passed_pairs_are_left_out_of_the_failed_list(tmp_path):
    run_mock(tmp_path, "--mock-script", "correct,correct,correct,wrong")
    rows = failed_section(tmp_path)[4:]
    assert len(rows) == 63
    assert not any(row.startswith("| grounded_facts-001 |") for row in rows)


def test_no_failed_pairs_is_one_line(tmp_path):
    run_mock(tmp_path, "--mock-script", "correct")
    assert failed_section(tmp_path) == ["No failed pairs (0/126)."]


def test_raw_keeps_korean_and_no_invented_measurements(tmp_path):
    run_mock(tmp_path, "--mock-script", "malformed")
    raw = tmp_path / "raw.jsonl"
    assert "지영 씨만 왔어요" in raw.read_bytes().decode("utf-8")
    for record in load_raw(raw):
        assert record.response_text == "잘 모르겠습니다."
        assert record.latency_ms is None and record.cost_usd is None


def test_scoring_uses_the_saved_file(tmp_path):
    run_mock(tmp_path, "--mock-script", "correct")
    raw = tmp_path / "raw.jsonl"
    dataset = validate_file(SEED)
    result, _ = score_raw(raw, dataset.items, dataset.sha256)
    flip = result.metrics.flip_pair_pass_rate
    assert flip.numerator == flip.denominator == 84

    text = raw.read_text(encoding="utf-8")
    # The first "B" belongs to a flip pair, so exactly that pair must now fail.
    raw.write_text(
        text.replace('"response_text":"B"', '"response_text":"C"', 1), encoding="utf-8"
    )
    result, _ = score_raw(raw, dataset.items, dataset.sha256)
    assert result.metrics.flip_pair_pass_rate.numerator == 83

    with pytest.raises(ValueError, match="different dataset"):
        score_raw(raw, dataset.items, "other")


def test_existing_raw_is_not_overwritten(tmp_path):
    run_mock(tmp_path)
    before = (tmp_path / "raw.jsonl").read_bytes()
    assert run_mock(tmp_path, "--mock-script", "wrong").exit_code == 2
    assert (tmp_path / "raw.jsonl").read_bytes() == before


def test_without_mock_exits_2_and_writes_nothing(tmp_path):
    out = tmp_path / "out"
    result = runner.invoke(app, ["run", str(SEED), "--out", str(out)])
    assert result.exit_code == 2
    assert "not implemented" in result.output
    assert not out.exists()


def test_unknown_behavior_is_rejected(tmp_path):
    assert run_mock(tmp_path / "out", "--mock-script", "correct,oops").exit_code == 2


def test_invalid_dataset_stops_the_run(tmp_path, make_item, jsonl):
    dataset = tmp_path / "bad.jsonl"
    dataset.write_text(jsonl([make_item()]), encoding="utf-8")
    out = tmp_path / "out"
    result = runner.invoke(app, ["run", str(dataset), "--mock", "--out", str(out)])
    assert result.exit_code == 1
    assert not out.exists()
