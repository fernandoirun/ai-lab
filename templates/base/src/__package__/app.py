"""Sort an incoming message: what it is about, how urgent, and whether a person must look."""
import json
import sys

from ailab import ask, wrap

SCHEMA = {
    "type": "object",
    "properties": {
        "category": {"enum": ["billing", "technical", "account", "other"]},
        "urgency": {"enum": ["low", "normal", "high"]},
        "summary": {"type": "string", "maxLength": 200},
        "needs_human": {"type": "boolean"},
    },
    "required": ["category", "urgency", "summary", "needs_human"],
}

SYSTEM = (
    "You sort messages sent to a support desk. Read the message and fill in the fields. "
    "Set needs_human to true when money has to be returned, when the person is angry, "
    "or when you are not sure about the category. Write the summary in the language of the message."
)


def run(message: str, **options) -> dict:
    """The checked fields for one message. Raises ailab.LabError if no valid answer comes back."""
    return ask(wrap(message, "customer message"), system=SYSTEM, schema=SCHEMA, model="fast", **options).data


def main() -> None:
    message = " ".join(sys.argv[1:]) or sys.stdin.read()
    print(json.dumps(run(message), ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
