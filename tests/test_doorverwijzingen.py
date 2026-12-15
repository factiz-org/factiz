"""Hoeveel lezers Factiz naar een redactie stuurt (PLAN #36.5c; PO 2026-12-09: "in kaart brengen hoeveel mensen wij
doorsturen naar redacties en deze cijfers publiceren op de site zodat ze zelf zien wat Factiz ze opleverd"). De knop naar
het artikel blijft een gewone link naar de redactie; de browser meldt de klik met `ping` aan factiz.org. Geteld wordt per
dag, redactie en sitetaal één getal: geen IP, cookie, user-agent, tijdstip of pagina (B78)."""

import json
import sqlite3
import subprocess
from pathlib import Path

from factiz_site import tellen

WORTEL = Path(__file__).resolve().parent.parent
SITE = WORTEL / "site"
MODULE = "./src/lib/doorverwijzingen.js"


def _node(script: str):
    uit = subprocess.run(["node", "--input-type=module", "-e", script], cwd=SITE, capture_output=True, text=True, check=True)
    return json.loads(uit.stdout)


def _module():
    return _node(f"import('{MODULE}').then((m) => console.log(JSON.stringify({{ schema: m.SCHEMA, erbij: m.ERBIJ }})))")


def _redactie(rijen, ping_to, robot=False):
    return _node(f"import('{MODULE}').then((m) => console.log(JSON.stringify("
                 f"m.redactieVoorPing({json.dumps(rijen)}, {json.dumps(ping_to)}, {json.dumps(robot)}))))")


RIJEN = [{"redactie": "FactCheck.org", "url": "https://www.factcheck.org/2023/03/bank-law/"},
         {"redactie": "PolitiFact", "url": " https://www.politifact.com/factchecks/2023/mar/13/x/ "},
         {"redactie": "Factiz", "url": "https://factiz.org/nl/radar/2026/11/klaver/"}]


def test_a_click_counts_only_for_the_newsroom_whose_article_it_went_to():
    assert _redactie(RIJEN, "https://www.factcheck.org/2023/03/bank-law/") == "FactCheck.org"
    assert _redactie(RIJEN, "https://www.politifact.com/factchecks/2023/mar/13/x/") == "PolitiFact"   # zoals `link` het schrijft


def test_an_address_that_is_not_a_check_of_the_page_never_counts():
    assert _redactie(RIJEN, "https://example.com/") is None
    assert _redactie(RIJEN, "") is None
    assert _redactie(RIJEN, None) is None
    assert _redactie([], "https://www.factcheck.org/2023/03/bank-law/") is None


def test_our_own_checks_and_robots_are_not_a_referral():
    assert _redactie(RIJEN, "https://factiz.org/nl/radar/2026/11/klaver/") is None
    assert _redactie(RIJEN, "/nl/radar/2026/11/klaver/") is None
    assert _redactie(RIJEN, "https://www.factcheck.org/2023/03/bank-law/", robot=True) is None


def test_the_count_is_one_number_per_day_newsroom_and_language(tmp_path):
    m = _module()
    c = sqlite3.connect(tmp_path / "t.db")
    c.execute(m["schema"])
    c.execute(m["schema"])                                           # twee keer aanmaken mag
    for _ in range(3):
        c.execute(m["erbij"], ("2026-12-09", "FactCheck.org", "nl"))
    c.execute(m["erbij"], ("2026-12-09", "FactCheck.org", "en"))
    assert sorted(c.execute("SELECT dag, redactie, taal, n FROM doorverwijzing")) == [
        ("2026-12-09", "FactCheck.org", "en", 1), ("2026-12-09", "FactCheck.org", "nl", 3)]
    kolommen = [r[1] for r in c.execute("PRAGMA table_info(doorverwijzing)")]
    assert kolommen == ["dag", "redactie", "taal", "n"]              # geen pagina, adres of tijdstip


