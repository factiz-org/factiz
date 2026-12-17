"""Over Factiz als de ene plek over Factiz (PLAN #34.2db, SPECS E9.S38)."""

import json
import re
from pathlib import Path

from factiz_site import i18n

SITE = Path(__file__).resolve().parent.parent / "site" / "src"
OVER = (SITE / "components" / "site" / "paginas" / "Over.astro").read_text(encoding="utf-8")
VERSIES = (SITE / "lib" / "versies.js").read_text(encoding="utf-8")
DAGEN = re.findall(r"'(\d{4}-\d{2}-\d{2})'", VERSIES.split("export const VERSIES", 1)[1].split("];")[0])


def test_the_page_opens_with_independence_before_anything_else():
    kop, onafhankelijk, inleiding = OVER.index("<h1"), OVER.index('id="independent"'), OVER.rindex("t('over_inleiding')")
    assert kop < onafhankelijk < inleiding < OVER.index("wegen.map(") < OVER.index('id="wat"')
    for taal in i18n.TALEN:
        kop_tekst = i18n.tekst(taal, "over_onafhankelijk_kop")
        assert "100" in kop_tekst or "۱۰۰" in kop_tekst, taal


def test_the_page_leads_to_every_other_page_about_factiz():
    for doel in ("'newsrooms'", "'sources'", "'platform'", "'radar'", "REPO", "#versions", "#corrections", "#privacy"):
        assert doel in OVER.split("const wegen", 1)[1].split("].filter", 1)[0], doel


def test_every_change_has_a_day_and_a_text_in_every_language_newest_first():
    assert DAGEN and DAGEN == sorted(set(DAGEN), reverse=True)
    for dag in DAGEN:
        zinnen = {i18n.tekst(taal, f"versie_{dag.replace('-', '')}") for taal in i18n.TALEN}
        assert len(zinnen) == len(i18n.TALEN) and all(zinnen), dag


def test_no_text_on_the_page_names_a_person():
    """PO 2026-12-17: "Mijzelf noemen hoeft niet"."""
    organisatie = (SITE / "lib" / "organisatie.js").read_text(encoding="utf-8")
    assert "founder" not in organisatie and "Person" not in organisatie and "founder" not in OVER
    for taal in i18n.TALEN:
        teksten = json.loads((Path(i18n.__file__).parent / "teksten" / f"{taal}.json").read_text(encoding="utf-8"))["teksten"]
        zinnen = [z for k, z in teksten.items() if k.startswith(("over_", "versie_"))]
        assert not any("—" in z or "!" in z for z in zinnen), taal


def test_the_start_and_the_about_page_give_the_same_organisation():
    start = (SITE / "components" / "site" / "paginas" / "Start.astro").read_text(encoding="utf-8")
    assert "organisatie(taal" in start and "organisatie(taal" in OVER and "'@type': 'Organization'" not in start
    for anker in re.findall(r"\$\{over\}#(\w+)", (SITE / "lib" / "organisatie.js").read_text(encoding="utf-8")):
        assert f'id="{anker}"' in OVER, anker


def test_every_card_shows_an_arrow_that_says_where_it_goes():
    """PO 2026-12-17: "rechtsboven een pijltje zetten, zodat je weet dat je ze kan openen"; omlaag als het op de pagina staat."""
    kaart = OVER.split("wegen.map(", 1)[1].split("</ul>", 1)[0]
    assert "kaartpijl" in kaart and 'aria-hidden="true"' in kaart and "href.startsWith('#')" in kaart
    assert ".kaartpijl-uit { transform: scaleX(-1); }" in (SITE / "styles" / "site.css").read_text(encoding="utf-8")
