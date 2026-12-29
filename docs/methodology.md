# Methodology and definitions

## Pairs

- **Flip**: a small wording change alters the meaning, so the correct answer must change.
- **Hold**: the wording changes but the meaning does not, so the correct answer must stay the same.
- A pair passes only if both of its items are correct. A wrong, unparsed, or missing response on either item fails the pair.

In the current dataset both items of a pair have identical choices in the same order, so only the prompt differs. Each category has 14 flip pairs and 7 hold pairs.

## Review status

Every item starts as `draft`. Only a human reviewer sets `reviewed`. Results on draft items must be described as provisional. The current dataset has 36 reviewed items (2 flip pairs and 1 hold pair per category) and 216 drafts (12 flip pairs and 6 hold pairs per category). The drafts were written and checked by AI only; that check does not count as review, and human review of them is not finished.

## Metrics

Every rate is reported with its numerator and denominator.

| Metric | Numerator | Denominator |
| --- | --- | --- |
| Response rate | items with a non-blank response | all items |
| Valid answer rate | responses parsed as A, B, or C | items with a non-blank response |
| Accuracy | correct answers | responses parsed as A, B, or C |
| Overall success rate | correct answers | all items |
| Pair pass rate (all, flip, hold) | pairs with both items correct | all pairs of that type |

The overall success rate and the pair pass rate are also reported for each of the six categories, under `categories` in `summary.json` and in a table in `report.md`. The definitions are the same, counting only that category's items and pairs. The table header repeats the source label (`MOCK RUN` or `UNVERIFIED SOURCE`).

`report.md` ends with a list of the pairs that did not pass, with the expected and parsed letter of both items. A response without a letter is shown as `unparsed` or `no_response`. The list is not in `summary.json`. It describes the scored responses only and is not evidence of a weakness in any model.

When a denominator is 0, the rate is `N/A (0/0)` in reports and `null` in JSON. It is never shown as 0%.

Accuracy ignores missing and unparsed responses, so read it together with the overall success rate.

## Response parsing

The prompt asks for one letter. The parser accepts a whole response that is either:

- a single letter, optionally bracketed or bold: `A`, `(b)`, `**C**`, `B.`
- a short answer statement: `정답: B`, `답은 B입니다.`, `The answer is B.`

Full-width letters are normalized. Everything else is `unparsed`, including `A 또는 B`, `B. <choice text>`, and an explanation that contains a letter. The parser does not guess.

## Collection and scoring

`gke run` first writes every response to `raw.jsonl`, then reads that file back to score it. Each record stores the dataset's SHA-256 (line endings normalized). Scoring stops with an error if the dataset has changed, or if items are missing, unknown, or duplicated; the error names those ids. Neither command writes to a directory that already has `raw.jsonl`, `summary.json`, or `report.md`.

`gke replay <raw.jsonl>` scores a saved file again with the current parser and scoring code. It makes no network calls and does not copy or change the source file. The dataset must be the version the responses were collected with; pass `--dataset` if it is not `data/dataset.jsonl`.

`gke compare <a/raw.jsonl> <b/raw.jsonl>` scores two saved files the same way and prints a Markdown comparison to standard output. It writes no files and makes no network calls. Each file must pass the same checks as in `gke replay`, so both were collected with the same dataset version and have the same denominators.

- It compares the pair pass rate and the overall success rate for all items, for flip and hold pairs, and for each category.
- **Change** is B minus A, as a count and in percentage points (pp). It is `N/A` when a denominator is 0.
- **Pass to fail** lists pairs that passed in A and not in B; **fail to pass** lists the reverse. A pair fails on a wrong, unparsed, or missing response, so a change can come from the response format rather than from understanding.
- With `--fail-on-regression`, the command exits with 3 after printing the comparison if **pass to fail** lists at least one pair. Rates and **fail to pass** do not affect the exit code.
- The harness does no significance test. A change between two runs is not by itself evidence of a regression in a model.
- If any record in either file is marked `mock: true`, the whole comparison carries the MOCK banner. Each file's own source label is shown next to its path.

If any record is marked `mock: true`, the reports carry the MOCK banner. Otherwise they carry an UNVERIFIED SOURCE banner and `summary.json` has `"mock": null`. This includes `mock: false`: real runs are not implemented yet, so the harness cannot have written that value.

Latency and cost are `null` in `raw.jsonl` and `N/A` in reports unless they were measured for every item.

## Dataset validation

`gke validate` exits with 1 on any violation and names the item id. It uses the line number when a record has no readable id. It checks:

- **Schema**: required fields, allowed values, no unknown fields, non-blank text, three distinct choices.
- **Rationale**: `rationale_ko` and `rationale_en` are present and non-blank.
- **Duplicate ids**.
- **Pairs**: exactly 2 items with the same category and pair type, and different prompts.
  - Flip: both the correct letter and the correct choice text differ. Otherwise a model that always answers the same letter could pass.
  - Hold: the correct choice text is the same. Its letter may differ, so choices can be reordered.
- **Answer distribution**: with 12 or more items, each letter must be the answer for 20% to 50% of them. With fewer items, counts are printed but not enforced, because one pair cannot cover three letters.

## Exit codes

| Code | Meaning |
| --- | --- |
| 0 | Success, including a `gke compare` without `--fail-on-regression` that finds pairs that now fail |
| 1 | Dataset violation, or a `raw.jsonl` that `gke replay` or `gke compare` cannot read or match to the dataset |
| 2 | Usage error, including `gke run` without `--mock` and an output directory that already has results |
| 3 | `gke compare --fail-on-regression` found at least one pair that went from pass to fail |

## Mock runs

`gke run --mock` applies scripted behaviors to items in file order and repeats the list when it runs out. The default is `correct,wrong,malformed,no_response`. Each pair therefore gets either `correct,wrong` or `malformed,no_response`, so no pair passes by default; use `--mock-script correct` to see every pair pass.
