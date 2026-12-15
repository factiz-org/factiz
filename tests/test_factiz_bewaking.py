"""De bewaking van factiz.org (PLAN #34.2bv): de Worker telt storingen (antwoorden van 500 of hoger) zonder iets van de
bezoeker, en `factiz_site.bewaking` vraagt elk uur pagina's op die niet uit de cache komen, kijkt robots.txt na bij de stand
en meldt een nieuwe storing; geen mail, geen dienst van een ander."""

import plistlib
import random
import re
from pathlib import Path

from factiz_site import bewaking as bw
from factiz_site import i18n, tellen

WORTEL = Path(__file__).resolve().parent.parent
SITE = WORTEL / "site" / "src"
DICHT = "User-agent: *\nDisallow: /\n"
OPEN = "User-agent: *\nAllow: /\nDisallow: /api/\n\nSitemap: https://factiz.org/sitemap.xml\n"


def _haal(standen: dict, robots: str = DICHT):
    def haal(pad):
        status, duur = standen.get(pad, (200, 0.3))
        return status, duur, robots if pad == "/robots.txt" else ""
    return haal


def _vandaag():
    from datetime import datetime, timezone
    return datetime.now(timezone.utc).date().isoformat()


def test_the_check_reads_the_step_and_the_release_from_the_config_of_the_worker():
    config = (WORTEL / "site" / "wrangler.jsonc").read_text(encoding="utf-8")
    assert bw.stand_uit(config) == 2                                  # stand 2 sinds 2026-11-22 (PO: "etappe 2 live", B73)
    assert re.fullmatch(r"\d{4}-\d\d-\d\d[a-z]?", bw.uitgave_uit(config))
    from doublecheck import indexnow
    assert indexnow.stand_uit is bw.stand_uit                         # één regel voor de uitrol en de bewaking


def test_every_round_asks_new_fact_checks_and_share_images_that_cannot_come_from_the_cache():
    rng = random.Random(1)
    paden = bw.adressen(["0123456789abcdef", "fedcba9876543210"], rng)
    assert paden[:len(bw.VAST)] == list(bw.VAST) and "/robots.txt" in paden
    plaatjes = [p for p in paden if p.startswith("/deelbeeld/")]
    assert len(plaatjes) == 2 and all(re.fullmatch(r"/deelbeeld/[a-z]+/[0-9a-f]{16}\.jpg", p) for p in plaatjes)
    paginas = [p for p in paden if "/fact-checks/" in p and p != "/fact-checks/"]
    assert len(paginas) == 2 and all(i18n.taal_van_pad(p) in i18n.TALEN for p in paginas)


def test_a_good_round_says_good_and_every_kind_of_trouble_is_named():
    paden = ["/", "/nl/", "/robots.txt", "/fact-checks/0123456789abcdef/"]
    goed = bw.nakijken(paden, 0, [], None, haal=_haal({}))
    assert goed["goed"] is True and goed["problemen"] == [] and goed["gevraagd"] == 4
    mis = bw.nakijken(paden, 0, None, None, haal=_haal({"/nl/": (500, 1.0), "/": (0, 45.0),
                                                        "/fact-checks/0123456789abcdef/": (200, 31.0)}))
    assert mis["goed"] is False
    assert mis["problemen"] == ["/ gaf geen antwoord", "/nl/ gaf 500", "/fact-checks/0123456789abcdef/ duurde 31 s"]


def test_robots_must_match_the_step_in_the_config():
    assert bw.robots_klopt(DICHT, 0) is None and bw.robots_klopt(OPEN, 1) is None
    assert bw.robots_klopt(OPEN, 0) == "robots.txt staat open, maar de stand is 0"
    assert bw.robots_klopt(DICHT, 2) == "robots.txt past niet bij stand 2"
    r = bw.nakijken(["/robots.txt"], 3, None, None, haal=_haal({}, robots=DICHT))
    assert r["problemen"] == ["robots.txt past niet bij stand 3"]


def test_a_new_server_error_since_the_last_round_is_trouble_and_an_old_one_is_not():
    dag = _vandaag()
    rijen = [(dag, "storing", "en", 2), (dag, "storing", "nl", 1), (dag, "factcheck", "en", 40), ("2020-01-01", "storing", "en", 5)]
    assert bw.storingen(rijen) == {"2020-01-01": 5, dag: 3}
    eerste = bw.nakijken(["/"], 0, rijen, None, haal=_haal({}))
    assert eerste["problemen"] == ["3 nieuwe storing(en) vandaag, 3 samen"]
    tweede = bw.nakijken(["/"], 0, rijen, eerste, haal=_haal({}))
    assert tweede["goed"] is True                                     # dezelfde drie: geen nieuwe melding


