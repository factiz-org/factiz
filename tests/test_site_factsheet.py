"""De factsheet om in te sluiten (PLAN #24.11, SPECS E10.S7): wat een schrijver in zijn eigen artikel plakt."""

import json
import re
import subprocess
from pathlib import Path

import pytest

WORTEL = Path(__file__).resolve().parent.parent
SITE = WORTEL / "site"
BASIS = {"taal": "en", "lang": "en", "dir": "ltr", "basis": "https://factiz.org/", "kop": "De kop", "bron": "https://factiz.org/radar/x/",
         "teksten": {"label": "Factsheet", "door": "By {logo}"}, "datum": "28 November 2026", "lees": "Read the fact-check",
         "oordeel": {"woord": "False", "soort": "onwaar", "volgens": "according to Factiz"}, "zin": "Een zin.", "voet": ["Written by Claude (AI)"]}


def _node(script: str):
    uit = subprocess.run(["node", "--input-type=module", "-e", "import * as f from './src/lib/factsheet.js';"
                          "import { readFileSync } from 'node:fs';" + script], cwd=SITE, capture_output=True, text=True)
    assert uit.returncode == 0, uit.stderr
    return json.loads(uit.stdout)


def _blad(**anders) -> str:
    g = json.dumps({**BASIS, **anders})
    return _node(f"const logo = f.logoInCode(readFileSync('../factiz_site/static/merk/woordmerk.svg', 'utf8'));"
                 f"console.log(JSON.stringify(f.factsheet({{ ...{g}, logo }})));")


def test_the_code_is_a_quote_without_a_script_a_frame_or_anything_that_loads_from_a_server():
    blad = _blad()
    assert blad.startswith("<blockquote cite=") and blad.endswith("</blockquote>")
    assert not re.search(r"<(script|iframe|link|style|object|form)\b|url\(|\son\w+=", blad)
    assert [s[:19] for s in re.findall(r'src="([^"]*)"', blad)] == ["data:image/svg+xml,"]


def test_without_styling_the_readable_text_and_the_links_remain():
    tekst = re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", _blad())).strip()
    assert tekst.startswith("Factsheet De kop False according to Factiz Een zin. Read the fact-check 28 November 2026")


def test_a_claim_can_never_put_html_into_the_article_of_someone_else():
    vuil = '"><script>x</script><img src=x onerror=y>'
    blad = _blad(kop=vuil, zin=vuil, datum=vuil, cijfers=vuil, voet=[vuil], bron="javascript:alert(1)",
                 oordeel={"woord": vuil, "soort": vuil, "volgens": vuil},
                 voorbeelden=[{"tekst": vuil, "woord": vuil, "soort": "waar", "volgens": f"volgens {vuil}", "wie": vuil, "url": f"https://x.org/{vuil}"}])
    assert "<script" not in blad and "javascript:" not in blad and "onerror=y>" not in blad and blad.count("<img") == 1


def test_the_links_to_factiz_never_carry_the_claim_as_text():
    links = re.findall(r'<a href="https://factiz\.org[^>]*>(.*?)</a>', _blad(), re.S)
    assert len(links) == 3 and not any("De kop" in x for x in links)


def test_an_example_of_a_dossier_names_the_newsroom_with_a_link_to_its_article():
    blad = _blad(voorbeelden=[{"tekst": "Een vraag?", "woord": "False", "soort": "onwaar", "volgens": "according to PolitiFact",
                               "wie": "PolitiFact", "url": "https://politifact.com/a"}])
    assert re.search(r'according to <a href="https://politifact\.com/a"[^>]*>PolitiFact</a>', blad)


@pytest.mark.parametrize("taal, spatie, draait", [("en", True, True), ("ar", False, False), ("ja", False, False), ("hi", False, True)])
def test_the_label_on_its_side_follows_the_script(taal, spatie, draait):
    strook = re.search(r'writing-mode:vertical-rl;[^"]*', _blad(taal=taal)).group(0)
    assert ("letter-spacing" in strook) == spatie and ("rotate(180deg)" in strook) == draait


def test_the_stamps_have_the_colours_of_the_light_theme_of_the_site():
    css = (SITE / "src" / "styles" / "site.css").read_text(encoding="utf-8")
    kleuren = _node("console.log(JSON.stringify(f.KLEUREN));")
    for soort, (rand, inkt) in kleuren.items():
        naam = {"deels-waar": "deels", "onwaar-of-misleidend": "onwaar"}.get(soort, soort)
        assert (rand, inkt) == tuple(re.search(rf"--{naam}-{w}: (#\w+);", css).group(1) for w in ("stip", "inkt"))


