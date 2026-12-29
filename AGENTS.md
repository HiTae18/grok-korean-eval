# AGENTS.md

Unofficial contrast-pair regression harness for Grok's Korean. Python 3.11+, CLI `gke`.

## Commands

```sh
uv sync
uv run pytest
uv run gke validate
uv run gke run --mock
```

Run the tests and `gke validate` before committing.

## Layout

- `data/dataset.jsonl`: dataset (CC BY 4.0)
- `src/grok_korean_eval/schema.py`: item schema
- `src/grok_korean_eval/validation.py`: dataset checks
- `src/grok_korean_eval/runner.py`: collection, writes `raw.jsonl`
- `src/grok_korean_eval/scoring.py`: pure scoring functions, no I/O
- `src/grok_korean_eval/report.py`: reads `raw.jsonl`, scores it, writes reports
- `src/grok_korean_eval/review_packet.py`: Markdown packet of draft items for human review
- `docs/methodology.md`: definitions; update it whenever one changes

## Rules

- Never invent results, latency, or cost. Unmeasured values are `null` or `N/A`.
- Mock output must always carry the MOCK banner.
- Keep collection and scoring separate: score only from a saved `raw.jsonl`.
- Report every rate with its numerator and denominator.
- API keys come from environment variables only. Never commit keys, `.env`, or `runs/`.
- Tests run offline and never call a model API.
- Pass `encoding="utf-8"` to all text file I/O; Windows defaults differ.
- New items start as `review_status: "draft"`. Only a human reviewer sets `reviewed`.