def test_errors_that_came_yesterday_after_the_last_round_are_still_reported():
    # 27 november 2026: 1.198 storingen na de ronde van 9:13; de ronde van de 28e keek alleen naar de 28e en zei goed
    gisteren, vandaag = "2026-11-27", "2026-11-28"
    vorige = {"tijd": "2026-11-27T08:13:45+00:00", "storingen": {gisteren: 0}}
    rijen = [(gisteren, "storing", "en", 1198)]
    r = bw.nakijken(["/"], 0, rijen, vorige, haal=_haal({}), dag=vandaag)
    assert r["problemen"] == ["1198 nieuwe storing(en) op 2026-11-27, 1198 samen"]
    # een dag van vóór de vorige ronde is oud nieuws
    oud = bw.nakijken(["/"], 0, [("2026-11-01", "storing", "en", 9)], vorige, haal=_haal({}), dag=vandaag)
    assert oud["goed"] is True


def test_the_worker_counts_a_server_error_without_anything_of_the_visitor():
    midden = (SITE / "middleware.js").read_text(encoding="utf-8")
    assert "if (antwoord.status >= 500) telStoring(context.url);" in midden and midden.count("telStoring(context.url)") == 2
    platform = (SITE / "lib" / "platform.js").read_text(encoding="utf-8")
    functie = platform[platform.index("export function telStoring"):platform.index("export function tel(")]
    assert "telBezoek('storing', taal)" in functie and "headers" not in functie and "search" not in functie
    gedeeld = (SITE / "platform" / "gedeeld.ts").read_text(encoding="utf-8")
    assert "'storing'" in re.search(r"const WAT = new Set\(\[[^\]]+\]\);", gedeeld).group(0)
    assert "storing" in tellen.WAT
    assert "storingen 2" in tellen._regels([("2026-11-17", "storing", "en", 2), ("2026-11-17", "start", "en", 5)])


def test_the_daily_job_runs_the_check_with_a_notice_and_logs_in_data():
    """PO 2026-11-17: "Uurlijkse check vind ik iets te veel, is dagelijks genoeg?": elke dag, 's ochtends."""
    taak = plistlib.loads((WORTEL / "deploy" / "org.factiz.bewaking.plist").read_bytes())
    assert taak["Label"] == "org.factiz.bewaking" and "StartInterval" not in taak
    assert taak["StartCalendarInterval"] == {"Hour": 9, "Minute": 7}
    # launchd begint met een kale PATH; wrangler heeft node nodig om de storingen in D1 te lezen
    assert any(Path(map_, "node").exists() for map_ in taak["EnvironmentVariables"]["PATH"].split(":"))
    opdracht = taak["ProgramArguments"][-1]
    assert "-m factiz_site.bewaking --melding" in opdracht and ">> data/bewaking/launchd.log" in opdracht


def test_a_group_that_keeps_out_some_robots_does_not_count_as_a_closed_site():
    # PO 2026-12-04, "Ja, weer ze": een paar robots krijgen hun eigen groep met Disallow: /; de site blijft open
    geweerd = OPEN.replace("\nSitemap", "\nUser-agent: GoogleOther\nUser-agent: DataForSeoBot\nDisallow: /\n\nSitemap")
    assert bw.groep_ster(geweerd) == ["User-agent: *", "Allow: /", "Disallow: /api/"]
    assert bw.robots_klopt(geweerd, 2) is None
    assert bw.robots_klopt(geweerd, 0) == "robots.txt staat open, maar de stand is 0"
    assert bw.robots_klopt("User-agent: GoogleOther\nDisallow: /\n\nUser-agent: *\nDisallow: /\n", 0) is None


# --- iets veranderd dat wij niet deden (veiligheid, PO 2026-12-15: "Yes, build them") -------------------------------------

V1, V2 = {"id": "aaaaaaaa-1", "tijd": "2026-12-14T22:50:10Z"}, {"id": "bbbbbbbb-2", "tijd": "2026-12-15T03:00:00Z"}
GOED = ('<link rel="canonical" href="https://factiz.org/"><script type="module" src="/_astro/a.js"></script>'
        '<a href="https://github.com/factiz-org/factiz">code</a>')


