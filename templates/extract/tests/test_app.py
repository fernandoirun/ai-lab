from ailab import Scripted

from {{package}} import app

GOOD = {
    "supplier": "Ferretería del Norte S.L.", "number": "2026-0418", "date": "2026-03-14", "currency": "EUR",
    "lines": [{"description": "Wall plug 8 mm box", "quantity": 10, "unit_price": 3.2, "amount": 32.0},
              {"description": "Drill bit set", "quantity": 2, "unit_price": 18.5, "amount": 37.0},
              {"description": "Delivery", "quantity": 1, "unit_price": 12.0, "amount": 12.0}],
    "subtotal": 81.0, "tax": 17.01, "total": 98.01,
}


def test_an_invoice_that_adds_up_needs_no_review():
    assert app.run("...", provider=Scripted([GOOD]))["needs_review"] == []


def test_a_total_that_does_not_add_up_is_flagged_not_fixed():
    result = app.run("...", provider=Scripted([{**GOOD, "total": 108.01}]))
    assert result["total"] == 108.01 and result["needs_review"] == ["subtotal plus tax is not the total"]


def test_a_wrong_line_is_named():
    lines = [{**GOOD["lines"][0], "amount": 23.0}, *GOOD["lines"][1:]]
    reasons = app.review({**GOOD, "lines": lines})
    assert reasons[0].startswith("line 'Wall plug") and "the lines do not add up to the subtotal" in reasons


def test_a_date_in_the_wrong_format_is_sent_back_to_the_model():
    model = Scripted([{**GOOD, "date": "14/03/2026"}, GOOD])
    assert app.run("...", provider=model)["date"] == "2026-03-14"
    assert "date" in model.requests[1]["messages"][-1]["content"]
