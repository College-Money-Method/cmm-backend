"""The prompt lists aid pages only for colleges the counselor named, in this chat only."""

from __future__ import annotations

import uuid

import pytest

from src.assistant.counselor_college_pages import SECTION_HEADER, college_pages_section
from src.assistant.models import AssistantConversation, AssistantMessage
from src.colleges.models import College
from tests.assistant.counselor_test_support import make_counselor_factory

OWNER = uuid.uuid4()


@pytest.fixture
def db():
    with make_counselor_factory()() as session:
        session.add_all([
            _college("Purdue University - West Lafayette", "IN", "https://purdue.example/aid", "https://purdue.example/npc"),
            _college("Butler University", "IN", None, "https://butler.example/npc"),
            _college("Reed College", "OR", None, None),
            _college("Hidden College", "OR", "https://hidden.example/aid", None, hidden=True),
        ])
        session.commit()
        yield session


def _college(name, state, aid, npc, hidden=False):
    from datetime import UTC, datetime

    return College(
        id=uuid.uuid4(), name=name, name_key=name.lower(), state=state, region="Plains", control="private",
        financial_aid_url=aid, net_price_calculator_url=npc, hidden_at=datetime.now(UTC) if hidden else None,
    )


def _chat(db, owner, *messages, audience="counselor"):
    conv = AssistantConversation(id=uuid.uuid4(), audience=audience, local_user_id=owner, title="t")
    db.add(conv)
    db.add_all(AssistantMessage(conversation_id=conv.id, role="user", content=m) for m in messages)
    db.commit()
    return conv.id


def test_lists_the_named_colleges_pages(db):
    text = college_pages_section(db, "Does Purdue give merit aid? And Butler?", audience="counselor")
    assert text.splitlines() == [
        SECTION_HEADER,
        "- Purdue University - West Lafayette (IN): financial aid office: https://purdue.example/aid;"
        " net price calculator: https://purdue.example/npc",
        "- Butler University (IN): net price calculator: https://butler.example/npc",
    ]


def test_nothing_when_no_college_with_a_page_is_named(db):
    assert college_pages_section(db, "How does the FAFSA work?", audience="counselor") == ""
    assert college_pages_section(db, "Reed College aid?", audience="counselor") == ""  # no pages on file
    assert college_pages_section(db, "Hidden College aid?", audience="counselor") == ""  # hidden


def test_answer_to_which_college_uses_the_earlier_message(db):
    conv = _chat(db, OWNER, "What merit aid does Purdue give?")
    text = college_pages_section(db, "Yes, that one", audience="counselor", owner_id=OWNER, conversation_id=conv)
    assert "Purdue University" in text


def test_never_reads_someone_elses_chat(db):
    conv = _chat(db, uuid.uuid4(), "What merit aid does Purdue give?")
    assert college_pages_section(db, "that one", audience="counselor", owner_id=OWNER, conversation_id=conv) == ""
    family = _chat(db, OWNER, "Purdue?", audience="family")
    assert college_pages_section(db, "that one", audience="counselor", owner_id=OWNER, conversation_id=family) == ""
