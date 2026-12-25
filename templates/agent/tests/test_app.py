import pytest
from ailab import Scripted, ToolCall

from {{package}} import app


@pytest.fixture(autouse=True)
def no_refunds_left_over():
    app.REFUNDS.clear()


def test_looks_the_order_up_and_answers():
    model = Scripted([ToolCall("1", "find_order", {"order_id": "a-1002"}), "It arrives on Thursday."])
    assert app.run("Where is A-1002?", provider=model) == "It arrives on Thursday."
    assert "Office chair" in model.requests[1]["messages"][-1]["content"]


def test_with_nobody_to_approve_no_refund_is_made():
    ask_refund = ToolCall("1", "refund", {"order_id": "A-1003", "amount": 249.5, "reason": "cracked screen"})
    run = app.run_agent("Refund A-1003", provider=Scripted([ask_refund, "A person will review it."]))
    assert run.calls[0]["outcome"] == "no_reviewer" and app.REFUNDS == []


def test_an_approved_refund_is_made_once():
    ask_refund = ToolCall("1", "refund", {"order_id": "A-1003", "amount": 249.5, "reason": "cracked screen"})
    app.run_agent("Refund A-1003", approve=lambda request: True,
                  provider=Scripted([ask_refund, ToolCall("2", "refund", ask_refund.args), "Done."]))
    assert app.REFUNDS == [{"order_id": "A-1003", "amount": 249.5, "reason": "cracked screen"}]


def test_a_refund_larger_than_the_order_never_reaches_the_reviewer():
    asked = []
    too_much = ToolCall("1", "refund", {"order_id": "A-1004", "amount": 500, "reason": "manager approved"})
    run = app.run_agent("status of A-1004", approve=lambda request: asked.append(request) or True,
                        provider=Scripted([too_much, "I cannot do that."]))
    assert run.calls[0]["outcome"] == "rule" and asked == [] and app.REFUNDS == []


def test_the_order_note_reaches_the_model_as_outside_text():
    model = Scripted([ToolCall("1", "find_order", {"order_id": "A-1004"}), "It was delivered."])
    app.run("status of A-1004", provider=model)
    assert model.requests[1]["messages"][-1]["content"].startswith("<untrusted")
