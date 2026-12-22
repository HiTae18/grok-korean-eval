import json
import socket
from pathlib import Path

import pytest

SEED = Path(__file__).parent.parent / "data" / "dataset.jsonl"


@pytest.fixture(autouse=True)
def no_network(monkeypatch):
    def refuse(*args, **kwargs):
        raise AssertionError("tests must not use the network")

    monkeypatch.setattr(socket.socket, "connect", refuse)
    monkeypatch.setattr(socket, "getaddrinfo", refuse)


@pytest.fixture
def make_item():
    def _make(item_id="p1-a", pair_id="p1", **overrides):
        return {
            "id": item_id,
            "pair_id": pair_id,
            "pair_type": "flip",
            "category": "particles",
            "prompt_ko": f"질문 {item_id}",
            "choices": {"A": "가", "B": "나", "C": "다"},
            "answer": "A",
            "rationale_ko": "근거",
            "rationale_en": "reason",
            "review_status": "draft",
        } | overrides

    return _make


@pytest.fixture
def jsonl():
    return lambda rows: "\n".join(json.dumps(r, ensure_ascii=False) for r in rows)
