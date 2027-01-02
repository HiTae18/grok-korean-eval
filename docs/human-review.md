# Human review guide

How to review the `draft` items by hand. The unit of review is the pair: read both items, then make one decision.

## 1. Create a packet

```sh
uv run gke review-packet --out runs/review-packet.md
```

This writes every draft item to one Markdown file. To work on one category at a time, add `--category`:

```sh
uv run gke review-packet --category particles --out runs/review-particles.md
```

The categories are `grounded_facts`, `time_conditions`, `particles`, `honorifics`, `indirect_intent`, and `uncertainty`. `--category` takes one of them per command.

- `--out` is required. An existing file is never overwritten, so your notes are safe; choose a new name for each packet.
- `runs/` is ignored by Git. Do not commit packets.
- The packet shows the dataset's SHA-256. If the dataset has changed since, create a new packet before continuing.
- Each item shows the Korean rationale under 근거 and the English one under 근거 (영어).

## 2. Decide

Answer each prompt yourself before reading the answer and the rationales. Then check both items:

- [ ] **One defensible answer.** The prompt alone supports the marked answer, and neither of the other choices can reasonably be defended.
- [ ] **The rationales match.** Both the Korean and the English one argue for the marked answer and explain the wording that decides it.
- [ ] **Flip or hold is right.** In a flip pair the wording change alters the meaning and the answer. In a hold pair the meaning and the answer stay the same.
- [ ] **The Korean is natural.** A native speaker could say or write it in that situation.
- [ ] **No giveaways.** Choice length, tone, level of detail, or words repeated from the prompt do not reveal the answer.

Each pair in the packet has one set of checkboxes:

| Mark | When |
| --- | --- |
| 승인 (approve) | Every check passes for both items |
| 수정 필요 (needs changes) | Any check fails for either item, or you are not sure |
| Neither | Not reviewed yet |

## 3. Leave a note for 수정 필요

Write it under the checkboxes, one note per problem:

- **id**: the item id, or the pair id if the problem is in both items
- **Problem**: `answer`, `rationale`, `flip/hold`, `wording`, or `giveaway`, with a short reason
- **Suggestion**: the change you propose, or `unsure` if you have none

**Made-up example.** The id `example-000-a` is not in the dataset, and this is not a finding about any real item:

```markdown
- [ ] 승인
- [x] 수정 필요
  - id: example-000-a
  - Problem: giveaway - 정답인 B만 다른 선택지보다 두 배쯤 길다.
  - Suggestion: B에서 이유를 설명하는 부분을 빼고 길이를 맞춘다.
```

## 4. Update `review_status`

Ticking a box does not change the dataset. `review_status` is edited separately in `data/dataset.jsonl`:

- Change `draft` to `reviewed` only when a human reviewer has made that decision. An AI check or a passing `gke validate` is not a review.
- Change both items of a pair together, and only when both are approved. If either one needs changes, both stay `draft`.
- After a fix, a human reviews the whole pair again before it becomes `reviewed`.

Run `uv run gke validate` and `uv run pytest` after editing the dataset. The reviewed and draft counts are also fixed in `tests/test_dataset_invariants.py`, the README, and `docs/methodology.md`; update them in the same change.