def test_every_button_to_an_article_reports_its_click_and_the_link_stays_direct():
    pagina = (SITE / "src" / "components" / "site" / "paginas" / "Factcheck.astro").read_text(encoding="utf-8")
    knoppen = [r for r in pagina.splitlines() if "href={k.url}" in r]
    assert len(knoppen) == 2 and all("ping={" in r for r in knoppen)
    # het archief is geen bezoek aan de redactie
    assert not any("ping=" in r for r in pagina.splitlines() if "href={k.archief}" in r)


def test_the_site_counts_a_referral_without_waiting_and_without_anything_that_identifies_a_reader():
    route = (SITE / "src" / "pages" / "[taal]" / "api" / "uit" / "[nummer].js").read_text(encoding="utf-8")
    assert "export async function POST" in route and "ping-to" in route and "redactieVoorPing(" in route
    assert "status: 204" in route and "cookie" not in route.lower() and "x-forwarded-for" not in route.lower()
    assert "cf-connecting-ip" not in route.lower()
    module = (SITE / "src" / "lib" / "doorverwijzingen.js").read_text(encoding="utf-8")
    deel = module[module.index("export function telDoorverwijzing("):]
    deel = deel[:deel.index("\n}\n")]
    assert "catch" in deel and "await" not in deel
    for naam in ("gegevens-worker.js", "gegevens-node.js"):
        assert "zetDoorverwijzer(" in (SITE / "src" / "lib" / naam).read_text(encoding="utf-8"), naam


def test_the_overview_shows_per_newsroom_how_many_readers_went_there(tmp_path, monkeypatch):
    monkeypatch.setattr(tellen, "vandaag", lambda: "2026-12-20")
    m = _module()
    c = sqlite3.connect(tmp_path / "t.db")
    c.execute(m["schema"])
    c.executemany("INSERT INTO doorverwijzing VALUES (?, ?, ?, ?)", [
        ("2026-12-19", "FactCheck.org", "en", 7), ("2026-12-18", "FactCheck.org", "nl", 2),
        ("2026-12-19", "PolitiFact", "en", 4), ("2026-10-01", "Oud", "en", 99)])
    c.commit()
    c.close()
    tekst = tellen.doorverwijzingen(tmp_path / "t.db", dagen=30)
    assert "Oud" not in tekst
    regels = [r for r in tekst.splitlines() if "FactCheck.org" in r or "PolitiFact" in r]
    assert "FactCheck.org" in regels[0] and "9" in regels[0] and "2 talen" in regels[0]
    assert "PolitiFact" in regels[1] and "4" in regels[1]


def test_the_overview_reads_the_referrals_of_the_worker_from_d1_the_same_way(monkeypatch):
    monkeypatch.setattr(tellen, "vandaag", lambda: "2026-12-20")
    gezien = []

    def voer_uit(args):
        gezien.append(args)
        return json.dumps([{"success": True, "results": [{"redactie": "FactCheck.org", "taal": "en", "n": 5}]}])

    tekst = tellen.doorverwijzingen_d1("factiz-tellingen", dagen=30, voer_uit=voer_uit)
    assert "FactCheck.org" in tekst and "5" in tekst
    assert gezien[0][:5] == ["d1", "execute", "factiz-tellingen", "--remote", "--json"]
    assert "doorverwijzing" in gezien[0][-1] and "2026-11-21" in gezien[0][-1]


def test_about_tells_every_reader_that_clicks_to_a_newsroom_are_counted_and_how():
    from factiz_site import i18n

    over = (SITE / "src" / "components" / "site" / "paginas" / "Over.astro").read_text(encoding="utf-8")
    assert "t('over_privacy_doorklik')" in over
    for taal in i18n.TALEN:
        zin = i18n.tekst(taal, "over_privacy_doorklik")
        assert zin and zin != i18n.tekst("en", "over_privacy_doorklik") or taal == "en", taal
        assert "!" not in zin and "—" not in zin, taal
