"""Eén commando voor een uitgave (PLAN #34.2bo stap 9, B80).

    python -m doublecheck.uitrol voorbereiden [--release <naam>]
    python -m doublecheck.uitrol live <release> --akkoord '<datum>, PO: "…"'

`voorbereiden` doet wat op de Mac gebeurt en raakt het account niet: de uitgave bouwen (`publiceren bouwen`), de SQL voor
D1 (`d1uitgave sql`) en het geheugen van de Worker (`site/scripts/geheugen.ts`). Wat al klaar is, slaat het over. Zonder
naam neemt het de eerste vrije: vandaag, anders vandaag met een letter (2026-11-16b).

`live` doet de rest, alleen met het akkoord van de PO (elke uitrol vraagt een ja): de database aanmaken, importeren en
nakijken, de binding `DB` in `site/wrangler.jsonc` naar de nieuwe database, de Worker bouwen, uitrollen, factiz.org
nakijken en, alleen in een open stand van `FACTIZ_VINDBAAR`, de nieuwe adressen aan IndexNow melden (PLAN #34.2bt). De stand staat na elke stap in `data/d1/<release>/uitrol.json`; na een fout begint een nieuwe aanroep bij de stap
die misging, zodat nooit twee keer in dezelfde database geïmporteerd wordt. De vorige database blijft staan.
"""

from __future__ import annotations

import argparse
import json
import shutil
import re
import sqlite3
import subprocess
import sys
import time
import urllib.error
import urllib.request
from datetime import date
from pathlib import Path
from typing import Callable

WORTEL = Path(__file__).resolve().parent.parent
MAP = WORTEL / "data" / "d1"
PUBLICATIE = WORTEL / "data" / "publicatie"
CONFIG = WORTEL / "site" / "wrangler.jsonc"
WRANGLER = WORTEL / "site" / "node_modules" / ".bin" / "wrangler"
SITE = "https://factiz.org"
AFZENDER = "FactizUitrolBot/1.0 (nakijken na een uitrol)"  # Cloudflare weigert die van urllib (1010); "Bot" telt als robot
LIVE = ("aanmaken", "importeren", "nakijken", "binding", "worker", "uitrollen", "controle", "melden")

_AKKOORD = re.compile(r'\d{4}-\d{2}-\d{2}, PO: "[^"\n]{2,}"')
_DATABASE = re.compile(r'factiz-\d{4}-\d{2}-\d{2}[a-z]?')
_ID = re.compile(r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}")
_BINDING = re.compile(r'(\{\s*"binding":\s*"DB",\s*"database_name":\s*")([^"]+)(",\s*"database_id":\s*")([^"]+)(")')
_UITGAVE = re.compile(r'("FACTIZ_UITGAVE":\s*")([^"]*)(")')
_RELEASE = re.compile(r'\d{4}-\d{2}-\d{2}[a-z]?')
_VERSIE = re.compile(r"Current Version ID:\s*([0-9a-f-]{36})")


class Weigering(Exception):
    """De stap mag zo niet, of het nakijken vond iets."""


# --- wat zonder het account te toetsen is ----------------------------------------------------------------------------

def lees_database(tekst: str) -> tuple[str, str]:
    """De database achter de binding `DB` in `wrangler.jsonc`: haar naam en id."""
    gevonden = _BINDING.findall(tekst)
    if len(gevonden) != 1:
        raise Weigering(f"wrangler.jsonc heeft {len(gevonden)} bindingen DB, verwacht 1")
    return gevonden[0][1], gevonden[0][3]


