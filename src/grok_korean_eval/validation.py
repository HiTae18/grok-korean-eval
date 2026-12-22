"""Dataset loading and validation. Definitions: docs/methodology.md."""

import hashlib
import json
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from pathlib import Path

from pydantic import ValidationError

from .schema import LETTERS, Item

MIN_ITEMS_FOR_BALANCE = 12
MIN_SHARE = 0.20
MAX_SHARE = 0.50


@dataclass(frozen=True)
class Violation:
    where: str  # item id(s), or a line number when no id is available
    rule: str
    message: str

    def __str__(self) -> str:
        return f"[{self.where}] {self.rule}: {self.message}"


@dataclass
class ValidationResult:
    items: list[Item] = field(default_factory=list)
    violations: list[Violation] = field(default_factory=list)
    sha256: str = ""

    @property
    def ok(self) -> bool:
        return not self.violations

    @property
    def answer_counts(self) -> dict[str, int]:
        counts = Counter(item.answer for item in self.items)
        return {letter: counts[letter] for letter in LETTERS}

    @property
    def balance_enforced(self) -> bool:
        return len(self.items) >= MIN_ITEMS_FOR_BALANCE


def validate_file(path: Path) -> ValidationResult:
    data = path.read_bytes()
    # Line endings are normalized so the hash matches across platforms.
    sha256 = hashlib.sha256(data.replace(b"\r\n", b"\n")).hexdigest()
    try:
        text = data.decode("utf-8-sig")
    except UnicodeDecodeError as exc:
        return ValidationResult(
            violations=[Violation("file", "encoding", f"not valid UTF-8: {exc}")],
            sha256=sha256,
        )
    result = validate_text(text)
    result.sha256 = sha256
    return result


def validate_text(text: str) -> ValidationResult:
    result = ValidationResult()
    ids: list[str] = []
    # Pair membership comes from the raw records, so an item that fails the
    # schema does not also make its partner look orphaned.
    pairs: dict[str, list[tuple[str, Item | None]]] = defaultdict(list)

    # Not splitlines(): that also splits on U+2028, which JSON strings may hold.
    for number, line in enumerate(text.split("\n"), start=1):
        if not line.strip():
            continue
        where = f"line {number}"
        try:
            raw = json.loads(line)
        except json.JSONDecodeError as exc:
            result.violations.append(Violation(where, "json", str(exc)))
            continue
        if not isinstance(raw, dict):
            result.violations.append(Violation(where, "json", "expected an object"))
            continue
        if isinstance(raw.get("id"), str) and raw["id"].strip():
            where = raw["id"].strip()
            ids.append(where)

        item: Item | None = None
        try:
            item = Item.model_validate(raw)
            result.items.append(item)
        except ValidationError as exc:
            for error in exc.errors():
                loc = ".".join(str(part) for part in error["loc"])
                rule = "rationale" if loc.startswith("rationale_") else "schema"
                result.violations.append(
                    Violation(where, rule, f"{loc}: {error['msg']}")
                )
        if isinstance(raw.get("pair_id"), str) and raw["pair_id"].strip():
            pairs[raw["pair_id"].strip()].append((where, item))

    if not ids and not result.violations:
        result.violations.append(Violation("file", "empty", "dataset has no items"))

    for item_id, count in Counter(ids).items():
        if count > 1:
            result.violations.append(
                Violation(item_id, "duplicate_id", f"id appears {count} times")
            )
    for pair_id, members in pairs.items():
        result.violations.extend(_check_pair(pair_id, members))
    result.violations.extend(_check_balance(result))
    return result


def _check_pair(
    pair_id: str, members: list[tuple[str, Item | None]]
) -> list[Violation]:
    where = ", ".join(member_id for member_id, _ in members)

    def bad(message: str) -> Violation:
        return Violation(where, "pair", f"pair '{pair_id}' {message}")

    if len(members) != 2:
        return [bad(f"has {len(members)} item(s), expected exactly 2")]
    first, second = members[0][1], members[1][1]
    if first is None or second is None:
        return []  # already reported as a schema violation

    found = []
    if first.category != second.category:
        found.append(bad("mixes categories"))
    if first.prompt_ko == second.prompt_ko:
        found.append(bad("has two identical prompts"))
    if first.pair_type != second.pair_type:
        found.append(bad("mixes pair_type values"))
    elif first.pair_type == "flip":
        if first.answer_text == second.answer_text or first.answer == second.answer:
            found.append(bad("is flip, so correct letter and choice text must differ"))
    elif first.answer_text != second.answer_text:
        found.append(bad("is hold, so the correct choice text must be the same"))
    return found


def _check_balance(result: ValidationResult) -> list[Violation]:
    if not result.balance_enforced:
        return []
    total = len(result.items)
    found = []
    for letter, count in result.answer_counts.items():
        if not MIN_SHARE <= count / total <= MAX_SHARE:
            members = [i.id for i in result.items if i.answer == letter]
            found.append(
                Violation(
                    ", ".join(members) or "dataset",
                    "answer_distribution",
                    f"answer {letter} is {count}/{total}, "
                    f"allowed share is {MIN_SHARE:.0%} to {MAX_SHARE:.0%}",
                )
            )
    return found
