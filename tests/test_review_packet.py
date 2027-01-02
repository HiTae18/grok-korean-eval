"""All datasets here are synthetic and exist only in tmp_path."""

import hashlib

import pytest
from typer.testing import CliRunner

from grok_korean_eval.cli import app
from grok_korean_eval.review_packet import WARNING

runner = CliRunner()


@pytest.fixture
def pair(make_item):
    def _pair(pair_id, first=None, **both):
        """A flip pair; `first` overrides fields of the first item only."""
        return [
            make_item(f"{pair_id}-a", pair_id, **(both | (first or {}))),
            make_item(f"{pair_id}-b", pair_id, answer="B", **both),
        ]

    return _pair


@pytest.fixture
def packet(tmp_path, jsonl):
    def _packet(rows, out=tmp_path / "packet.md", *options):
        dataset = tmp_path / "dataset.jsonl"
        dataset.write_text(jsonl(rows), encoding="utf-8")
        args = ["review-packet", str(dataset), "--out", str(out), *options]
        return runner.invoke(app, args), out

    return _packet


def read(packet_result):
    result, out = packet_result
    assert result.exit_code == 0, result.output
    return out.read_bytes().decode("utf-8")


def test_only_drafts_are_included(packet, pair):
    text = read(packet([*pair("old", review_status="reviewed"), *pair("new")]))
    assert "`new-a`" in text and "`new-b`" in text
    assert "old" not in text
    head = text.partition("\n## ")[0]
    assert WARNING in head
    assert "- draft 문항: 2개\n- pair: 1개\n" in head


def test_half_reviewed_pair_keeps_only_the_draft(packet, pair):
    text = read(packet(pair("p1", first={"review_status": "reviewed"})))
    assert "p1-a" not in text and "`p1-b`" in text
    assert "- draft 문항: 1개\n- pair: 1개\n" in text
    assert "다른 문항은 draft가 아니어서" in text


def test_no_drafts(packet, pair):
    text = read(packet(pair("p1", review_status="reviewed")))
    assert "- draft 문항: 0개\n- pair: 0개\n" in text
    assert "\n## " not in text


def test_pairs_are_grouped_by_category_with_checkboxes(packet, pair):
    p1, p2 = pair("p1"), pair("p2")
    u1 = pair("u1", category="uncertainty")
    # Interleaved in the file, so the grouping is not only the file order.
    text = read(packet([u1[0], p1[0], p2[0], u1[1], p1[1], p2[1]]))
    headings = [line for line in text.splitlines() if line.startswith("##")]
    assert headings == [
        "## `particles` (문항 4개, pair 2개)",
        *("### `p1`", "#### `p1-a`", "#### `p1-b`"),
        *("### `p2`", "#### `p2-a`", "#### `p2-b`"),
        "## `uncertainty` (문항 2개, pair 1개)",
        *("### `u1`", "#### `u1-a`", "#### `u1-b`"),
    ]
    sections = text.split("\n### ")[1:]
    assert len(sections) == 3
    for section in sections:
        assert section.count("- [ ] 승인\n- [ ] 수정 필요\n") == 1
        assert section.count("- [ ]") == 2


def test_pair_shows_every_field(packet, pair):
    text = read(packet(pair("p1", first={"rationale_ko": "첫 근거"})))
    assert "- 카테고리: `particles`\n- 유형: `flip`\n" in text
    first, second = text.split("\n#### ")[1:]
    for body, name, answer, rationale in (
        (first, "p1-a", "A", "첫 근거"),
        (second, "p1-b", "B", "근거"),
    ):
        assert f"\n> 질문 {name}\n" in body
        assert "\n- **A.** 가\n- **B.** 나\n- **C.** 다\n" in body
        assert f"\n**정답: {answer}**\n" in body
        assert f"**근거**\n\n> {rationale}\n" in body


@pytest.mark.parametrize("options", [(), ("--category", "particles")])
def test_english_rationale_follows_the_korean_one(packet, pair, tmp_path, options):
    first = {"rationale_ko": "첫 근거", "rationale_en": "First *reason*\nsecond line"}
    second = {"rationale_ko": "둘째 근거", "rationale_en": "Other reason"}
    rows = pair("p1", first=first, **second)
    text = read(packet(rows, tmp_path / "p.md", *options))
    bodies = text.split("\n#### ")[1:]
    assert len(bodies) == 2
    for body, korean, english in (
        (bodies[0], "첫 근거", "First \\*reason\\*\\\n> second line"),
        (bodies[1], "둘째 근거", "Other reason"),
    ):
        assert f"**근거**\n\n> {korean}\n\n**근거 (영어)**\n\n> {english}\n" in body
        assert body.count("**근거 (영어)**") == 1


