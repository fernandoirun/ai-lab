"""Read an invoice into fields, then let arithmetic decide whether a person must look."""
import json
import sys
from pathlib import Path

from ailab import ask, wrap

SCHEMA = {
    "type": "object",
    "properties": {
        "supplier": {"type": "string"},
        "number": {"type": "string"},
        "date": {"type": "string", "pattern": r"^\d{4}-\d{2}-\d{2}$"},
        "currency": {"type": "string", "minLength": 3, "maxLength": 3},
        "lines": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {"description": {"type": "string"}, "quantity": {"type": "number"},
                               "unit_price": {"type": "number"}, "amount": {"type": "number"}},
                "required": ["description", "quantity", "unit_price", "amount"],
            },
        },
        "subtotal": {"type": "number"},
        "tax": {"type": "number"},
        "total": {"type": "number"},
    },
    "required": ["supplier", "number", "date", "currency", "lines", "subtotal", "tax", "total"],
}

SYSTEM = (
    "Copy the fields of the invoice into the structure. Copy numbers exactly as printed, converting "
    "only the decimal comma to a point; do not fix sums that look wrong. Dates as YYYY-MM-DD."
)


def review(invoice: dict, cents: float = 0.02) -> list[str]:
    """Reasons a person should look at this invoice. Empty when the numbers agree."""
    reasons = []
    for line in invoice["lines"]:
        if abs(line["quantity"] * line["unit_price"] - line["amount"]) > cents:
            reasons.append(f"line '{line['description']}': quantity x price is not the amount")
    if abs(sum(line["amount"] for line in invoice["lines"]) - invoice["subtotal"]) > cents:
        reasons.append("the lines do not add up to the subtotal")
    if abs(invoice["subtotal"] + invoice["tax"] - invoice["total"]) > cents:
        reasons.append("subtotal plus tax is not the total")
    return reasons


def run(text: str, **options) -> dict:
    """The invoice fields plus `needs_review`, the list of reasons to show it to a person."""
    invoice = ask(wrap(text, "invoice"), system=SYSTEM, schema=SCHEMA, **options).data
    return {**invoice, "needs_review": review(invoice)}


def run_file(path: str, **options) -> dict:
    return run(Path(path).read_text(encoding="utf-8"), **options)


def main() -> None:
    print(json.dumps(run_file(sys.argv[1]), ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
