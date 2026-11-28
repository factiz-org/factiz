"""De meting per maand of AI-assistenten Factiz noemen (B95, REQUIREMENTS G5)."""
import pytest

from doublecheck import geometing as gm


def test_a_plain_mention_counts_as_named_but_not_as_a_link():
    uit = gm.beoordeel("According to Factiz, this was checked by AFP.", [])
    assert uit == {"genoemd": True, "link": False}


def test_a_link_to_factiz_counts_even_without_the_name_in_the_text():
    uit = gm.beoordeel("This was debunked.", ["https://www.factiz.org/nl/fact-checks/abc/"])
    assert uit == {"genoemd": True, "link": True}


def test_a_word_that_only_contains_the_letters_is_not_a_mention():
    assert gm.beoordeel("The factizer said so.", ["https://notfactiz.org/x"]) == {"genoemd": False, "link": False}


def test_every_language_has_its_own_general_questions_and_claim_form():
    for taal in gm.TALEN:
        assert len(gm.ALGEMEEN[taal]) == gm.N_ALGEMEEN
        assert "{bewering}" in gm.BEWERINGVORM[taal]


def test_the_question_set_is_twenty_questions_in_five_languages():
    kandidaten = {t: [{"nummer": f"{t}{i:014d}", "bewering": f"Bewering {t} {i} " + "x" * 50} for i in range(10)]
                  for t in gm.TALEN}
    vragen = gm.maak_vragen(kandidaten, zaad="proef")
    assert len(vragen) == 20 and {v["taal"] for v in vragen} == set(gm.TALEN)
    assert len({v["id"] for v in vragen}) == 20
    # dezelfde zaad geeft dezelfde set, want de meting vergelijkt maanden
    assert vragen == gm.maak_vragen(kandidaten, zaad="proef")


def test_the_question_set_is_never_overwritten(tmp_path):
    pad = tmp_path / "vragen.json"
    pad.write_text("{}", encoding="utf-8")
    with pytest.raises(SystemExit):
        gm.schrijf_vragen([], pad)


def test_a_claim_that_gives_away_the_verdict_or_describes_a_post_is_not_asked():
    assert gm.te_typen("De aarde is plat en NASA weet het")
    assert not gm.te_typen("El Salvador entrega becas: #Falso")
    assert not gm.te_typen("Post on Facebook claiming to show a plane")
    assert not gm.te_typen("post on Facebook shows a plane")
