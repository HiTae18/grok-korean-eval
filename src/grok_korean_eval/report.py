"""Read raw.jsonl back from disk, score it, and write the reports."""

import json
from collections import Counter
from collections.abc import Sequence
from pathlib import Path

from pydantic import ValidationError

from .runner import RawRecord
from .schema import Item
from .scoring import ItemScore, Score, failed_pairs, score

MOCK_BANNER = "MOCK RUN - scripted responses, no model was called. Not a result."
UNVERIFIED_BANNER = (
    "UNVERIFIED SOURCE - raw.jsonl is not marked as a mock run, and this harness "
    "cannot confirm that a real model was called. Do not cite as a model result."
)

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
    records = []
    for number, line in enumerate(text.split("\n"), start=1):
        if not line.strip():
            continue
        try:
            records.append(RawRecord.model_validate_json(line))
        except ValidationError as exc:
            raise ValueError(f"{path.name} line {number}: {exc}") from exc
    return records


def source_banner(records: Sequence[RawRecord]) -> str:
    """No real collector exists yet, so `mock: false` proves nothing either."""
    return MOCK_BANNER if any(r.mock for r in records) else UNVERIFIED_BANNER


def score_raw(
    raw_path: Path, items: Sequence[Item], dataset_sha256: str
) -> tuple[Score, list[RawRecord]]:
    records = load_raw(raw_path)
    counts = Counter(r.item_id for r in records)
    if duplicates := sorted(i for i, count in counts.items() if count > 1):
        raise ValueError(f"raw.jsonl has more than one record for: {duplicates}")
    # score() names missing and unknown ids, so it runs before the hash check,
    # which can only say that something differs.
    result = score(items, {r.item_id: r.response_text for r in records})
    if any(r.dataset_sha256 != dataset_sha256 for r in records):
        raise ValueError("raw.jsonl was collected with a different dataset version")
    return result, records


def render_markdown(
    result: Score, records: Sequence[RawRecord], items: Sequence[Item]
) -> str:
    lines = [
        "# grok-korean-eval report",
        "",
        f"> **{source_banner(records)}**",
        "",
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
    # The source label is repeated here so a copied table still shows it.
    source = source_banner(records).split(" - ")[0]
    lines += [
        "",
        f"| Category ({source}) | Correct / all items | Passed / all pairs |",
        "| --- | --- | --- |",
    ]
    lines += [
        f"| {category} | {m.overall_success_rate} | {m.pair_pass_rate} |"
        for category, m in result.categories.items()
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
    lines += ["", *_failed_pair_lines(result, items, source)]
    return "\n".join(lines) + "\n"


def _failed_pair_lines(
    result: Score, items: Sequence[Item], source: str
) -> list[str]:
    failed = failed_pairs(result.items)
    total = result.metrics.pair_pass_rate.denominator
    heading = [f"## Failed pairs ({source})", ""]
    if not failed:
        return [*heading, f"No failed pairs (0/{total})."]
    categories = {item.id: item.category for item in items}
    return [
        *heading,
        f"{len(failed)}/{total} pairs did not have two correct responses. This lists "
        "the scored responses only; it is not evidence of a weakness in any model.",
        "",
        f"| Failed pair ({source}) | Category | Pair type | First item | Second item |",
        "| --- | --- | --- | --- | --- |",
        *(
            f"| {first.pair_id} | {categories[first.item_id]} | {first.pair_type} "
            f"| {_item_cell(first)} | {_item_cell(second)} |"
            for first, second in failed
        ),
    ]


def _item_cell(s: ItemScore) -> str:
    response = s.outcome if s.outcome in ("unparsed", "no_response") else s.parsed
    return f"{s.item_id}: expected {s.expected}, response {response}"


def _total(values: Sequence[float | None], unit: str) -> str:
    known = [v for v in values if v is not None]
    if len(known) != len(values):
        return "N/A"
    return f"{sum(known):g} {unit} total"


def write_reports(
    out_dir: Path,
    result: Score,
    records: Sequence[RawRecord],
    items: Sequence[Item],
) -> str:
    markdown = render_markdown(result, records, items)
    summary = {
        # null, not false: a run that is not marked mock is still unverified.
        "mock": True if any(r.mock for r in records) else None,
        "banner": source_banner(records),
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
