# grok-korean-eval

An open-source regression harness that uses contrast pairs to test whether Grok catches Korean nuance: particles, honorifics, and indirect speech.

> **Unofficial.** This project is not affiliated with, endorsed by, or sponsored by xAI.

## One syllable changes the answer

Three people were invited to a meeting: Minsu, Jiyeong, and Hyeonu. Afterwards the team lead says one of these:

| Korean | Literal meaning | What follows |
| --- | --- | --- |
| 지영 씨**만** 왔어요. | *Only* Jiyeong came. | Neither Minsu nor Hyeonu came. |
| 지영 씨**도** 왔어요. | Jiyeong came *too*. | Someone besides Jiyeong came. |

A model that skims past the particle gives both sentences the same answer. This harness scores them as a pair, and the pair passes only if both answers are right.

## Status

Early skeleton. The dataset has one draft pair (2 items) that is awaiting human review. Only mock runs work: no model has been evaluated, and there are no results to report.

## Quickstart (mock, no API key)

Requires Python 3.11+ and [uv](https://docs.astral.sh/uv/). Run these from the repository root:

```sh
uv sync
uv run gke validate
uv run gke run --mock
uv run pytest
```

`gke run --mock` uses scripted responses and calls no model. It writes `raw.jsonl`, `summary.json`, and `report.md` to `runs/`, and the report carries a MOCK banner. Its numbers only show that the pipeline works.

## Methodology

- **Flip pairs** change the meaning, so the correct answer must change.
- **Hold pairs** change only the wording, so the correct answer must stay the same.
- Items are multiple choice (A/B/C) in six categories: `grounded_facts`, `time_conditions`, `particles`, `honorifics`, `indirect_intent`, `uncertainty`.
- Responses are saved first and scored from the saved file.
- Every rate is shown with its numerator and denominator, and flip and hold pairs are reported separately.

See [docs/methodology.md](docs/methodology.md) for exact definitions.

## Limitations

- One draft pair cannot support any conclusion about a model.
- Multiple choice tests recognition, not the quality of generated Korean.
- With three choices, a random guesser passes about 1 in 9 pairs.
- The parser is strict: a correct answer in an unexpected format counts as unparsed.
- Nuance judgments can vary between speakers, so items need human review.

## Roadmap

- [ ] Human review of the seed pair
- [ ] Expand to 36 items across the six categories
- [ ] Real model runs, with the API key read from an environment variable
- [ ] Measured latency and cost
- [ ] Compare runs to detect regressions

## License

Code is [MIT](LICENSE). The dataset in `data/` is [CC BY 4.0](data/LICENSE.md).
