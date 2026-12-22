"""Read raw.jsonl back from disk, score it, and write the reports."""

import json
from collections.abc import Sequence
from pathlib import Path

from .runner import RawRecord
from .schema import Item
from .scoring import Score, score

MOCK_BANNER = "MOCK RUN - scripted responses, no model was called. Not a result."

METRIC_LABELS = {
    "response_rate": "Response rate (responded / all items)",
    "valid_answer_rate": "Valid answer rate (parsed / responded)",
    "accuracy": "Accuracy (correct / parsed)",
    "overall_success_rate": "Overall success rate (correct / all items)",
    "pair_pass_rate": "Pair pass rate (all pairs)",
    "flip_pair_pass_rate": "Pair pass rate (flip)",
    "hold_pair_pass_rate": "Pair pass rate (hold)",
}


def load_raw(path: Path) -> list[RawRecord]:
    text = path.read_text(encoding="utf-8")
    return [
        RawRecord.model_validate_json(line) for line in text.split("\n") if line.strip()
    ]


def score_raw(
    raw_path: Path, items: Sequence[Item], dataset_sha256: str
) -> tuple[Score, list[RawRecord]]:
    records = load_raw(raw_path)
    if any(r.dataset_sha256 != dataset_sha256 for r in records):
        raise ValueError("raw.jsonl was collected with a different dataset version")
    responses = {r.item_id: r.response_text for r in records}
    if len(responses) != len(records):
        raise ValueError("raw.jsonl has more than one record for an item")
    return score(items, responses), records


def render_markdown(result: Score, records: Sequence[RawRecord]) -> str:
    lines = ["# grok-korean-eval report", ""]
    if any(r.mock for r in records):
        lines += [f"> **{MOCK_BANNER}**", ""]
    lines += [
        f"- Model: {', '.join(sorted({r.model for r in records}))}",
        f"- Dataset SHA-256: `{records[0].dataset_sha256}`",
        f"- Latency: {_total([r.latency_ms for r in records], 'ms')}",
        f"- Cost: {_total([r.cost_usd for r in records], 'USD')}",
        "",
        "| Metric | Value |",
        "| --- | --- |",
    ]
    lines += [
        f"| {label} | {getattr(result.metrics, name)} |"
        for name, label in METRIC_LABELS.items()
    ]
    lines += [
        "",
        "| Item | Pair type | Expected | Parsed | Outcome |",
        "| --- | --- | --- | --- | --- |",
    ]
    lines += [
        f"| {s.item_id} | {s.pair_type} | {s.expected} | {s.parsed or '-'} | {s.outcome} |"
        for s in result.items
    ]
    return "\n".join(lines) + "\n"


def _total(values: Sequence[float | None], unit: str) -> str:
    known = [v for v in values if v is not None]
    if len(known) != len(values):
        return "N/A"
    return f"{sum(known):g} {unit} total"


def write_reports(
    out_dir: Path, result: Score, records: Sequence[RawRecord]
) -> str:
    mock = any(r.mock for r in records)
    markdown = render_markdown(result, records)
    summary = {
        "mock": mock,
        "banner": MOCK_BANNER if mock else None,
        "dataset_sha256": records[0].dataset_sha256,
        **result.model_dump(mode="json"),
    }
    (out_dir / "report.md").write_text(markdown, encoding="utf-8", newline="\n")
    (out_dir / "summary.json").write_text(
        json.dumps(summary, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
        newline="\n",
    )
    return markdown
