"""The `gke` command."""

import sys
from datetime import UTC, datetime
from pathlib import Path
from typing import Annotated

import typer

from .report import score_raw, write_reports
from .runner import BEHAVIORS, collect_mock
from .validation import MIN_ITEMS_FOR_BALANCE, ValidationResult, validate_file

app = typer.Typer(no_args_is_help=True, add_completion=False)

DatasetArg = Annotated[
    Path, typer.Argument(exists=True, dir_okay=False, help="Dataset JSONL file.")
]
DEFAULT_DATASET = Path("data/dataset.jsonl")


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
        Path | None, typer.Option(help="Output directory. Default: runs/<UTC time>-mock")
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
    out_dir = out or Path("runs") / f"{datetime.now(UTC):%Y%m%dT%H%M%S%fZ}-mock"
    raw_path = out_dir / "raw.jsonl"
    if raw_path.exists():
        typer.echo(f"{raw_path} already exists; choose another --out.", err=True)
        raise typer.Exit(2)
    out_dir.mkdir(parents=True, exist_ok=True)

    collect_mock(validated.items, validated.sha256, script, raw_path)
    result, records = score_raw(raw_path, validated.items, validated.sha256)
    typer.echo(write_reports(out_dir, result, records))
    typer.echo(f"Wrote {out_dir}")
