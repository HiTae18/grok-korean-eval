"""The `gke` command."""

import sys
from datetime import UTC, datetime
from pathlib import Path
from typing import Annotated

import typer

from .report import render_comparison, score_raw, write_reports
from .review_packet import draft_pairs, render_review_packet
from .runner import BEHAVIORS, RawRecord, collect_mock
from .schema import CATEGORIES
from .scoring import Score
from .scoring import compare as compare_scores
from .validation import MIN_ITEMS_FOR_BALANCE, ValidationResult, validate_file

app = typer.Typer(no_args_is_help=True, add_completion=False)

DatasetArg = Annotated[
    Path, typer.Argument(exists=True, dir_okay=False, help="Dataset JSONL file.")
]
DEFAULT_DATASET = Path("data/dataset.jsonl")
# Distinct from 1 (invalid data) and 2 (usage error).
REGRESSION_EXIT_CODE = 3


@app.callback()
def main() -> None:
    """Unofficial contrast-pair regression harness for Korean nuance."""
    # Redirected output on Windows uses the locale code page. Keep it, but
    # escape characters it cannot represent instead of crashing.
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(errors="backslashreplace")


def _validate_or_exit(dataset: Path) -> ValidationResult:
    result = validate_file(dataset)
    if not result.ok:
        for violation in result.violations:
            typer.echo(str(violation), err=True)
        typer.echo(f"FAILED: {len(result.violations)} violation(s)", err=True)
        raise typer.Exit(1)
    return result


def _score_or_exit(
    raw: Path, validated: ValidationResult
) -> tuple[Score, list[RawRecord]]:
    try:
        return score_raw(raw, validated.items, validated.sha256)
    except ValueError as exc:
        typer.echo(f"FAILED: {raw}: {exc}", err=True)
        raise typer.Exit(1) from exc


def _prepare_out_dir(out: Path | None, kind: str) -> Path:
    """Create the output directory, refusing one that already holds results."""
    out_dir = out or Path("runs") / f"{datetime.now(UTC):%Y%m%dT%H%M%S%fZ}-{kind}"
    for name in ("raw.jsonl", "summary.json", "report.md"):
        if (out_dir / name).exists():
            typer.echo(
                f"{out_dir / name} already exists; choose another --out.", err=True
            )
            raise typer.Exit(2)
    out_dir.mkdir(parents=True, exist_ok=True)
    return out_dir


@app.command()
def validate(dataset: DatasetArg = DEFAULT_DATASET) -> None:
    """Check the dataset; exit 1 if anything is wrong."""
    result = _validate_or_exit(dataset)
    pairs = len({item.pair_id for item in result.items})
    drafts = sum(item.review_status == "draft" for item in result.items)
    counts = ", ".join(f"{k}={v}" for k, v in result.answer_counts.items())
    note = (
        ""
        if result.balance_enforced
        else f" (balance not enforced below {MIN_ITEMS_FOR_BALANCE} items)"
    )
    typer.echo(f"OK: {len(result.items)} items, {pairs} pairs, {drafts} draft")
    typer.echo(f"Answers: {counts}{note}")


@app.command()
def run(
    dataset: DatasetArg = DEFAULT_DATASET,
    mock: Annotated[
        bool, typer.Option("--mock", help="Use scripted responses; no network.")
    ] = False,
    mock_script: Annotated[
        str,
        typer.Option(help="Comma-separated behaviors, repeated over the items."),
    ] = ",".join(BEHAVIORS),
    out: Annotated[
        Path | None,
        typer.Option(
            file_okay=False, help="Output directory. Default: runs/<UTC time>-mock"
        ),
    ] = None,
) -> None:
    """Collect responses into raw.jsonl, then score that file."""
    if not mock:
        typer.echo(
            "Real model runs are not implemented yet. No request was sent. Use --mock.",
            err=True,
        )
        raise typer.Exit(2)
    script = [part.strip() for part in mock_script.split(",")]
    if unknown := [part for part in script if part not in BEHAVIORS]:
        raise typer.BadParameter(
            f"unknown behavior {unknown}; choose from {', '.join(BEHAVIORS)}",
            param_hint="--mock-script",
        )

    validated = _validate_or_exit(dataset)
    out_dir = _prepare_out_dir(out, "mock")
    raw_path = out_dir / "raw.jsonl"

    collect_mock(validated.items, validated.sha256, script, raw_path)
    result, records = score_raw(raw_path, validated.items, validated.sha256)
    typer.echo(write_reports(out_dir, result, records, validated.items))
    typer.echo(f"Wrote {out_dir}")


