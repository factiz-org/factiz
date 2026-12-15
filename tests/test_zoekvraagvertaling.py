"""De zoekvraag in elke open taal (PLAN #37.32, 2a): alleen een heel vertaalde vraag in de goede taal telt, en ze gaan pas in
de uitgave na een leesproef die de lat haalt."""

import json

from doublecheck import zoekvraagvertaling as z

ITEMS = [{"pagina": "a" * 16, "taal": "ru", "van": "en", "van_vraag": "Can soursop replace chemotherapy?",
          "vraag": "Can soursop replace chemotherapy?", "onderwerp": "Soursop and chemotherapy"}]


def _antwoord(vraag, onderwerp, nr=1):
    return json.dumps({"antwoorden": [{"nr": nr, "vraag": vraag, "onderwerp": onderwerp}]})


def test_a_whole_question_in_the_target_language_is_kept():
    assert z.lees(_antwoord("Может ли гуанабана заменить химиотерапию?", "Гуанабана и химиотерапия"), "ru", ITEMS) == [
        {"vraag": "Может ли гуанабана заменить химиотерапию?", "onderwerp": "Гуанабана и химиотерапия"}]


def test_no_question_mark_a_wrong_language_or_a_missing_number_gives_nothing():
    assert z.lees(_antwoord("Может ли гуанабана заменить химиотерапию.", "Гуанабана"), "ru", ITEMS) == [None]
    assert z.lees(_antwoord("Can soursop replace chemotherapy?", "Soursop"), "ru", ITEMS) == [None]
    assert z.lees(_antwoord("Может ли гуанабана заменить химиотерапию?", "Гуанабана", nr=2), "ru", ITEMS) == [None]
    assert z.lees("geen json", "ru", ITEMS) == [None]


def test_a_word_in_two_scripts_is_refused_but_japanese_and_names_in_latin_stay():
    assert not z.schrift_heel("هل قال سوامي فيفيكانanda")
    assert z.schrift_heel("Получила ли семья Debbie Mucarsel-Powell") and z.schrift_heel("COVID-19を")
    assert z.schrift_heel("ノルドストリームとバイデン氏")


def test_the_gate_opens_only_on_enough_reading_within_the_bar_and_on_the_answer_as_it_stands(tmp_path):
    antwoorden = [{"pagina": f"{i:016x}", "taal": "nl", "van_vraag": "Q?", "vraag": f"Vraag {i}?", "onderwerp": "o",
                   "versie": z.VERSIE} for i in range(100)]
    labels = {f"{a['pagina']}|nl": {"vraag": a["vraag"], "onderwerp": "o", "label": "goed"} for a in antwoorden}
    pad = tmp_path / "labels.json"
    pad.write_text(json.dumps({"labels": labels}))
    assert z.poort(antwoorden, pad)[0]
    for i in range(z.MAX_FOUT + 1):
        labels[f"{i:016x}|nl"]["label"] = "fout"
    pad.write_text(json.dumps({"labels": labels}))
    assert not z.poort(antwoorden, pad)[0]
    labels = {k: {**v, "label": "goed"} for k, v in labels.items()}
    labels[f"{0:016x}|nl"]["vraag"] = "Iets anders?"          # een label hoort bij de vraag zoals ze nu luidt
    for i in range(1, 6):
        labels[f"{i:016x}|nl"]["label"] = None
    pad.write_text(json.dumps({"labels": labels}))
    assert not z.poort(antwoorden, pad)[0]
    assert z.geldig(antwoorden, tmp_path / "geen.json") == ({}, "nog niets gelezen")
