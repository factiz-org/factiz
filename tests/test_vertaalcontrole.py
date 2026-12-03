"""Het nakijken van de bestaande vertalingen met Sonnet (PLAN #37.15)."""
from doublecheck import vertaalcontrole as vc
from doublecheck import weergave as wg


def test_only_the_exact_translation_that_was_checked_passes():
    v = {"a": {"ru": "текст"}, "b": {"ru": "новый"}, "c": {"ru": "x"}, "d": {"ru": "y"}}
    rijen = [{"nummer": "a", "oordelen": {"ru": {"oordeel": "gelijk", "sha": vc.sha("текст")}}},
             {"nummer": "b", "oordelen": {"ru": {"oordeel": "gelijk", "sha": vc.sha("старый")}}},
             {"nummer": "c", "oordelen": {"ru": {"oordeel": "verschil", "sha": vc.sha("x")}}},
             {"nummer": "d", "oordelen": {}}]
    assert vc.doorgelaten(rijen, v) == {"ru": {"a"}}


def test_the_text_is_that_of_the_current_method_and_the_latest_round():
    m = dict(zip(("versie", "model"), wg.METHODE["ru"].split("/")))
    a = [{"nummer": "a", "ronde": 1, "vertalingen": {"ru": "oud"}, **m}, {"nummer": "a", "ronde": 2, "vertalingen": {"ru": "nieuw"}, **m},
         {"nummer": "a", "ronde": 3, "vertalingen": {"ru": "ander"}, "versie": "weergave-v1", "model": "haiku"}]
    assert vc.teksten(a) == {"a": {"ru": "nieuw"}}


def test_a_language_opens_with_two_errors_and_stays_closed_with_three_or_unread():
    greep = [f"{i:03d}" for i in range(100)]
    bron = {nr: "km" if nr == "000" else "en" for nr in greep}
    def blad(fouten, n=100):
        return {"greep": {"ru": greep}, "labels": {"ru": {nr: "betekenisfout" if nr in fouten else "trouw" for nr in greep[:n]}}}
    assert vc.poort("ru", blad({"000"}), bron)[::2] == (True, frozenset({"km"}))
    assert vc.poort("ru", blad({"000", "001"}), bron)[::2] == (True, frozenset({"km"}))   # één Engelse fout op 99
    assert vc.poort("ru", blad({"001", "002"}), bron)[2] == frozenset({"en"})
    assert not vc.poort("ru", blad({"000", "001", "002"}), bron)[0]
    assert not vc.poort("ru", blad(set(), 99), bron)[0] and not vc.poort("ru", {}, {})[0]


def test_the_reading_sample_skips_what_was_read_before_and_is_fixed():
    door = {f"{i:04d}" for i in range(300)}
    eerder = {f"{i:04d}" for i in range(50)}
    g = vc.leesproef(door, eerder, "ru")
    assert len(g) == 100 and not set(g) & eerder and g == vc.leesproef(door, eerder, "ru")


def test_an_open_language_gives_only_what_passed_and_was_not_read_wrong():
    greep = [f"{i:03d}" for i in range(100)]
    v = {nr: {"ru": "текст " + nr, "uk": "x"} for nr in greep}
    rijen = [{"nummer": nr, "oordelen": {"ru": {"oordeel": "gelijk", "sha": vc.sha(v[nr]["ru"])},
                                         "uk": {"oordeel": "gelijk", "sha": vc.sha("x")}}} for nr in greep]
    blad = {"greep": {"ru": greep}, "labels": {"ru": {nr: "onzeker" if nr == "001" else "trouw" for nr in greep}}}
    bron = {nr: "km" if nr in ("001", "002") else "en" for nr in greep}
    uit, waarom = vc.vrij(rijen, v, blad, bron, frozenset({("ru", "005")}), {nr: "text" for nr in greep})
    assert set(uit) == {"ru"} and set(uit["ru"]) == set(greep) - {"001", "002", "005"}
    assert "0 van de 100" in waarom["uk"]


def test_a_suspect_translation_is_one_sonnet_or_the_text_itself_points_at():
    goed = {"tr": {"oordeel": "gelijk"}, "ru": {"oordeel": "gelijk"}}
    assert not vc.verdacht("tr", "x", "A man said", goed)
    assert vc.verdacht("tr", "x", "A man said", {"tr": {"oordeel": "klein"}})
    assert vc.verdacht("tr", "x", "A man said", {"tr": {"oordeel": "gelijk"}, "ja": {"oordeel": "verschil"}})
    assert vc.verdacht("tr", "x", "Claim: a man", goed) and not vc.verdacht("tr", "x", "Claimants said", goed)
    assert vc.verdacht("zh", "军用", "x", {}) and not vc.verdacht("zh", "軍用", "x", {})


def test_the_second_reading_decides_and_keeps_suspects_out():
    greep = [f"{i:03d}" for i in range(100)]
    v = {nr: {"tr": "metin"} for nr in [*greep, "900"]}
    rijen = [{"nummer": nr, "oordelen": {"tr": {"oordeel": "gelijk", "sha": vc.sha("metin")}}} for nr in greep]
    rijen.append({"nummer": "900", "oordelen": {"tr": {"oordeel": "klein", "sha": vc.sha("metin")}}})
    blad = {"greep": {"tr": greep}, "labels": {"tr": dict.fromkeys(greep, "betekenisfout")}}
    blad["rest"] = {"tr": {"greep": greep, "labels": dict.fromkeys(greep, "trouw")}}
    blad["labels"]["tr"] = {nr: "trouw" for nr in greep} | {"000": "betekenisfout"}
    uit, _ = vc.vrij(rijen, v, blad, dict.fromkeys(v, "en"), frozenset(), dict.fromkeys(v, "text"))
    assert set(uit["tr"]) == set(greep) - {"000"}
