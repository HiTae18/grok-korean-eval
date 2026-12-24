"""Collection. Writes raw.jsonl and knows nothing about scoring."""

from collections.abc import Sequence
from itertools import cycle
from pathlib import Path
from typing import Literal, get_args

from pydantic import BaseModel, ConfigDict

from .schema import LETTERS, Item

Behavior = Literal["correct", "wrong", "malformed", "no_response"]
BEHAVIORS: tuple[Behavior, ...] = get_args(Behavior)


class RawRecord(BaseModel):
    model_config = ConfigDict(extra="forbid")

    item_id: str
    dataset_sha256: str
    mock: bool | None = None  # None means the file does not say
    model: str
    prompt: str
    response_text: str | None
    latency_ms: float | None = None  # None means not measured
    cost_usd: float | None = None


def build_prompt(item: Item) -> str:
    choices = "\n".join(f"{k}. {getattr(item.choices, k)}" for k in LETTERS)
    return f"{item.prompt_ko}\n\n{choices}\n\nA, B, C 중 정답 한 글자만 답하세요."


def mock_response(item: Item, behavior: Behavior) -> str | None:
    if behavior == "correct":
        return item.answer
    if behavior == "wrong":
        return next(letter for letter in LETTERS if letter != item.answer)
    if behavior == "malformed":
        return "잘 모르겠습니다."
    return None


def collect_mock(
    items: Sequence[Item],
    dataset_sha256: str,
    script: Sequence[Behavior],
    raw_path: Path,
) -> None:
    """Apply `script` to items in file order, repeating it when it runs out."""
    # Mode "x" refuses to overwrite an earlier collection.
    with raw_path.open("x", encoding="utf-8", newline="\n") as handle:
        for item, behavior in zip(items, cycle(script)):
            record = RawRecord(
                item_id=item.id,
                dataset_sha256=dataset_sha256,
                mock=True,
                model="mock",
                prompt=build_prompt(item),
                response_text=mock_response(item, behavior),
            )
            handle.write(record.model_dump_json() + "\n")
