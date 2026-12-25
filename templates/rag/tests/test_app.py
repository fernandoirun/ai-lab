from ailab import Scripted

from {{package}} import app


def test_search_finds_the_right_passage_without_a_model():
    best, _ = app.index().search("how many days to return a product")[0]
    assert (best.source, best.where) == ("returns.md", "Time limit")


def test_the_answer_names_its_sources():
    model = Scripted([{"found": True, "answer": "30 days from delivery.", "sources": [1]}])
    result = app.answer("How long do I have to return something?", provider=model)
    assert result.found and result.sources[0].source == "returns.md"
    assert "Sources:" in app.run("How long do I have to return something?",
                                 provider=Scripted([{"found": True, "answer": "30 days.", "sources": [1]}]))


def test_an_answer_with_no_real_source_is_thrown_away():
    model = Scripted([{"found": True, "answer": "Returns take 90 days.", "sources": [42]}])
    assert app.answer("How long do I have to return something?", provider=model).found is False


def test_a_question_the_documents_do_not_cover_never_reaches_the_model():
    silent = Scripted([])
    result = app.answer("zxqv wkjh", provider=silent)
    assert result.found is False and silent.requests == []


def test_passages_reach_the_model_marked_as_outside_text():
    model = Scripted([{"found": True, "answer": "Free over 60 euros.", "sources": [1]}])
    app.answer("How much does standard delivery cost?", provider=model)
    assert model.requests[0]["messages"][0]["content"].startswith("<untrusted")