@app.command()
def replay(
    raw: Annotated[
        Path, typer.Argument(exists=True, dir_okay=False, help="Saved raw.jsonl.")
    ],
    dataset: Annotated[
        Path, typer.Option(exists=True, dir_okay=False, help="Dataset JSONL file.")
    ] = DEFAULT_DATASET,
    out: Annotated[
        Path | None,
        typer.Option(
            file_okay=False, help="Output directory. Default: runs/<UTC time>-replay"
        ),
    ] = None,
) -> None:
    """Score a saved raw.jsonl again without calling a model."""
    validated = _validate_or_exit(dataset)
    result, records = _score_or_exit(raw, validated)
    out_dir = _prepare_out_dir(out, "replay")
    typer.echo(write_reports(out_dir, result, records, validated.items))
    typer.echo(f"Wrote {out_dir}")


@app.command()
def compare(
    before: Annotated[
        Path,
        typer.Argument(exists=True, dir_okay=False, help="Saved raw.jsonl (A, before)."),
    ],
    after: Annotated[
        Path,
        typer.Argument(exists=True, dir_okay=False, help="Saved raw.jsonl (B, after)."),
    ],
    dataset: Annotated[
        Path, typer.Option(exists=True, dir_okay=False, help="Dataset JSONL file.")
    ] = DEFAULT_DATASET,
    fail_on_regression: Annotated[
        bool,
        typer.Option(
            "--fail-on-regression",
            help=f"Exit {REGRESSION_EXIT_CODE} if any pair went from pass to fail.",
        ),
    ] = False,
) -> None:
    """Score two saved raw.jsonl files and print the changes as Markdown."""
    validated = _validate_or_exit(dataset)
    first = _score_or_exit(before, validated)
    second = _score_or_exit(after, validated)
    typer.echo(render_comparison((before, *first), (after, *second)), nl=False)
    if fail_on_regression and compare_scores(first[0], second[0]).pass_to_fail:
        raise typer.Exit(REGRESSION_EXIT_CODE)


@app.command("review-packet")
def review_packet(
    out: Annotated[
        Path,
        typer.Option(dir_okay=False, help="Markdown file to create."),
    ],
    dataset: DatasetArg = DEFAULT_DATASET,
    category: Annotated[
        str | None,
        typer.Option(help="Only this category. Default: every category."),
    ] = None,
) -> None:
    """Write the draft items to a Markdown file for human review."""
    validated = _validate_or_exit(dataset)
    present = {item.category for item in validated.items}
    if category is not None and category not in present:
        choices = ", ".join(name for name in CATEGORIES if name in present)
        raise typer.BadParameter(
            f"no items in category {category!r}; choose from {choices}",
            param_hint="--category",
        )
    markdown = render_review_packet(validated.items, validated.sha256, category)
    out.parent.mkdir(parents=True, exist_ok=True)
    try:
        # "x" refuses an existing file in the same step that creates it.
        with out.open("x", encoding="utf-8", newline="\n") as file:
            file.write(markdown)
    except FileExistsError as exc:
        typer.echo(f"{out} already exists; choose another --out.", err=True)
        raise typer.Exit(2) from exc
    pairs = draft_pairs(validated.items, category)
    count = sum(map(len, pairs.values()))
    typer.echo(f"Wrote {out}: {count} draft items, {len(pairs)} pairs")
