"""Dataset schema."""

from typing import Annotated, Literal, get_args

from pydantic import BaseModel, ConfigDict, StringConstraints, model_validator

Letter = Literal["A", "B", "C"]
LETTERS: tuple[Letter, ...] = ("A", "B", "C")
PairType = Literal["flip", "hold"]
Category = Literal[
    "grounded_facts",
    "time_conditions",
    "particles",
    "honorifics",
    "indirect_intent",
    "uncertainty",
]
CATEGORIES: tuple[Category, ...] = get_args(Category)
NonBlank = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1)]


class Choices(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    A: NonBlank
    B: NonBlank
    C: NonBlank

    @model_validator(mode="after")
    def _distinct(self) -> "Choices":
        if len({self.A, self.B, self.C}) != 3:
            raise ValueError("choices must be distinct")
        return self


class Item(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    id: NonBlank
    pair_id: NonBlank
    pair_type: PairType
    category: Category
    prompt_ko: NonBlank
    choices: Choices
    answer: Letter
    rationale_ko: NonBlank
    rationale_en: NonBlank
    review_status: Literal["draft", "reviewed"]

    @property
    def answer_text(self) -> str:
        return getattr(self.choices, self.answer)
