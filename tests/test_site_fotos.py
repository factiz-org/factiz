"""De foto's in de collages met hun licenties (PLAN #34.2ck, SPECS E9.S37)."""
import json
import re
from pathlib import Path

from PIL import Image

from doublecheck import knipsels
from factiz_site import tellen

WORTEL = Path(__file__).resolve().parent.parent
STATIC = WORTEL / "factiz_site" / "static"
SITE = WORTEL / "site" / "src"
PLEKKEN = json.loads((WORTEL / "content" / "fotos.json").read_text(encoding="utf-8"))["plekken"]
FOTOS = [f for p in PLEKKEN for f in p["fotos"]]
# wat een collage mag dragen: vrij, of met naamsvermelding; nooit NC of ND
VRIJ = {"Public domain", "CC0"}
MET_NAAM = re.compile(r"CC BY(-SA)? [234]\.0|Free Art License 1\.3")


def test_every_photo_has_a_source_and_a_licence_that_allows_a_collage():
    for f in FOTOS:
        assert f["titel"] and f["bron"].startswith("https://commons.wikimedia.org/wiki/File:"), f["sleutel"]
        assert f["licentie"] in VRIJ or MET_NAAM.fullmatch(f["licentie"]), f["sleutel"]
        if f["licentie"] != "Public domain":
            assert f["licentie_url"].startswith("https://"), f["sleutel"]
        # een onbekende maker mag; een leeg veld of "Unknown author" in het Engels op een Nederlandse pagina niet
        assert f["maker"] is None or (f["maker"].strip() and "Unknown" not in f["maker"]), f["sleutel"]


def test_every_photo_has_a_small_picture_of_the_given_size():
    per = {}
    for f in FOTOS:                                                           # een foto mag op meer plekken, met dezelfde gegevens
        assert per.setdefault(f["sleutel"], f) == f, f["sleutel"]
    for f in FOTOS:
        pad = STATIC / "knipsels" / "foto" / f"{f['sleutel']}.webp"
        assert Image.open(pad).size == (f["breed"], f["hoog"]) and pad.stat().st_size < 40_000, f["sleutel"]


def test_every_place_is_the_start_a_theme_or_a_dossier_that_exists():
    themas = {t["sleutel"] for t in json.loads((WORTEL / "content" / "themas.json").read_text(encoding="utf-8"))["themas"]}
    for p in PLEKKEN:
        soort, _, sleutel = p["plek"].partition(":")
        assert (soort == "start" and not sleutel) or (soort == "thema" and sleutel in themas) or (
            soort == "dossier" and (WORTEL / "content" / "dossiers" / sleutel / "dossier.toml").exists()), p["plek"]


def _licht(kleur: str) -> float:
    k = [int(kleur[i:i + 2], 16) / 255 for i in (1, 3, 5)]
    k = [c / 12.92 if c <= .04045 else ((c + .055) / 1.055) ** 2.4 for c in k]
    return .2126 * k[0] + .7152 * k[1] + .0722 * k[2]


def _contrast(a: str, b: str) -> float:
    x, y = sorted((_licht(a), _licht(b)))
    return (y + .05) / (x + .05)


def test_every_collage_is_credited_before_it_is_shown():
    """AC1: wat in een collage zit, staat bij die plek op Photos and licences, en niets anders."""
    lijst = {p["plek"]: {f["sleutel"] for f in p["fotos"]} for p in PLEKKEN}
    for plek in knipsels.PLEKKEN:
        assert knipsels.fotos_van(plek) == lijst[plek], plek
    assert json.loads(knipsels.LIJST.read_text(encoding="utf-8"))["plekken"] == list(knipsels.PLEKKEN)


def test_every_collage_has_a_light_and_a_dark_picture_that_is_not_too_heavy():
    css = knipsels.CSS.read_text(encoding="utf-8")
    for url in set(re.findall(r"url\(/static/knipsels/([\w-]+\.webp)\?v=[0-9a-f]{8}\)", css)):
        kb = (knipsels.UIT / url).stat().st_size / 1024
        assert kb < (15 if url.startswith("papier") else 90 if "-kaart-" in url else 240), (url, kb)
    for plek, d in knipsels.PLEKKEN.items():
        sleutel = knipsels.naam_van(plek)
        for stand in ("licht", "donker"):
            assert f"{sleutel}-kop-{stand}.webp" in css and f"{sleutel}-kop-{stand}-rtl.webp" in css
            assert "kaart" not in d or f"{sleutel}-kaart-{stand}.webp" in css


