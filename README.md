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

**Status:** 36 draft items (18 pairs), awaiting human review. Only mock runs work so far. No model has been evaluated, so there are no results to report.

## Quickstart (mock, no API key)

Requires Git, Python 3.11+, and [uv](https://docs.astral.sh/uv/).

```sh
git clone https://github.com/HiTae18/grok-korean-eval.git
cd grok-korean-eval
uv sync
uv run gke validate
uv run gke run --mock
uv run pytest
```

`gke run --mock` replays scripted responses and calls no model. It writes `raw.jsonl`, `summary.json`, and `report.md` to a new folder in `runs/`.

To score a saved run again without calling a model, use `uv run gke replay runs/<run>/raw.jsonl --out runs/<new-folder>`. It writes a new `summary.json` and `report.md`, leaves the original files alone, and stops if any item is unknown, duplicated, or missing. Replays of mock runs keep the MOCK banner; any other source is labeled unverified.

### Mock demo output

**This is a demo of the report format, not a model score.** Excerpt; the script cycles through a correct answer, a wrong answer, a malformed answer, and no response, so the numbers follow from the script alone.

```text
# grok-korean-eval report

> **MOCK RUN - scripted responses, no model was called. Not a result.**

- Model: mock
- Latency: N/A
- Cost: N/A

| Metric | Value |
| --- | --- |
| Response rate (responded / all items) | 75.0% (27/36) |
| Valid answer rate (parsed / responded) | 66.7% (18/27) |
| Accuracy (correct / parsed) | 50.0% (9/18) |
| Overall success rate (correct / all items) | 25.0% (9/36) |
| Pair pass rate (all pairs) | 0.0% (0/18) |
| Pair pass rate (flip) | 0.0% (0/12) |
| Pair pass rate (hold) | 0.0% (0/6) |
...
```

## Methodology: contrast pairs

Each pair holds two multiple-choice items (A/B/C) with the same choices. Only the targeted wording changes, plus any grammar that must change with it.

- **Flip pairs** change the meaning, so the correct answer must change.
- **Hold pairs** change only the wording, so the correct answer must stay the same.
- **A pair passes only if both items are correct.** Always giving the same letter can never pass a flip pair.

Flip and hold pass rates are reported separately, and every rate is shown with its numerator and denominator. Responses are saved to `raw.jsonl` first, then scored from that file.

See [docs/methodology.md](docs/methodology.md) for exact definitions.

## Categories

Each category has 3 pairs (6 items): 2 flip and 1 hold.

| Category | What it tests | Example contrast |
| --- | --- | --- |
| `grounded_facts` | Reading facts from the given text | 빌려주었다 (lent) / 빌렸다 (borrowed) |
| `time_conditions` | Dates and conditions | 눈이 와도 (even if it snows) / 눈이 와야 (only if it snows) |
| `particles` | Meaning carried by particles | 만 (only) / 도 (also) |
| `honorifics` | Who is being honored, and who did what | 도착하셨어요 / 도착했어요 (arrived, with and without the subject honorific) |
| `indirect_intent` | What the speaker wants | 닫아 주시겠어요? (would you close it?) / 닫아 드릴까요? (shall I close it for you?) |
| `uncertainty` | Source and certainty of a claim | 닫았대요 (I heard it closed) / 닫았더라고요 (I saw it had closed) |

## Limitations

- **The items are drafts.** No human reviewer has approved any of them yet, so some may be ambiguous or wrong.
- **The sample is small.** With 3 pairs per category, one pair moves a category's pass rate by 33 percentage points. That is too few to rank models or to make claims about a category.
- **Guessing works sometimes.** With three choices, a random guesser passes about 1 in 9 pairs.
- **Hold pairs keep the same letter.** Always giving one letter can pass some of them, so read hold results together with flip results.
- **Multiple choice tests recognition**, not the quality of generated Korean.
- **The parser is strict.** A correct answer in an unexpected format counts as unparsed.
- **Speakers can disagree** about nuance.

## Roadmap

- [x] Draft 36 items across the six categories
- [ ] Human review of all 36 items
- [ ] Real model runs, with the API key read from an environment variable
- [ ] Measured latency and cost
- [ ] Compare runs to detect regressions

## License

Code is [MIT](LICENSE). The dataset in `data/` is [CC BY 4.0](data/LICENSE.md).

Grok is a trademark of its respective owner and is named here only to identify the model under test.
