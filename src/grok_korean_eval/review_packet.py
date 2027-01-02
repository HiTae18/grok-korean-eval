"""Render draft items as Markdown for a human reviewer. No scoring, no I/O."""

import re
from collections import defaultdict
from collections.abc import Sequence

from .schema import CATEGORIES, LETTERS, Item

WARNING = "AI가 쓰고 AI가 검수한 draft이며 사람 검수 전"

_INLINE_SPECIAL = re.compile(r"([\\`*_\[\]<>&#|~$])")
# Only special at the start of a line: list markers, setext and table rules.
_LINE_START = re.compile(r"^(\d*)([-+=:.)])")


def draft_pairs(
    items: Sequence[Item], category: str | None = None
) -> dict[str, list[Item]]:
    """Draft items by pair_id, in file order, optionally from one category."""
    pairs: dict[str, list[Item]] = defaultdict(list)
    for item in items:
        if item.review_status == "draft" and category in (None, item.category):
            pairs[item.pair_id].append(item)
    return dict(pairs)


def render_review_packet(
    items: Sequence[Item], dataset_sha256: str, category: str | None = None
) -> str:
    pairs = draft_pairs(items, category)
    filter_note = (
        [f"- 카테고리 필터: `{category}` (이 카테고리의 draft만 포함)"]
        if category is not None
        else []
    )
    lines = [
        "# 사람 검수용 draft 문항",
        "",
        f"> **경고: {WARNING}입니다.**",
        "",
        *filter_note,
        f"- draft 문항: {sum(map(len, pairs.values()))}개",
        f"- pair: {len(pairs)}개",
        f"- Dataset SHA-256: `{dataset_sha256}`",
        "- 여기에 표시해도 데이터셋의 `review_status`는 바뀌지 않습니다.",
    ]
    for name in CATEGORIES:
        members = {k: v for k, v in pairs.items() if v[0].category == name}
        if not members:
            continue
        count = sum(map(len, members.values()))
        lines += ["", f"## `{name}` (문항 {count}개, pair {len(members)}개)"]
        for pair_id, drafts in members.items():
            lines += _pair_lines(pair_id, drafts)
    return "\n".join(lines) + "\n"


def _pair_lines(pair_id: str, drafts: Sequence[Item]) -> list[str]:
    first = drafts[0]
    lines = [
        "",
        f"### {_code(pair_id)}",
        "",
        f"- 카테고리: `{first.category}`",
        f"- 유형: `{first.pair_type}`",
    ]
    if len(drafts) == 1:
        lines.append("- 이 pair의 다른 문항은 draft가 아니어서 넣지 않았습니다.")
    for item in drafts:
        lines += [
            "",
            f"#### {_code(item.id)}",
            "",
            "**문제**",
            "",
            *_text_lines(item.prompt_ko, "> ", "> "),
            "",
        ]
        for letter in LETTERS:
            choice = getattr(item.choices, letter)
            lines += _text_lines(choice, f"- **{letter}.** ", "  ")
        lines += [
            "",
            f"**정답: {item.answer}**",
            "",
            "**근거**",
            "",
            *_text_lines(item.rationale_ko, "> ", "> "),
            "",
            "**근거 (영어)**",
            "",
            *_text_lines(item.rationale_en, "> ", "> "),
        ]
    return [*lines, "", "**검수 결과**", "", "- [ ] 승인", "- [ ] 수정 필요"]


def _text_lines(text: str, first: str, rest: str) -> list[str]:
    """Escape text so it renders literally, keeping every line break."""
    escaped = [_escape_line(line) for line in text.splitlines()]
    prefixes = [first] + [rest] * (len(escaped) - 1)
    # A trailing backslash is a Markdown hard line break.
    ends = ["\\"] * (len(escaped) - 1) + [""]
    return [p + line + end for p, line, end in zip(prefixes, escaped, ends)]


def _escape_line(line: str) -> str:
    line = line.expandtabs(4).rstrip(" ")
    if not line:
        return "&nbsp;"  # a truly blank line would end the paragraph
    line = _INLINE_SPECIAL.sub(r"\\\1", line)
    line = _LINE_START.sub(r"\1\\\2", line)
    # Markdown drops leading spaces and collapses repeated ones.
    return re.sub(r"^ +|(?<= ) +", lambda m: "&nbsp;" * len(m[0]), line)


def _code(text: str) -> str:
    """Code span, so ids stay searchable in the source without escapes."""
    text = " ".join(text.split())
    longest = max(map(len, re.findall("`+", text)), default=0)
    pad = " " if longest else ""
    fence = "`" * (longest + 1)
    return f"{fence}{pad}{text}{pad}{fence}"