def kies_doel(databases: list[dict], live: str, meta_van: Callable[[str], dict], publicatie: Path) -> dict:
    """Welke database bijgewerkt kan worden: de enige Factiz-database naast de live en de tellingen, als de uitgave die
    erin staat (release en controlegetal in `meta`) hier nog op schijf staat. Nooit de database die de Worker leest."""
    andere = [d for d in databases if d["naam"].startswith("factiz-") and d["naam"] not in (live, "factiz-tellingen")]
    if len(andere) != 1:
        return {"soort": "vol", "reden": f"{len(andere)} databases naast de live en de tellingen, verwacht 1"}
    doel = andere[0]
    meta = meta_van(doel["naam"])
    van = meta.get("release")
    bestand = publicatie / str(van) / "publicatie.db"
    if not van or not bestand.exists():
        return {"soort": "vol", "reden": f"{doel['naam']} bevat uitgave {van}, die staat niet meer op deze Mac"}
    with sqlite3.connect(f"file:{bestand}?mode=ro", uri=True) as c:
        hier = dict(c.execute("SELECT sleutel, waarde FROM meta")).get("controlegetal")
    if hier != meta.get("controlegetal"):
        return {"soort": "vol", "reden": f"{doel['naam']} wijkt af van uitgave {van} op deze Mac"}
    return {"soort": "bijwerken", "naam": doel["naam"], "id": doel["id"], "van": van}


def lees_uitgave(tekst: str) -> str:
    """De uitgave die de Worker leest. Sinds het bijwerken (PO 2026-12-04) kan een database een latere uitgave bevatten
    dan haar naam zegt; dan staat de uitgave in `FACTIZ_UITGAVE` bij `vars`. Zonder dat veld: de naam van de database."""
    m = _UITGAVE.search(tekst)
    return m.group(2) if m else lees_database(tekst)[0].removeprefix("factiz-")


def zet_database(tekst: str, naam: str, id_: str, uitgave: str | None = None) -> str:
    """`wrangler.jsonc` met de binding `DB` naar een andere database, en `FACTIZ_UITGAVE` op de uitgave die erin staat;
    de rest blijft letterlijk zoals het was."""
    lees_database(tekst)
    if not _DATABASE.fullmatch(naam) or not _ID.fullmatch(id_):
        raise Weigering(f"geen geldige database: {naam!r}, {id_!r}")
    uitgave = uitgave or naam.removeprefix("factiz-")
    if not _RELEASE.fullmatch(uitgave):
        raise Weigering(f"geen geldige uitgave: {uitgave!r}")
    uit = _BINDING.sub(lambda m: f"{m.group(1)}{naam}{m.group(3)}{id_}{m.group(5)}", tekst)
    if _UITGAVE.search(uit):
        return _UITGAVE.sub(lambda m: f"{m.group(1)}{uitgave}{m.group(3)}", uit)
    if f"factiz-{uitgave}" == naam:
        return uit
    if not re.search(r'"vars":\s*\{', uit):
        raise Weigering(f"{naam} bevat uitgave {uitgave}, maar wrangler.jsonc heeft geen vars om dat in te zetten")
    return re.sub(r'"vars":\s*\{', lambda m: m.group(0) + f' "FACTIZ_UITGAVE": "{uitgave}",', uit, count=1)


def volgende_naam(bestaande: set[str], vandaag: str) -> str:
    """De eerste vrije naam: vandaag, anders vandaag met de volgende letter."""
    if vandaag not in bestaande:
        return vandaag
    for letter in "bcdefghijklmnopqrstuvwxyz":
        if vandaag + letter not in bestaande:
            return vandaag + letter
    raise Weigering(f"geen vrije naam meer op {vandaag}")


def akkoord(tekst: str) -> str:
    """Het akkoord van de PO zoals het bewaard wordt: de dag en haar woorden."""
    if not _AKKOORD.fullmatch(tekst or ""):
        raise Weigering("een uitrol vraagt het akkoord van de PO als '<datum>, PO: \"<haar woorden>\"'")
    return tekst


def niet_klaar(map_: Path, release: str) -> list[str]:
    """Wat van `voorbereiden` nog ontbreekt voor deze uitgave; leeg als `live` mag beginnen."""
    uit = []
    klaar = map_ / "klaar.json"
    if not klaar.exists():
        uit.append("de SQL voor D1 ontbreekt (voorbereiden)")
    elif (van := json.loads(klaar.read_text(encoding="utf-8")).get("release")) != release:
        uit.append(f"de SQL is van {van}, niet van {release}")
    index = map_ / "geheugen" / "index.json"
    if not index.exists():
        uit.append("het geheugen ontbreekt (voorbereiden)")
    elif (van := json.loads(index.read_text(encoding="utf-8")).get("release")) != release:
        uit.append(f"het geheugen is van {van}, niet van {release}")
    return uit


