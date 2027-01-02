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

**Status:** 252 items (126 pairs): 36 reviewed by one person, the repository owner, and 216 drafts. The drafts were written and checked by AI only; human review is not finished. Only mock runs work so far. No model has been evaluated, so there are no results to report.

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

To compare two saved runs, use `uv run gke compare <a>/raw.jsonl <b>/raw.jsonl`. It scores both files with the current scoring code, calls no model, and prints Markdown without writing any file. The output shows pair passes and correct items for A and B, with numerators, denominators, and the change from A to B: overall, for flip and hold pairs, and per category. It also lists the pairs that went from pass to fail and from fail to pass. Both files must match the current dataset under the same checks as `gke replay`. If either file is a mock run, the whole comparison is marked MOCK; otherwise it is labeled unverified. For CI, add `--fail-on-regression`: the same Markdown is printed, and the command exits with 3 if any pair went from pass to fail, or 0 if none did. Without the option, changed pairs never affect the exit code; invalid input still exits with 1 and usage errors with 2.

To review the drafts by hand, use `uv run gke review-packet --out runs/review-packet.md`. It writes one Markdown file with only the `draft` items, grouped by category and pair: both prompts, the choices, the answer, the Korean and English rationales, and checkboxes for approve (승인) and needs changes (수정 필요). To export the drafts of one category only, add `--category`, for example `--category particles`; a category that is not in the dataset exits with 2 and writes no file. It calls no model, and ticking a box does not change `review_status` in the dataset. If the file already exists, it is left untouched and the command exits with 2; an invalid dataset exits with 1.
For review criteria and the note format, see the [human review guide](docs/human-review.md).

## What a report looks like

These are excerpts from the `report.md` written by `uv run gke run --mock`, with the numbers copied unchanged. The run covers all 252 items, drafts included.

> **MOCK RUN - scripted responses, no model was called. Not a result.**

**These numbers do not measure any model.** They come from scoring scripted responses that cycle through a correct answer, a wrong answer, a malformed answer, and no response. No two neighboring responses are both correct, so every pair fails by design.

**Overall metrics (MOCK RUN)**

| Metric | Value |
| --- | --- |
| Response rate (responded / all items) | 75.0% (189/252) |
| Valid answer rate (parsed / responded) | 66.7% (126/189) |
| Accuracy (correct / parsed) | 50.0% (63/126) |
| Overall success rate (correct / all items) | 25.0% (63/252) |
| Pair pass rate (all pairs) | 0.0% (0/126) |
| Pair pass rate (flip) | 0.0% (0/84) |
| Pair pass rate (hold) | 0.0% (0/42) |

**Category breakdown (MOCK RUN)**

| Category (MOCK RUN) | Correct / all items | Passed / all pairs |
| --- | --- | --- |
| grounded_facts | 26.2% (11/42) | 0.0% (0/21) |
| time_conditions | 23.8% (10/42) | 0.0% (0/21) |
| particles | 26.2% (11/42) | 0.0% (0/21) |
| honorifics | 23.8% (10/42) | 0.0% (0/21) |
| indirect_intent | 26.2% (11/42) | 0.0% (0/21) |
| uncertainty | 23.8% (10/42) | 0.0% (0/21) |

**Failed pairs (MOCK RUN)**

126/126 pairs did not have two correct responses. This lists the scored responses only; it is not evidence of a weakness in any model.

| Failed pair (MOCK RUN) | Category | Pair type | First item | Second item |
| --- | --- | --- | --- | --- |
| grounded_facts-001 | grounded_facts | flip | grounded_facts-001-a: expected A, response A | grounded_facts-001-b: expected B, response A |
| grounded_facts-002 | grounded_facts | flip | grounded_facts-002-a: expected C, response unparsed | grounded_facts-002-b: expected A, response no_response |
| grounded_facts-003 | grounded_facts | hold | grounded_facts-003-a: expected B, response B | grounded_facts-003-b: expected B, response A |

*First 3 of 126 failed pairs shown; the other 123 are omitted here. The full report also has a table of all 252 items.*