def test_every_theme_has_a_collage():
    themas = json.loads((WORTEL / "content" / "themas.json").read_text(encoding="utf-8"))["themas"]
    assert {t["sleutel"] for t in themas} == set(knipsels.THEMAS)


def test_text_on_the_paper_is_readable_in_light_and_dark():
    """AC5: de zachte tekst 4,5:1 en de ringen van de Radar 3:1, op elke tint papier."""
    css = (SITE / "styles" / "site.css").read_text(encoding="utf-8")
    waarden = [dict(re.findall(r"(--zacht|--ring): (#[0-9a-f]{6})", regel))
               for regel in re.findall(r"\.fz \.knipselkop \{[^}]*\}", css) if "--ring" in regel]
    assert len(waarden) == 3 and waarden[0] == waarden[1]                      # donker op twee manieren, en licht
    waarden = [waarden[2], waarden[0]]
    for d in knipsels.PLEKKEN.values():
        for kleur, w in zip(d["grond"], waarden):
            assert _contrast(kleur, w["--zacht"]) >= 4.5 and _contrast(kleur, w["--ring"]) >= 3, (kleur, w)


def test_no_text_lies_on_a_collage_and_a_person_is_never_inverted():
    """D11: de knipsels staan in een eigen, leeg vak; alleen een oude kaart of brief draait om in de donkere stand."""
    for naam in ("Start", "Dossier"):
        pagina = (SITE / "components" / "site" / "paginas" / f"{naam}.astro").read_text(encoding="utf-8")
        assert '<div class="knipselbeeld" aria-hidden="true"></div>' in pagina, naam
    assert knipsels.OMKEREN == {"kal-kaart", "kal-brief", "dut-kaart", "dos-indie", "dos-bengalen", "dos-kasjmir", "dos-perzie",
                                "dos-europa", "dos-middellandse", "dos-kozak", "dos-oekraine", "dos-palestina"}


def test_every_dossier_has_its_own_collage():
    """PLAN #34.2ck: een nieuw dossier mag even die van zijn thema dragen, maar de lijst van nu is compleet."""
    dossiers = {p.parent.name for p in (WORTEL / "content" / "dossiers").glob("*/dossier.toml")}
    assert dossiers == {p.removeprefix("dossier:") for p in knipsels.PLEKKEN if p.startswith("dossier:")}
    bron = (SITE / "lib" / "fotos.js").read_text(encoding="utf-8")
    assert "export const collageVan" in bron and "`thema-${" in bron


def test_the_page_is_open_as_soon_as_a_collage_is_on_the_site():
    js = (SITE / "lib" / "fotos.js").read_text(encoding="utf-8")
    assert "FOTOS_OPEN = PLEKKEN.length > 0" in js and "knipsels.plekken.includes(p.plek)" in js
    assert "FOTOS_OPEN && <li>" in (SITE / "layouts" / "Site.astro").read_text(encoding="utf-8")
    assert "if (FOTOS_OPEN)" in (SITE / "lib" / "sitemap.js").read_text(encoding="utf-8")


def test_the_page_is_counted_like_every_other_page():
    assert "fotos" in tellen.SOORTEN
    assert "'fotos'" in (SITE / "platform" / "gedeeld.ts").read_text(encoding="utf-8")


def test_the_paper_header_runs_edge_to_edge_with_the_text_in_line_with_the_page():
    """PLAN #34.2cm: het papier over de volle breedte, de tekst in de baan, onderaan een gescheurde rand, en geen strook erboven."""
    for naam in ("Start", "Dossier", "Thema"):
        pagina = (SITE / "components" / "site" / "paginas" / f"{naam}.astro").read_text(encoding="utf-8")
        kop = pagina[pagina.index("knipselkop"):pagina.index('class="knipselbeeld"')]
        assert 'class="baan' in kop and 'class="baan' not in pagina[:pagina.index("knipselkop")], naam
    css = (SITE / "styles" / "site.css").read_text(encoding="utf-8")
    assert ".fz:has(.knipselkop) .strook { display: none; }" in css and ".fz .knipselkop::after" in css
    rand = (SITE / "styles" / "knipsels.css").read_text(encoding="utf-8")
    assert "rand-onder-licht.webp" in rand and "rand-onder-donker.webp" in rand
    site = re.findall(r"--grond: (#[0-9a-f]{6});", css)
    assert set(knipsels.PAGINA) <= set(site)                       # de rand heeft de kleur van de pagina