def al_live(config: str, release: str, stand: dict | None) -> bool:
    """Of deze uitgave al live staat: de Worker leest haar database al, of de stand zegt dat ze uitgerold is."""
    return lees_uitgave(config) == release or "uitrollen" in ((stand or {}).get("stappen") or {})


def voer_uit(stappen: dict[str, Callable[[dict], dict]], stand_pad: Path, *, akkoord_: str, release: str) -> dict:
    """De stappen van `live` in de vaste volgorde; na elke stap de stand op schijf, en wat al klaar is gaat niet nog eens.
    Een stap krijgt de stand, met wat de stappen ervoor vonden. Een fout stopt alles, de stand blijft."""
    stand = json.loads(stand_pad.read_text(encoding="utf-8")) if stand_pad.exists() else {"release": release, "stappen": {}}
    if stand.get("release") != release:
        raise Weigering(f"{stand_pad} hoort bij {stand.get('release')}, niet bij {release}")
    stand["akkoord"] = akkoord_
    stand_pad.parent.mkdir(parents=True, exist_ok=True)
    for naam in LIVE:
        if naam in stand["stappen"]:
            continue
        stand["stappen"][naam] = stappen[naam](stand)
        stand_pad.write_text(json.dumps(stand, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    return stand


def live_klopt(status: int, html: str, robots: str, release: str, stand: int = 0) -> list[str]:
    """Wat er op factiz.org nog niet klopt: de pagina, de uitgave (in het adres van het deelplaatje) en robots.txt, dicht
    in stand 0 en open met de sitemap in een open stand (PLAN #34.2bt)."""
    uit = []
    if status != 200:
        uit.append(f"de factcheckpagina gaf {status}")
    elif not re.search(r"\?v=" + re.escape(release) + r"(?![0-9a-z])", html):
        uit.append(f"factiz.org toont nog niet de uitgave {release}")
    from factiz_site.bewaking import groep_ster
    regels, ster = robots.splitlines(), groep_ster(robots)
    if not stand and "Disallow: /" not in ster:
        uit.append("robots.txt zet de site niet dicht")
    if stand and ("Disallow: /" in ster or f"Sitemap: {SITE}/sitemap.xml" not in regels):
        uit.append(f"robots.txt staat niet open zoals stand {stand} zegt")
    return uit


def versie_uit(uit: str) -> str:
    """De versie die wrangler na het uitrollen noemt; een fout of geen versie is een weigering."""
    fout = next((r for r in uit.splitlines() if "[ERROR]" in r), None)
    gevonden = _VERSIE.search(uit)
    if fout or not gevonden:
        raise Weigering(f"het uitrollen gaf geen versie{': ' + fout.strip() if fout else ''}")
    return gevonden.group(1)


# --- de stappen zelf -------------------------------------------------------------------------------------------------

def _druk(uit: str) -> None:  # pragma: no cover - uitvoer
    """Uitvoer van wrangler, zonder regels met het account of een adres."""
    for r in uit.splitlines():
        if r.strip() and not re.search(r"account|@", r, re.IGNORECASE):
            print("   ", r.rstrip())


def _draai(args: list[str], cwd: Path = WORTEL) -> str:  # pragma: no cover - roept een programma aan
    uit = subprocess.run(args, capture_output=True, text=True, cwd=cwd)
    if uit.returncode:
        _druk(uit.stdout[-3000:] + uit.stderr[-3000:])
        raise Weigering(f"{' '.join(Path(a).name if i == 0 else a for i, a in enumerate(args[:4]))} mislukte")
    return uit.stdout + uit.stderr


def _bestaande() -> set[str]:  # pragma: no cover - bestanden
    return {p.name for m in (PUBLICATIE, MAP) if m.exists() for p in m.iterdir() if p.is_dir()}


def voorbereiden(release: str | None) -> str:  # pragma: no cover - bouwt op de Mac
    from doublecheck import d1uitgave as d1
    from doublecheck import publiceren as pb

    naam = pb.releasenaam(release) if release else volgende_naam(_bestaande(), date.today().isoformat())
    stand_pad = MAP / naam / "uitrol.json"
    stand = json.loads(stand_pad.read_text(encoding="utf-8")) if stand_pad.exists() else None
    if al_live(CONFIG.read_text(encoding="utf-8"), naam, stand):
        raise Weigering(f"de uitgave {naam} staat al live; kies een nieuwe naam")
    bestand = PUBLICATIE / naam / "publicatie.db"
    print(f"uitgave {naam}")
    if bestand.exists():
        print("1. bouwen: er is al een uitgave, die blijft")
    else:
        print("1. bouwen ...", flush=True)
        _draai([sys.executable, "-m", "doublecheck.publiceren", "bouwen", "--release", naam])
    print("   nakijken:", pb.controleer(bestand))
    # dezelfde rijnummers als de uitgave die live staat (PO 2026-12-09: "Ja, eerst repareren"): anders schuift één nieuwe
    # pagina elke rij erachter op, en schrijft het bijwerken van D1 miljoenen rijen die niet anders zijn
    basis_naam = lees_uitgave(CONFIG.read_text(encoding="utf-8"))
    basis = PUBLICATIE / basis_naam / "publicatie.db"
    gelijk_pad = PUBLICATIE / naam / "rijnummers.json"     # naast de uitgave: `d1.schrijf` vervangt de map in data/d1
    eerder = json.loads(gelijk_pad.read_text(encoding="utf-8")) if gelijk_pad.exists() else {}
    if eerder.get("basis") == basis_naam:
        print(f"1b. rijnummers: al gelijk aan {basis_naam}")
    elif basis.exists() and basis_naam != naam:
        print(f"1b. rijnummers gelijk aan {basis_naam} ...", flush=True)
        verslag = d1.gelijk_rijnummers(bestand, basis)
        print("   nakijken:", pb.controleer(bestand))
        gelijk_pad.parent.mkdir(parents=True, exist_ok=True)
        gelijk_pad.write_text(json.dumps({"basis": basis_naam, "tabellen": verslag}, ensure_ascii=False, indent=1),
                              encoding="utf-8")
        for oud in ("klaar.json", "geheugen/index.json"):       # SQL en geheugen van vóór het uitlijnen gelden niet meer
            (MAP / naam / oud).unlink(missing_ok=True)
        print(f"   nieuw: {sum(t['nieuw'] for t in verslag.values()):,} rijen, de rest houdt zijn nummer")
    else:
        print(f"1b. rijnummers: de live uitgave {basis_naam} staat niet op deze Mac, dus niet uitgelijnd")
    klaar = MAP / naam / "klaar.json"
    with sqlite3.connect(f"file:{bestand}?mode=ro", uri=True) as c:
        getal = c.execute("SELECT waarde FROM meta WHERE sleutel = 'controlegetal'").fetchone()[0]
    if klaar.exists() and json.loads(klaar.read_text(encoding="utf-8")).get("controlegetal") == getal:
        print("2. de SQL voor D1: er al, voor deze uitgave")
    else:
        print("2. de SQL voor D1 ...", flush=True)
        k = d1.schrijf(bestand, MAP / naam)
        print(f"   {len(k['delen'])} delen, {sum(d['bytes'] for d in k['delen']) / 1e6:.1f} MB")
    index = MAP / naam / "geheugen" / "index.json"
    if index.exists() and json.loads(index.read_text(encoding="utf-8")).get("release") == naam:
        print("3. het geheugen: er al, voor deze uitgave")
    else:
        print("3. het geheugen ...", flush=True)
        _draai(["node", "site/scripts/geheugen.ts", str(bestand), str(MAP / naam / "geheugen")])
    ontbreekt = niet_klaar(MAP / naam, naam)
    if ontbreekt:
        raise Weigering("; ".join(ontbreekt))
    print(f"klaar op de Mac. Naar factiz.org, met een ja van de PO:\n"
          f"    python -m doublecheck.uitrol live {naam} --akkoord '<datum>, PO: \"<haar woorden>\"'")
    return naam


def _haal(adres: str) -> tuple[int, str]:  # pragma: no cover - het net
    verzoek = urllib.request.Request(adres, headers={"User-Agent": AFZENDER})
    try:
        with urllib.request.urlopen(verzoek, timeout=30) as r:
            return r.status, r.read().decode("utf-8", "replace")
    except urllib.error.HTTPError as fout:
        return fout.code, ""


def live(release: str, akkoord_tekst: str, vol: bool = False) -> dict:  # pragma: no cover - het account
    from doublecheck import d1uitgave as d1
    from doublecheck import indexnow
    from doublecheck import publiceren as pb

    akkoord_ = akkoord(akkoord_tekst)
    map_ = MAP / release
    ontbreekt = niet_klaar(map_, release)
    if ontbreekt:
        raise Weigering("eerst voorbereiden: " + "; ".join(ontbreekt))
    stand = json.loads((map_ / "uitrol.json").read_text(encoding="utf-8")) if (map_ / "uitrol.json").exists() else None
    # pas klaar na de laatste stap: mislukt het melden (2026-11-23, IndexNow op een ouder schema), dan gaat `live` daar verder
    if al_live(CONFIG.read_text(encoding="utf-8"), release, stand) and "melden" in ((stand or {}).get("stappen") or {}):
        raise Weigering(f"de uitgave {release} staat al live, is nagekeken en gemeld")
    if lees_uitgave(CONFIG.read_text(encoding="utf-8")) == release and not stand:
        raise Weigering(f"de Worker leest uitgave {release} al, maar zonder stand van deze uitrol: niets aangeraakt")
    klaar = json.loads((map_ / "klaar.json").read_text(encoding="utf-8"))
    pb.controleer(klaar["bron"])
    keuze: dict = {}
    if not (stand or {}).get("stappen", {}).get("aanmaken"):
        # de kosten van D1 (PO 2026-12-04): een volle nieuwe database kost ~7,8 miljoen geschreven rijen en ~1,5 GB. Dus
        # liever de vorige database bijwerken met alleen wat anders is; helemaal opnieuw inlezen alleen na overleg
        # (`--vol`, en het akkoord noemt dat) en met ruimte onder de 5 GB
        from factiz_site import d1gebruik
        databases, _ = d1gebruik.meten()
        keuze = kies_doel(databases, lees_database(CONFIG.read_text(encoding="utf-8"))[0],
                          lambda naam: {r["sleutel"]: r["waarde"] for r in d1.d1_vraag(naam)("SELECT sleutel, waarde FROM meta")},
                          PUBLICATIE)
        if keuze.get("soort") == "bijwerken" and not vol:
            print(f"0. bijwerken: {keuze['naam']} bevat {keuze['van']}, de Worker leest die niet; alleen wat anders is gaat "
                  "erin", flush=True)
        else:
            if not vol:
                raise Weigering(f"bijwerken kan niet ({keuze.get('reden')}); een volle inleesbeurt (~7,8 miljoen "
                                "geschreven rijen) alleen na overleg met de PO: dan --vol, met een akkoord dat dat noemt")
            redenen = d1gebruik.ruimte_voor_uitrol(databases, Path(klaar["bron"]).stat().st_size, vol=True)
            if redenen:
                raise Weigering("D1: " + "; ".join(redenen))
            keuze = {"soort": "vol"}

    def aanmaken(s):
        if keuze["soort"] == "bijwerken":
            print(f"1. de database {keuze['naam']} wordt bijgewerkt, geen nieuwe", flush=True)
            return {k: keuze[k] for k in ("naam", "id", "soort", "van")}
        print("1. de database aanmaken ...", flush=True)
        return {**d1.aanmaken(release, d1.wrangler), "soort": "vol"}

    def importeren(s):
        doel = s["stappen"]["aanmaken"]
        naam = doel["naam"]
        if doel.get("soort") == "bijwerken":
            verschil = map_ / f"verschil-{doel['van']}"
            # de rijnummers gelijk aan de uitgave die in deze database staat (2026-12-09): voorbereiden lijnde uit op de
            # live uitgave, maar bijgewerkt wordt de andere, en een sleutel op een ander nummer botst in D1
            gelijk_pad = PUBLICATIE / release / "rijnummers.json"
            gelijk = json.loads(gelijk_pad.read_text(encoding="utf-8")) if gelijk_pad.exists() else {}
            if gelijk.get("basis") != doel["van"]:
                print(f"2a. rijnummers gelijk aan {doel['van']} ...", flush=True)
                verslag = d1.gelijk_rijnummers(klaar["bron"], PUBLICATIE / doel["van"] / "publicatie.db")
                pb.controleer(klaar["bron"])
                gelijk_pad.write_text(json.dumps({"basis": doel["van"], "tabellen": verslag}, ensure_ascii=False,
                                                 indent=1), encoding="utf-8")
                shutil.rmtree(verschil, ignore_errors=True)
                print("2b. het geheugen opnieuw, op dezelfde rijnummers ...", flush=True)
                _draai(["node", "site/scripts/geheugen.ts", klaar["bron"], str(map_ / "geheugen")])
            if not (verschil / "klaar.json").exists():
                print(f"2. het verschil van {doel['van']} naar {release} schrijven ...", flush=True)
                d1.schrijf_verschil(PUBLICATIE / doel["van"] / "publicatie.db", klaar["bron"], verschil)
            rijen = json.loads((verschil / "klaar.json").read_text(encoding="utf-8"))["rijen"]
            print(f"2. bijwerken in {naam}: {rijen:,} rijen anders (helemaal opnieuw inlezen: ~7,8 miljoen) ...", flush=True)
            return d1.bijwerken(verschil, naam, vraag=d1.d1_vraag(naam), voer_uit=d1.wrangler)
        print(f"2. importeren in {naam} ...", flush=True)
        return d1.importeren(map_, naam, vraag=d1.d1_vraag(naam), voer_uit=d1.wrangler)

    def nakijken(s):
        naam = s["stappen"]["aanmaken"]["naam"]
        print(f"3. {naam} naast de uitgave leggen ...", flush=True)
        v = d1.nakijken(klaar["bron"], d1.d1_vraag(naam))
        return {"tabellen": len(v["tabellen"]), "zoekvragen": v["zoekvragen"], "release": v["release"]}

    def binding(s):
        nieuw = s["stappen"]["aanmaken"]
        tekst = CONFIG.read_text(encoding="utf-8")
        vorige, vorige_uitgave = lees_database(tekst), lees_uitgave(tekst)
        CONFIG.write_text(zet_database(tekst, nieuw["naam"], nieuw["id"], release), encoding="utf-8")
        print(f"4. de Worker leest voortaan {nieuw['naam']} met uitgave {release} (was {vorige[0]}, {vorige_uitgave})")
        return {"vorige": {"naam": vorige[0], "id": vorige[1], "uitgave": vorige_uitgave}, "nieuw": nieuw}

    def worker(s):
        print("5. de Worker bouwen ...", flush=True)
        _draai(["npm", "--prefix", "site", "run", "build:worker"])
        return {"gebouwd": True}

    def uitrollen(s):
        print("6. uitrollen naar factiz.org ...", flush=True)
        uit = _draai([str(WRANGLER), "deploy", "--config", "dist-worker/server/wrangler.json"], cwd=WORTEL / "site")
        _druk("\n".join(r for r in uit.splitlines() if re.search(r"custom domain|Version ID|env\.DB", r)))
        return {"versie": versie_uit(uit)}

    def controle(s):
        with sqlite3.connect(f"file:{klaar['bron']}?mode=ro", uri=True) as c:
            nummer = c.execute("SELECT nummer FROM pagina ORDER BY nummer LIMIT 1").fetchone()[0]
        print(f"7. factiz.org nakijken (/fact-checks/{nummer}/) ...", flush=True)
        problemen: list[str] = []
        for _ in range(12):
            status, html = _haal(f"{SITE}/fact-checks/{nummer}/")
            problemen = live_klopt(status, html, _haal(f"{SITE}/robots.txt")[1], release, indexnow.stand_uit(
                CONFIG.read_text(encoding="utf-8")))
            # de sitemap legde op 2026-12-15 na twee uitrollen de database stil (PLAN #37.35): nu hoort hij meteen te antwoorden
            if not problemen and indexnow.stand_uit(CONFIG.read_text(encoding="utf-8")) and \
                    _haal(f"{SITE}/sitemap.xml")[0] != 200:
                problemen = ["/sitemap.xml antwoordt niet met 200"]
            if not problemen:
                return {"pagina": nummer}
            time.sleep(10)
        raise Weigering("factiz.org: " + "; ".join(problemen))

    def melden(s):
        # IndexNow (PLAN #34.2bt): alleen in een open stand, en alleen wat sinds de vorige uitgave nieuw of anders is
        config = CONFIG.read_text(encoding="utf-8")
        st = indexnow.stand_uit(config)
        b = s["stappen"]["binding"]["vorige"]
        vorige = PUBLICATIE / (b.get("uitgave") or b["naam"].removeprefix("factiz-")) / "publicatie.db"
        print(f"8. IndexNow ({f'stand {st}' if st else 'dicht, niets gemeld'}) ...", flush=True)
        return indexnow.melden(st, vorige if vorige.exists() else None, klaar["bron"],
                               open_talen=indexnow.talen_uit(config))

    stand = voer_uit({"aanmaken": aanmaken, "importeren": importeren, "nakijken": nakijken, "binding": binding,
                      "worker": worker, "uitrollen": uitrollen, "controle": controle, "melden": melden},
                     map_ / "uitrol.json", akkoord_=akkoord_, release=release)
    b = stand["stappen"]["binding"]
    print(f"live: uitgave {release} op {b['nieuw']['naam']}, versie {stand['stappen']['uitrollen']['versie']}.\n"
          f"De vorige database {b['vorige']['naam']} blijft staan. Terug: `npx wrangler rollback` vanuit site/ (de vorige "
          f"versie met haar eigen database) en `git checkout site/wrangler.jsonc`.\n"
          f"Nog te doen: site/wrangler.jsonc committen.")
    return stand


def main() -> None:  # pragma: no cover - CLI
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("stap", choices=["voorbereiden", "live"])
    p.add_argument("release", nargs="?", help="live: de uitgave die voorbereid is")
    p.add_argument("--release", dest="naam", help="voorbereiden: de naam (standaard de eerste vrije)")
    p.add_argument("--akkoord", help="live: '<datum>, PO: \"<haar woorden>\"'")
    p.add_argument("--vol", action="store_true",
                   help="live: een nieuwe database helemaal inlezen (~7,8 miljoen rijen), alleen na overleg met de PO")
    a = p.parse_args()
    from doublecheck import d1uitgave as d1
    from doublecheck import publiceren as pb
    try:
        if a.stap == "voorbereiden":
            voorbereiden(a.naam or a.release)
        else:
            if not a.release:
                raise Weigering("live vraagt de uitgave, bijvoorbeeld 2026-11-17")
            live(pb.releasenaam(a.release), a.akkoord or "", a.vol)
    except (Weigering, d1.Weigering, pb.Weigering) as fout:
        print(f"geweigerd: {fout}", file=sys.stderr)
        raise SystemExit(1)


if __name__ == "__main__":  # pragma: no cover
    main()