def test_the_examples_prefer_the_questions_and_different_newsrooms():
    def vraag(n, wie):
        return {"vraag": f"v{n}", "href": f"/nl/fact-checks/{n}/", "stempel": "Onwaar", "soort": "onwaar", "volgens": wie}

    def rij(n, wie):
        return {"rij": {"nummer": str(n), "href": f"/fact-checks/{n}/", "tekst": f"r{n}", "stempel": "Onwaar", "soort": "onwaar", "volgens": wie}}
    d = {"vragen": [vraag(1, "A"), vraag(2, "A")], "jaren": [{"regels": [{"titel": "besluit"}, rij(1, "A"), rij(3, "B"), rij(4, "")]}]}
    assert _node(f"console.log(JSON.stringify(f.kiesVoorbeelden({json.dumps(d)}).map((v) => v.nummer)));") == ["1", "3", "2"]


def test_a_concept_has_no_factsheet_and_both_pages_have_the_button_and_the_block():
    for naam, concept in (("EigenCheck", "e.concept ? null"), ("Dossier", "d.concept ? null")):
        pagina = (SITE / "src" / "components" / "site" / "paginas" / f"{naam}.astro").read_text(encoding="utf-8")
        assert f"const blad = {concept}" in pagina and "{blad && <Factsheet " in pagina and "<FactsheetKnop " in pagina


def test_the_copied_code_is_marked_as_an_html_block_so_wordpress_keeps_the_card():
    assert _node("console.log(JSON.stringify(f.omPlakken('<p>x</p>')));") == "<!-- wp:html -->\n<p>x</p>\n<!-- /wp:html -->"
    assert "omPlakken(maak(" in (SITE / "src" / "components" / "site" / "Factsheet.astro").read_text(encoding="utf-8")


CHECK = {"redactie": "Facta", "url": "https://facta.news/a", "offline": False, "archief": "", "uitleg": "Too good to be true.", "oordeel_taal": "en"}
FACTCHECK = {"nummer": "03", "taal": "it", "richting": "ltr", "bewering": "Una foto mostra", "vertaling": {"tekst": "A photo shows it", "taal": "en"},
             "voorlopig": "", "weggelaten": False, "vindbaar": {"afgeschermd": False}, "stempel": "False", "label_klasse": "onwaar",
             "volgens": "according to Facta", "kop": {"antwoord": {"kop": "Does this photo show it?", "zin": "Facta checked this claim."}}, "checks": [CHECK]}


def _van(**anders):
    """De gegevens van de kaart en haar HTML; `t` geeft de sleutel met wat erin ging."""
    p = json.dumps({**FACTCHECK, **anders})
    return _node("const t = (k, x) => x ? `${k}:${x.redactie}` : k;"
                 f"const b = f.bladVan({p}, {{ taal: 'en', t, bron: 'https://factiz.org/fact-checks/03/' }});"
                 "console.log(JSON.stringify(b && { ...b, html: f.factsheet({ taal: 'en', lang: 'en', dir: 'ltr', basis: 'https://factiz.org/',"
                 "logo: '/x.svg', teksten: { label: 'Factsheet', door: 'Powered by {logo}' }, ...b }) }));")


def test_a_card_of_another_newsroom_gives_its_verdict_its_own_words_and_a_link_to_its_article():
    b = _van()
    assert b["kop"] == "Does this photo show it?" and "“Too good to be true.”" in b["html"]
    assert re.search(r'according to <a href="https://facta\.news/a"[^>]*>Facta</a>', b["html"])
    assert ">lees_bij:Facta</a>" in b["html"] and "eigen_machinevertaling" in b["html"]
    assert not any("photo" in x for x in re.findall(r'<a href="https://factiz\.org[^>]*>(.*?)</a>', b["html"], re.S))


def test_without_a_question_the_claim_stands_between_quotes_in_its_own_language_and_cut_at_a_word():
    b = _van(kop={"antwoord": {"kop": "antwoord_kop", "zin": "z"}}, vertaling=None, taal="ar", richting="rtl", bewering='"' + "woord " * 100 + '"')
    assert b["kop"].startswith("“woord") and b["kop"].endswith("woord…”") and len(b["kop"]) < 210
    assert '<strong lang="ar" dir="rtl">“woord' in b["html"]