def _ronde(html, versie=V1, vorige=None, gebouwd="2026-12-14T22:49:00+00:00", pad="/", **meer):
    return bw.verandering({pad: (200, 0.1, html)}, versie, vorige, gebouwd=gebouwd, **meer)


def test_a_fixed_page_that_changes_without_a_deploy_is_reported_and_after_a_deploy_of_ours_it_is_not():
    problemen, afdrukken = _ronde(GOED)
    assert problemen == [] and list(afdrukken) == ["/"]
    vorige = {"tijd": "2026-12-15T08:00:00+00:00", "versie": V1, "afdrukken": afdrukken}
    assert _ronde(GOED, vorige=vorige)[0] == []
    assert _ronde(GOED + "gehackt", vorige=vorige)[0] == ["/ is veranderd zonder uitrol"]
    assert _ronde(GOED + "nieuw", versie=V2, vorige=vorige, gebouwd="2026-12-15T09:00:00+00:00")[0] == []


def test_a_deploy_that_was_not_built_on_this_mac_is_reported():
    vorige = {"tijd": "2026-12-15T00:00:00+00:00", "versie": V1, "afdrukken": {}}
    problemen, _ = _ronde(GOED, versie=V2, vorige=vorige)
    assert problemen == ["een nieuwe uitrol (bbbbbbbb, 2026-12-15T03:00) die niet op deze Mac gebouwd is"]


def test_code_or_a_frame_of_someone_else_is_reported_and_a_source_link_of_a_fact_check_is_not():
    check = "/fact-checks/0123456789abcdef/"
    assert bw.vreemd("/", GOED) == []
    assert bw.vreemd("/", '<a href="https://kwaad.example/x">') == ["link naar kwaad.example"]
    assert bw.vreemd(check, '<a href="https://www.snopes.com/x">') == []
    assert bw.vreemd(check, '<script src="//kwaad.example/x.js"></script><iframe src="/x"></iframe>'
                            '<form action="https://kwaad.example/"><meta http-equiv="refresh" content="0;url=x">') == [
        "<form> van kwaad.example", "<iframe>", "<meta refresh>", "<script> van kwaad.example"]


def test_a_fact_check_must_show_the_claim_of_the_release():
    pad = "/fact-checks/0123456789abcdef/"
    assert _ronde("<h1>Tom &amp; Jerry\n zei <em>iets</em></h1>", pad=pad, beweringen={pad: " tom & Jerry zei iets"})[0] == []
    assert _ronde("<h1>Iets anders</h1>", pad=pad, beweringen={pad: "Tom zei iets"})[0] == [
        f"{pad} toont niet de bewering uit de uitgave"]


def test_when_the_live_version_cannot_be_read_the_last_known_one_stays_for_the_next_round():
    vorige = {"tijd": "2026-12-15T08:00:00+00:00", "versie": V1, "afdrukken": {"/": "x"}}
    uit = bw.nakijken(["/"], 0, None, vorige, haal=lambda pad: (200, 0.1, GOED))
    assert uit["goed"] and uit["versie"] == V1 and uit["afdrukken"] == {"/": "x"}


def test_the_live_version_is_the_latest_deployment():
    rij = lambda i, d: {"created_on": d, "versions": [{"version_id": i}]}
    import json
    assert bw.lees_versie("x\n" + json.dumps([rij("b", "2026-12-15"), rij("a", "2026-12-14")])) == {"id": "b", "tijd": "2026-12-15"}


def test_the_claims_come_from_the_release_without_shielded_pages_and_own_checks(tmp_path):
    import sqlite3
    bestand = tmp_path / "publicatie.db"
    with sqlite3.connect(bestand) as c:
        c.executescript("""CREATE TABLE pagina (nummer TEXT, bewering TEXT); CREATE TABLE afscherming (pagina TEXT);
            CREATE TABLE check_ (pagina TEXT, bron TEXT);""")
        for i, bron in enumerate(("datacommons-ccby", "datacommons-ccby", "factiz-redactie")):
            c.execute("INSERT INTO pagina VALUES (?, ?)", (f"{i:016x}", f"bewering {i}"))
            c.execute("INSERT INTO check_ VALUES (?, ?)", (f"{i:016x}", bron))
        c.execute("INSERT INTO afscherming VALUES (?)", (f"{1:016x}",))
    paden = ["/", "/robots.txt"] + [f"/nl/fact-checks/{i:016x}/" for i in range(3)]
    assert bw.beweringen_uit(bestand, paden) == {f"/nl/fact-checks/{0:016x}/": "bewering 0"}