## Methodology: contrast pairs

Each pair holds two multiple-choice items (A/B/C) with the same choices. Only the targeted wording changes, plus any grammar that must change with it.

- **Flip pairs** change the meaning, so the correct answer must change.
- **Hold pairs** change only the wording, so the correct answer must stay the same.
- **A pair passes only if both items are correct.** Always giving the same letter can never pass a flip pair.

Flip and hold pass rates are reported separately, and every rate is shown with its numerator and denominator. Responses are saved to `raw.jsonl` first, then scored from that file.

See [docs/methodology.md](docs/methodology.md) for exact definitions.

## Categories

Each category has 21 pairs (42 items): 14 flip and 7 hold. Of these, 3 pairs (2 flip and 1 hold) are reviewed and 18 are drafts.

| Category | What it tests | Example contrast |
| --- | --- | --- |
| `grounded_facts` | Reading facts from the given text | 빌려주었다 (lent) / 빌렸다 (borrowed) |
| `time_conditions` | Dates and conditions | 눈이 와도 (even if it snows) / 눈이 와야 (only if it snows) |
| `particles` | Meaning carried by particles | 만 (only) / 도 (also) |
| `honorifics` | Who is being honored, and who did what | 도착하셨어요 / 도착했어요 (arrived, with and without the subject honorific) |
| `indirect_intent` | What the speaker wants | 닫아 주시겠어요? (would you close it?) / 닫아 드릴까요? (shall I close it for you?) |
| `uncertainty` | Source and certainty of a claim | 닫았대요 (I heard it closed) / 닫았더라고요 (I saw it had closed) |

## Limitations

- **Most items are AI-written drafts.** AI wrote 216 of the 252 items, and the only checks so far were also done by AI. In the latest one, covering all six categories, AI solvers answered the 216 drafts again without seeing the answers or rationales, and their answers were compared with the answer key. Five prompts were reworded as a result: 2 in `honorifics`, 2 in `grounded_facts`, and 1 in `uncertainty`. This does not replace human review, and all 216 items are still marked `draft`. Human review of them is not finished, so some may be ambiguous or wrong. Any result that includes them is provisional.
- **One person reviewed the other 36.** The repository owner approved them. No second reviewer or outside language expert has checked them, so some may still be ambiguous or wrong.
- **The sample is small.** With 21 pairs per category, one pair moves a category's pass rate by about 5 percentage points, or 33 if only the 3 reviewed pairs are counted. That is too few to rank models or to make claims about a category.
- **Choice length is not perfectly balanced.** Always picking the shortest choice, with ties broken at random, gets an expected 31.3% (67.5/216) of the draft items right, against 33.3% (72/216) by chance: 32.9% (35.5/108) in the first batch of drafts and 29.6% (32/108) in the second. Always picking the longest choice gets 31.7% (68.5/216): 27.8% (30/108) and 35.6% (38.5/108). Before 18 first-batch items had their wrong choices reworded, the shortest choice got 43.1% (46.5/108) of that batch right. These were counted from the answer key; they are not model scores.
- **Guessing works sometimes.** With three choices, a random guesser passes about 1 in 9 pairs.
- **Hold pairs keep the same letter.** Always giving one letter can pass some of them, so read hold results together with flip results.
- **Multiple choice tests recognition**, not the quality of generated Korean.
- **The parser is strict.** A correct answer in an unexpected format counts as unparsed.
- **Speakers can disagree** about nuance.

## Roadmap

- [x] Draft 36 items across the six categories
- [x] Review of those 36 items by the repository owner
- [x] Draft 216 more items in two batches of 108 (written and checked by AI)
- [x] Blind re-check of the 216 draft items by AI solvers (not a human review)
- [ ] Human review of the 216 draft items
- [ ] Real model runs, with the API key read from an environment variable
- [ ] Measured latency and cost
- [x] Compare runs to detect regressions

## License

Code is [MIT](LICENSE). The dataset in `data/` is [CC BY 4.0](data/LICENSE.md).

Grok is a trademark of its respective owner and is named here only to identify the model under test.
