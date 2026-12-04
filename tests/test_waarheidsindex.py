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
