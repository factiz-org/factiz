"""Het overzicht van de dossiers in de nieuwe site (PLAN #34.2s, SPECS E9.S7, DESIGN §4w): elk dossier van de uitgave
als dezelfde kaart als op de start, de nieuwste aanvulling boven, met de gegevens van het platform."""

from pathlib import Path

import pytest

from factiz_site import i18n
from tests.test_factiz_dossiers import NAAM, TALEN, _site

SITE = Path(__file__).resolve().parent.parent / "site" / "src"


@pytest.fixture(scope="module")
def site(tmp_path_factory):
    return _site(tmp_path_factory)


@pytest.mark.parametrize("taal", TALEN)
def test_the_overview_as_data_gives_every_published_dossier_with_its_card_in_the_language_of_the_site(site, taal):
    client, _ = site
    g = client.get(f"/api/{taal}/dossiers").json()
    assert g["inleiding"] and g["titel"]
    sleutels = [d["sleutel"] for d in g["dossiers"]]
    assert sorted(sleutels) == ["doppelganger", "zelensky-luxury"]             # een concept staat in geen uitgave
    d = next(x for x in g["dossiers"] if x["sleutel"] == "zelensky-luxury")
    voor = "" if taal == "en" else f"/{taal}"
    assert d["naam"] == NAAM[taal] and d["href"] == f"{voor}/dossiers/zelensky-luxury/"
    assert d["soort"] == "verhaal" and d["soort_tekst"] and d["inleiding"] and d["aantal"] and d["laatste"]
    assert d["concept"] is False


def test_the_overview_puts_the_newest_addition_on_top_and_uses_the_same_cards_as_the_start(site):
    client, _ = site
    alles = client.get("/api/nl/dossiers").json()["dossiers"]
    start = client.get("/api/nl/archief").json()["dossiers"]
    assert [d["sleutel"] for d in start] == [d["sleutel"] for d in alles][:4]
    for s in start:                                                            # dezelfde kaart, dezelfde velden
        a = next(d for d in alles if d["sleutel"] == s["sleutel"])
        assert {k: a[k] for k in s} == s


def test_the_overview_groups_the_dossiers_by_theme_and_names_the_three_latest_additions(site):
    # SPECS E9.S7 AC11 (#37.27): zonder zoekvraag per thema, het grootste eerst, en Laatst aangevuld erboven
    client, _ = site
    g = client.get("/api/nl/dossiers").json()
    sleutels = [d["sleutel"] for d in g["dossiers"]]
    assert g["recent"] == sleutels[:4] and g["recent_kop"]
    assert sorted(s for gr in g["groepen"] for s in gr["dossiers"]) == sorted(sleutels)    # elk dossier één keer
    oorlog = next(gr for gr in g["groepen"] if gr["thema"] == "war")
    assert oorlog["dossiers"] == ["zelensky-luxury"] and oorlog["naam"] and oorlog["href"] == "/nl/themes/war/"
    groottes = [len(gr["dossiers"]) for gr in g["groepen"]]
    assert groottes == sorted(groottes, reverse=True)


@pytest.mark.parametrize("taal", ["nl", "en"])
def test_every_card_carries_a_search_text_with_name_introduction_and_terms_in_the_site_language_and_english(site, taal):
    client, _ = site
    g = client.get(f"/api/{taal}/dossiers").json()
    d = next(x for x in g["dossiers"] if x["sleutel"] == "zelensky-luxury")
    assert NAAM[taal].casefold() in d["zoek"] and NAAM["en"].casefold() in d["zoek"]
    assert "bought" in d["zoek"].split()                                       # het begrip
    assert d["zoek"] == d["zoek"].casefold() and "é" not in d["zoek"]           # zonder hoofdletters en accenten
    assert g["zoek_label"] and g["zoek_geen"] and g["zoek_archief"]


def test_a_term_of_a_dossier_is_an_entry_in_the_search_but_never_sends_the_visitor_on(site):
    client, _ = site
    from factiz_site import db
    pub = db.Publicatie(client.bestand)
    assert any(i["soort"] == "dossier" and i["sleutel"] == "zelensky-luxury" for i in pub.ingangen("Bought", "nl"))
    assert pub.doorsturen("bought") is None


def test_the_overview_page_has_the_search_field_and_the_groups():
    overzicht = (SITE / "components" / "site" / "paginas" / "Dossiers.astro").read_text(encoding="utf-8")
    assert "g.groepen.map(" in overzicht and "g.recent" in overzicht and "data-zoek={d.zoek}" in overzicht
    assert 'type="search"' in overzicht and "hidden" in overzicht      # het veld alleen met script


def test_the_search_of_the_dossiers_reads_as_a_search_field_for_the_dossiers_only():
    """PO 2026-12-15: "hoe zorg je dat je dit niet verward met het algemene zoekveld ... maar dat je wel ziet dat je hier iets
    dient in te toetsen? ... Of werk je eerder aan chips die je kan klikken?" (PLAN #34.2cp). Een zichtbaar label dat zegt
    waarin je zoekt, een loep, een voorbeeld in elke taal en een chip per thema; een woord of een thema, nooit samen."""
    overzicht = (SITE / "components" / "site" / "paginas" / "Dossiers.astro").read_text(encoding="utf-8")
    assert '<label class="kopje block" for="dossierzoek-q">' in overzicht and "<Loep" in overzicht
    assert "placeholder={g.zoek_hint}" in overzicht and 'aria-pressed="true"' in overzicht
    assert "data-thema={gr.thema}" in overzicht and "veld.value = ''" in overzicht and "kies('')" in overzicht
    for taal in TALEN:
        assert i18n.tekst(taal, "dossiers_zoek_hint") != i18n.tekst(taal, "dossiers_zoek"), taal
        assert taal == "en" or i18n.tekst(taal, "dossiers_zoek_hint") != i18n.tekst("en", "dossiers_zoek_hint"), taal


def test_a_concept_preview_says_which_dossier_is_a_concept(tmp_path_factory):
    client, _ = _site(tmp_path_factory, concepten=True)
    g = client.get("/api/nl/dossiers").json()
    concept = next(d for d in g["dossiers"] if d["sleutel"] == "in-de-maak")
    assert concept["concept"] is True and concept["concept_tekst"]


def test_without_dossiers_in_the_release_there_is_no_overview(tmp_path_factory):
    client, _ = _site(tmp_path_factory, met_dossiers=False)
    assert client.get("/api/nl/dossiers").status_code == 404


def test_the_site_has_the_overview_and_the_head_the_footer_and_the_start_point_to_it():
    router = (SITE / "pages" / "[...pad].astro").read_text(encoding="utf-8")
    assert "soort === 'dossiers' && !sleutel" in router and "/api/${taal}/dossiers`" in router
    kop = (SITE / "layouts" / "Site.astro").read_text(encoding="utf-8")
    assert "dossier: pad(taal, 'dossiers')," in kop and "'zelensky-luxury'" not in kop
    overzicht = (SITE / "components" / "site" / "paginas" / "Dossiers.astro").read_text(encoding="utf-8")
    assert "<DossierKaart" in overzicht and "g.dossiers.map(" in overzicht
    start = (SITE / "components" / "site" / "paginas" / "Start.astro").read_text(encoding="utf-8")
    assert "<DossierKaart" in start and "pad(taal, 'dossiers')" in start      # dezelfde kaart, en Alle dossiers
    kaart = (SITE / "components" / "site" / "DossierKaart.astro").read_text(encoding="utf-8")
    assert 'aria-hidden="true"' in kaart and "knipselkaart" in kaart           # het beeld is leeg: nooit tekst erop
