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