@pytest.mark.parametrize("anders", [{"weggelaten": True}, {"voorlopig": "wacht"}, {"vindbaar": {"afgeschermd": True}}, {"stempel": ""},
                                    {"checks": [{**CHECK, "url": "/radar/2026/11/x/"}]}])
def test_no_card_where_factiz_shields_a_person_the_translation_waits_or_the_check_is_our_own(anders):
    assert _van(**anders) is None


def test_a_dead_article_links_to_its_archive_and_more_newsrooms_give_at_most_three_links():
    dood = _van(checks=[{**CHECK, "offline": True, "archief": "https://web.archive.org/a"}])
    assert [x["url"] for x in dood["lezen"]] == ["https://web.archive.org/a"]
    meer = _van(volgens="according to 5", checks=[{**CHECK, "redactie": r} for r in ("A", "A", "B", "C", "D")])
    assert [x["tekst"][-1] for x in meer["lezen"]] == ["A", "B", "C"] and "url" not in meer["oordeel"] and "woorden" not in meer


def test_a_copy_is_counted_per_kind_of_page_without_anything_about_the_reader_or_the_factsheet(tmp_path):
    from factiz_site import tellen
    route = (SITE / "src" / "pages" / "[taal]" / "api" / "kopie" / "[soort].js").read_text(encoding="utf-8")
    assert "=== 'same-origin'" in route and "status: 204" in route
    assert not re.search(r"cookie'|forwarded|connecting-ip|referer", route, re.I)
    blok = (SITE / "src" / "components" / "site" / "Factsheet.astro").read_text(encoding="utf-8")
    gelukt = blok.index("stand.textContent = stand.dataset.gelukt!")
    assert gelukt < blok.index("if (!geteld)") < blok.index("} catch {", gelukt)       # alleen een gelukte kopie, één keer per pagina
    assert "data-tel={`/${taal}/api/kopie/${soort}`}" in blok
    for naam, soort in (("Factcheck", "factcheck"), ("EigenCheck", "eigen"), ("Dossier", "dossier")):
        pagina = (SITE / "src" / "components" / "site" / "paginas" / f"{naam}.astro").read_text(encoding="utf-8")
        assert f'soort="{soort}" />' in pagina
        assert f"kopie-{soort}" in tellen.WAT and f"'kopie-{soort}'" in (SITE / "src" / "platform" / "gedeeld.ts").read_text(encoding="utf-8")
    t = tellen.Teller(tmp_path / "t.db", interval=0)
    for wat in ("kopie-eigen", "kopie-eigen", "kopie-factcheck", "factcheck"):
        t.tel(wat, "en")
    t.wegschrijven()
    tekst = tellen.overzicht(tmp_path / "t.db")
    assert "factsheets gekopieerd 3: factcheck 1, eigen 2" in tekst and "bezoeken 1:" in tekst       # een kopie is geen bezoek


def test_about_says_that_copies_are_counted_in_every_language():
    from factiz_site import i18n
    assert "t('over_privacy_factsheet')" in (SITE / "src" / "components" / "site" / "paginas" / "Over.astro").read_text(encoding="utf-8")
    zinnen = [i18n.tekst(t, "over_privacy_factsheet") for t in i18n.TALEN]
    assert len(set(zinnen)) == len(i18n.TALEN) and not any("!" in z or "\u2014" in z for z in zinnen)


def test_links_to_factiz_are_nofollow_and_a_link_to_a_newsroom_is_not():
    blad = _blad(voorbeelden=[{"tekst": "a", "woord": "False", "soort": "onwaar", "volgens": "according to PolitiFact", "wie": "PolitiFact", "url": "https://politifact.com/a"},
                              {"tekst": "b", "woord": "False", "soort": "onwaar", "volgens": "according to 2", "url": "https://factiz.org/fact-checks/1/"}])
    links = re.findall(r'<a href="([^"]*)" rel="([^"]*)"', blad + _van()["html"])
    assert len(links) == blad.count("<a ") + _van()["html"].count("<a ")
    assert {r for u, r in links if u.startswith("https://factiz.org")} == {"noopener nofollow"}
    assert {r for u, r in links if not u.startswith("https://factiz.org")} == {"noopener"}
