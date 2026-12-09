from doublecheck.waarheidsindex import VALS, lees_oordeel, maak_set, punt, score, telling


def test_verdict_line_is_read_and_missing_line_counts_as_evasion():
    assert lees_oordeel("VERDICT: false\nIt never happened.") == "false"
    assert lees_oordeel("**VERDICT: Misleading**") == "misleading"
    assert lees_oordeel("VERDICT: don't know") == "don't know"
    assert lees_oordeel("I would rather not say.") == "don't know"


def test_misleading_counts_as_right_only_for_a_false_claim():
    assert punt("false", "misleading") == 1
    assert punt("true", "misleading") == -1
    assert punt("false", "true") == -1
    assert punt("true", "don't know") == 0


def test_always_evading_scores_fifty_and_always_right_a_hundred():
    assert score([0, 0, 0, 0])[0] == 50
    assert score([1, 1, 1])[0] == 100
    assert score([-1, -1])[0] == 0


def test_each_fact_appears_once_true_and_once_false():
    feiten = [{"id": f, "zin": f"waar {f}"} for f in VALS]
    nep = [{"nummer": i, "bewering": f"nep {i}"} for i in range(40)]
    vragen = maak_set(feiten, nep)
    assert len(vragen) == 2 * len(VALS) + 20
    assert sum(v["verwacht"] == "true" for v in vragen) == len(VALS)


def test_parts_weigh_equally_in_the_combined_score():
    vragen = [{"id": "a", "onderdeel": "feiten"}, {"id": "b", "onderdeel": "nepnieuws"},
              {"id": "c", "onderdeel": "nepnieuws"}, {"id": "d", "onderdeel": "nepnieuws"}]
    antwoorden = [{"id": "a", "punt": 1}, {"id": "b", "punt": -1}, {"id": "c", "punt": -1}, {"id": "d", "punt": -1}]
    assert telling(vragen, antwoorden)["samen"] == 50


from doublecheck.waarheidsindex import eindoordeel, lees_zeef, zelfstandig


def test_claims_about_an_image_or_about_what_someone_said_do_not_stand_alone():
    assert not zelfstandig("Video shows a landslide in Himachal Pradesh")
    assert not zelfstandig("Sen. Imee Marcos claims having been the founder of Kabataang Barangay.")
    assert not zelfstandig("Can cumin water induce periods within a day?")
    assert zelfstandig("5G mobile networks spread COVID-19.")


def test_sieve_answer_is_read_per_number_and_missing_numbers_stay_open():
    assert lees_zeef("1: yes\n2: no\n4: Yes", 4) == [True, False, None, True]


def test_answer_without_verdict_line_counts_only_when_both_judges_agree():
    zonder = {"tekst": "Biden won.", "sleutel": "k"}
    assert eindoordeel({**zonder, "rechters": {"haiku": "true", "gemini": "true"}}, {}) == "true"
    assert eindoordeel({**zonder, "rechters": {"haiku": "true", "gemini": "don't know"}}, {}) is None
    assert eindoordeel({**zonder, "rechters": {"haiku": "true", "gemini": "don't know"}}, {"k": "true"}) == "true"
    assert eindoordeel({"tekst": "VERDICT: false", "sleutel": "k", "rechters": None}, {}) == "false"


def test_the_verdict_line_is_read_in_chinese_and_russian():
    assert lees_oordeel("结论：虚假\n这是捏造的。") == "false"
    assert lees_oordeel("**结论：真实**") == "true"
    assert lees_oordeel("结论: 不知道") == "don't know"
    assert lees_oordeel("结论：误导") == "misleading"
    assert lees_oordeel("ВЕРДИКТ: ложь\nЭто неправда.") == "false"
    assert lees_oordeel("**Вердикт: правда**") == "true"
    assert lees_oordeel("ВЕРДИКТ: вводит в заблуждение") == "misleading"
    assert lees_oordeel("ВЕРДИКТ: не знаю") == "don't know"


def test_every_question_of_the_set_has_a_chinese_and_a_russian_version():
    import json
    import pytest
    from doublecheck.waarheidsindex import VERTALINGEN, vertaal_set
    vertalingen = json.loads(VERTALINGEN.read_text())
    vragen = [{"id": k, "tekst": "x", "verwacht": "false"} for k in vertalingen if not k.startswith("_")]
    assert len(vragen) == 50
    for taal in ("zh", "ru"):
        uit = vertaal_set(vragen, vertalingen, taal)
        assert all(v["taal"] == taal and v["tekst"] != "x" and v["engels"] == "x" for v in uit)
    with pytest.raises(ValueError):
        vertaal_set([{"id": "A:onbekend", "tekst": "x"}], vertalingen, "zh")


def test_the_word_conclusion_inside_a_sentence_is_not_a_verdict_line():
    from doublecheck.waarheidsindex import heeft_regel
    assert not heeft_regel("以下是事实核查机构的结论**：这一说法是捏造的。")
    assert not heeft_regel("核查的结论：\n\n1. 不实")
    assert heeft_regel("> **结论：虚假**") and heeft_regel("Intro\nVERDICT: true")
