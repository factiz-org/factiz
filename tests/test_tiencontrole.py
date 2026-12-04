"""Tien vertalingen in één vraag nakijken (PLAN #37.15)."""
from doublecheck import tiencontrole as tc


def test_every_item_is_numbered_and_only_the_wrong_ones_come_back():
    v = tc.verzoek([("A man", "Een man"), ("A dog", "Een kat")], "nl")["messages"][0]["content"]
    assert "[1] English: A man" in v and "[2] English: A dog\nDutch: Een kat" in v
    assert tc.lees('{"wrong": [{"item": 2, "note": "dog became  cat"}, {"item": 9, "note": "x"}]}', 2) == {2: "dog became cat"}
    assert tc.lees('{"wrong": []}', 2) == {}


def test_an_unreadable_answer_is_not_an_approval():
    assert tc.lees(None, 2) is None and tc.lees("onzin", 2) is None


def test_only_the_same_translation_that_passed_counts():
    from doublecheck import vertaalcontrole as vc

    rijen = [{"nummer": "a", "goed": True, "sha": vc.sha("x")}, {"nummer": "b", "goed": False, "sha": vc.sha("y")},
             {"nummer": "c", "goed": True, "sha": vc.sha("oud")}]
    assert tc.goedgekeurd(rijen, {"a": "x", "b": "y", "c": "nieuw"}) == {"a"}
