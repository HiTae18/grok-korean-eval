import json

import pytest
from conftest import SEED
from typer.testing import CliRunner

from grok_korean_eval.cli import app
from grok_korean_eval.report import MOCK_BANNER, UNVERIFIED_BANNER

runner = CliRunner()


def replay(raw, out):
    return runner.invoke(
        app, ["replay", str(raw), "--dataset", str(SEED), "--out", str(out)]
    )


@pytest.fixture
def original(tmp_path):
    out = tmp_path / "original"
    result = runner.invoke(app, ["run", str(SEED), "--mock", "--out", str(out)])
    assert result.exit_code == 0, result.output
    return out


@pytest.fixture
def rows(original):
    text = (original / "raw.jsonl").read_text(encoding="utf-8")
    return [json.loads(line) for line in text.splitlines()]


@pytest.fixture
def edited(tmp_path, jsonl):
    def _write(rows):
        path = tmp_path / "edited.jsonl"
        path.write_text(jsonl(rows), encoding="utf-8")
        return path

    return _write


def test_mock_replay_matches_the_original(original, tmp_path):
    before = {p.name: p.read_bytes() for p in original.iterdir()}
    out = tmp_path / "replay"
    result = replay(original / "raw.jsonl", out)
    assert result.exit_code == 0, result.output
    assert {p.name for p in out.iterdir()} == {"summary.json", "report.md"}
    for path in out.iterdir():
        assert path.read_bytes() == before[path.name]
    assert MOCK_BANNER in (out / "report.md").read_text(encoding="utf-8")
    assert {p.name: p.read_bytes() for p in original.iterdir()} == before


def test_replay_keeps_the_category_breakdown(tmp_path):
    first, second = tmp_path / "original", tmp_path / "replay"
    script = "correct,correct,correct,wrong,wrong"
    args = ["run", str(SEED), "--mock", "--mock-script", script, "--out", str(first)]
    assert runner.invoke(app, args).exit_code == 0
    assert replay(first / "raw.jsonl", second).exit_code == 0
    before, after = (
        json.loads((out / "summary.json").read_text(encoding="utf-8"))["categories"]
        for out in (first, second)
    )
    assert after == before
    assert any(c["pair_pass_rate"]["numerator"] for c in after.values())


def test_replay_keeps_the_failed_pairs(tmp_path):
    first, second = tmp_path / "original", tmp_path / "replay"
    script = "correct,correct,wrong,malformed,no_response"
    args = ["run", str(SEED), "--mock", "--mock-script", script, "--out", str(first)]
    assert runner.invoke(app, args).exit_code == 0
    assert replay(first / "raw.jsonl", second).exit_code == 0
    before, after = (
        (out / "report.md")
        .read_text(encoding="utf-8")
        .partition("## Failed pairs (MOCK RUN)")[2]
        for out in (first, second)
    )
    assert "| grounded_facts-002 |" in before
    assert after == before


def add_unknown(rows):
    return [*rows, rows[0] | {"item_id": "zzz-001-a"}], "zzz-001-a"


def add_unknown_from_other_dataset(rows):
    rows, bad_id = add_unknown(rows)
    return [r | {"dataset_sha256": "other"} for r in rows], bad_id


def duplicate(rows):
    return [*rows, rows[5]], rows[5]["item_id"]


def drop(rows):
    return rows[:-1], rows[-1]["item_id"]


@pytest.mark.parametrize(
    "change", [add_unknown, add_unknown_from_other_dataset, duplicate, drop]
)
def test_mismatched_ids_are_named(rows, edited, tmp_path, change):
    changed, bad_id = change(rows)
    out = tmp_path / "replay"
    result = replay(edited(changed), out)
    assert result.exit_code == 1
    assert bad_id in result.output
    assert not out.exists()


def test_different_dataset_version_fails(rows, edited, tmp_path):
    raw = edited([r | {"dataset_sha256": "other"} for r in rows])
    result = replay(raw, tmp_path / "replay")
    assert result.exit_code == 1
    assert "different dataset" in result.output


def test_unreadable_record_names_the_line(rows, edited, tmp_path):
    del rows[2]["response_text"]
    result = replay(edited(rows), tmp_path / "replay")
    assert result.exit_code == 1
    assert "line 3" in result.output


@pytest.mark.parametrize("mock", ["absent", None, False])
def test_unknown_source_is_not_presented_as_real(rows, edited, tmp_path, mock):
    for row in rows:
        row["mock"] = mock
        if mock == "absent":
            del row["mock"]
    out = tmp_path / "replay"
    result = replay(edited(rows), out)
    assert result.exit_code == 0, result.output
    assert UNVERIFIED_BANNER in result.output
    assert UNVERIFIED_BANNER in (out / "report.md").read_text(encoding="utf-8")
    summary = json.loads((out / "summary.json").read_text(encoding="utf-8"))
    report = (out / "report.md").read_text(encoding="utf-8")
    assert "| Category (UNVERIFIED SOURCE) |" in report
    assert "## Failed pairs (UNVERIFIED SOURCE)" in report
    assert "MOCK" not in report
    assert summary["mock"] is None and summary["banner"] == UNVERIFIED_BANNER


def test_partly_mock_source_keeps_the_mock_banner(rows, edited, tmp_path):
    for row in rows[1:]:
        row["mock"] = False
    result = replay(edited(rows), tmp_path / "replay")
    assert MOCK_BANNER in result.output


@pytest.mark.parametrize("name", ["raw.jsonl", "summary.json", "report.md"])
def test_existing_results_are_not_overwritten(original, tmp_path, name):
    out = tmp_path / "used"
    out.mkdir()
    (out / name).write_text("keep", encoding="utf-8")
    assert replay(original / "raw.jsonl", out).exit_code == 2
    run = runner.invoke(app, ["run", str(SEED), "--mock", "--out", str(out)])
    assert run.exit_code == 2
    assert [p.name for p in out.iterdir()] == [name]
    assert (out / name).read_text(encoding="utf-8") == "keep"
