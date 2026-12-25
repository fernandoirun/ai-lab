"""Answer questions from the files in docs/, naming the passages used."""
import sys
from functools import lru_cache
from pathlib import Path

from ailab import rag

DOCS = Path(__file__).parents[2] / "docs"


@lru_cache(maxsize=1)
def index() -> rag.Index:
    built, skipped = rag.Index.build([DOCS])
    for problem in skipped:
        print(f"skipped: {problem}", file=sys.stderr)
    return built


def answer(question: str, **options) -> rag.Answer:
    return rag.answer(index(), question, **options)


def run(question: str, **options) -> str:
    """The answer followed by its sources, as text."""
    result = answer(question, **options)
    sources = "".join(f"\n- {chunk.source}, {chunk.where}" for chunk in result.sources)
    return result.text + (f"\n\nSources:{sources}" if sources else "")


def main() -> None:
    print(run(" ".join(sys.argv[1:]) or sys.stdin.read()))


if __name__ == "__main__":
    main()