def test_special_characters_and_line_breaks_survive(packet, pair):
    first = {
        "prompt_ko": "첫 줄 *강조* <b>태그</b>\r\n\n# 제목\n- 목록\n1. 번호\n===\n    들여  쓰기",
        "choices": {"A": "가 | `코드`", "B": "[나](x)\n+ 둘째", "C": "~다~ \\ &lt; $x$"},
        "rationale_ko": "앞\u2028```뒤",
    }
    text = read(packet(pair("p1", first=first)))
    assert (
        "> 첫 줄 \\*강조\\* \\<b\\>태그\\</b\\>\\\n"
        "> &nbsp;\\\n"
        "> \\# 제목\\\n"
        "> \\- 목록\\\n"
        "> 1\\. 번호\\\n"
        "> \\===\\\n"
        "> &nbsp;&nbsp;&nbsp;&nbsp;들여 &nbsp;쓰기\n"
    ) in text
    assert (
        "- **A.** 가 \\| \\`코드\\`\n"
        "- **B.** \\[나\\](x)\\\n"
        "  \\+ 둘째\n"
        "- **C.** \\~다\\~ \\\\ \\&lt; \\$x\\$\n"
    ) in text
    assert "> 앞\\\n> \\`\\`\\`뒤\n" in text
    assert "\r" not in text


def test_existing_file_is_not_overwritten(packet, pair, tmp_path):
    out = tmp_path / "used.md"
    out.write_bytes("사람이 쓴 메모\r\n".encode())
    result, _ = packet(pair("p1"), out)
    assert result.exit_code == 2
    assert "already exists; choose another --out." in result.output
    assert out.read_bytes() == "사람이 쓴 메모\r\n".encode()


def test_invalid_dataset_writes_nothing(packet, make_item):
    result, out = packet([make_item()])
    assert result.exit_code == 1
    assert not out.exists()


@pytest.fixture
def mixed(pair):
    return [
        *pair("p1"),
        *pair("p2", first={"review_status": "reviewed"}),
        *pair("p3", review_status="reviewed"),
        *pair("u1", category="uncertainty"),
        *pair("h1", category="honorifics", review_status="reviewed"),
    ]


def test_category_keeps_only_its_drafts(packet, mixed, tmp_path):
    result, out = packet(mixed, tmp_path / "p.md", "--category", "particles")
    text = read((result, out))
    headings = [line for line in text.splitlines() if line.startswith("##")]
    assert headings == [
        "## `particles` (문항 3개, pair 2개)",
        *("### `p1`", "#### `p1-a`", "#### `p1-b`"),
        *("### `p2`", "#### `p2-b`"),
    ]
    assert text.count("- [ ] 승인\n- [ ] 수정 필요\n") == 2
    assert "3 draft items, 2 pairs" in " ".join(result.output.split())


def test_category_header_counts_after_the_filter(packet, mixed, jsonl, tmp_path):
    text = read(packet(mixed, tmp_path / "p.md", "--category", "particles"))
    sha256 = hashlib.sha256(jsonl(mixed).encode()).hexdigest()
    assert text.partition("\n## ")[0] == (
        "# 사람 검수용 draft 문항\n\n"
        f"> **경고: {WARNING}입니다.**\n\n"
        "- 카테고리 필터: `particles` (이 카테고리의 draft만 포함)\n"
        "- draft 문항: 3개\n"
        "- pair: 2개\n"
        f"- Dataset SHA-256: `{sha256}`\n"
        "- 여기에 표시해도 데이터셋의 `review_status`는 바뀌지 않습니다.\n"
    )


def test_category_with_only_reviewed_items_is_an_empty_packet(packet, mixed, tmp_path):
    text = read(packet(mixed, tmp_path / "h.md", "--category", "honorifics"))
    assert "- draft 문항: 0개\n- pair: 0개\n" in text
    assert "\n## " not in text


# A made-up name, a real category that this dataset does not use, and a blank.
@pytest.mark.parametrize("category", ["nonexistent", "grounded_facts", ""])
def test_category_not_in_dataset_writes_nothing(packet, mixed, tmp_path, category):
    out = tmp_path / "new" / "x.md"
    result, _ = packet(mixed, out, "--category", category)
    assert result.exit_code == 2
    assert "no items in category" in result.output
    assert not out.parent.exists()


def test_category_keeps_the_other_exit_codes(packet, mixed, make_item, tmp_path):
    out = tmp_path / "used.md"
    out.write_bytes(b"notes")
    result, _ = packet(mixed, out, "--category", "particles")
    assert result.exit_code == 2
    assert "already exists; choose another --out." in result.output
    assert out.read_bytes() == b"notes"
    result, out = packet([make_item()], tmp_path / "x.md", "--category", "nonexistent")
    assert result.exit_code == 1
    assert not out.exists()


def test_without_category_every_draft_is_included(packet, mixed):
    text = read(packet(mixed))
    assert "- draft 문항: 5개\n- pair: 3개\n" in text
    assert "`u1-a`" in text and "`p1-a`" in text
    assert "카테고리 필터" not in text


def test_out_is_required():
    assert runner.invoke(app, ["review-packet"]).exit_code == 2
