"""Een taal opnieuw vertaald: Engels met Haiku, de rest met Sonnet (PLAN #34.2bn, #37.15)."""
from doublecheck import opnieuwvertalen as ov
from doublecheck import weergave as wg

P = {"a": ("A man", "en"), "b": ("Un homme", "fr"), "c": ("A drug", "en")}


def test_english_goes_to_haiku_and_every_other_language_to_sonnet():
    assert ov.te_vragen([], "ar", P, set()) == {"a": "haiku", "b": "sonnet", "c": "haiku"}
    assert "a" not in ov.te_vragen([], "ar", P, {"a"})


def test_a_broken_haiku_answer_goes_once_to_sonnet_and_nothing_is_asked_twice():
    rijen = [{"nummer": "a", "model": "haiku", "vertaling": "رجل"}, {"nummer": "b", "model": "sonnet", "vertaling": ""},
             {"nummer": "c", "model": "haiku", "vertaling": "الإيفermectin"}]
    assert ov.te_vragen(rijen, "ar", P, set()) == {"c": "sonnet"}
    assert set(ov.goede(rijen, "ar", P)) == {"a"}


def test_a_long_claim_is_sent_whole_and_an_old_cut_off_translation_stays_off_the_site():
    lang = "x" * 1300 + " einde"
    assert "einde" in wg.verzoek(lang, "en", ["ar"], "haiku", wg.VERSIE_V6)["messages"][0]["content"]
    v, m = wg.METHODE["nl"].split("/")
    a = [{"nummer": nr, "bron": "en", "ronde": 1, "versie": v, "model": m, "vertalingen": {"nl": "tekst"}} for nr in "ab"]
    uit = wg.vrijgegeven(a, lambda t: (t == "nl", "", frozenset()), originelen={"a": lang, "b": "kort"})
    assert set(uit["nl"]) == {"b"}
    assert set(wg.voorlopige_vertalingen(a, {}, frozenset(), {"a": lang, "b": "kort"}, {"a", "b"})["nl"]) == {"b"}
