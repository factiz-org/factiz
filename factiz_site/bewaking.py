"""Bewaking van factiz.org (PLAN #34.2bv).

    python -m factiz_site.bewaking [--n 12] [--zonder-d1] [--melding]

Vraagt de vaste pagina's en robots.txt op, en een stel willekeurige factchecks met hun deelplaatje (elke keer andere, en het
deelplaatje zonder versie in het adres, dus nooit uit de cache): zo ziet ze ook een verzoek dat Workers afbreekt, dat de
Worker zelf niet meer kan tellen. Daarnaast leest ze de storingen (antwoorden van 500 of hoger) die de Worker telde, uit de D1
`factiz-tellingen`, alleen lezen. Sinds 2026-12-15 (PO: "Yes, build them") ook of er iets veranderde dat wij niet deden:
een uitrol die niet van deze Mac komt, een vaste pagina die anders is terwijl de uitrol dezelfde bleef, een script, frame of
formulier van een ander, en een factcheck zonder de bewering uit de uitgave. robots.txt moet passen bij de stand van `FACTIZ_VINDBAAR` in site/wrangler.jsonc.

Elke keer één regel in `data/bewaking/log.jsonl`: goed, of wat er mis is. Met `--melding` op een Mac een melding bij een
probleem; geen mail en geen dienst van een ander. Als robot (de User-Agent zegt Bot), dus het telt niet als bezoek. Elke
dag: `deploy/org.factiz.bewaking.plist`.
"""

from __future__ import annotations

import hashlib
import html as htmllib
import json
import random
import re
import sqlite3
import subprocess
import sys
import time
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from pathlib import Path

from factiz_site import i18n, tellen

WORTEL = Path(__file__).resolve().parent.parent
CONFIG = WORTEL / "site" / "wrangler.jsonc"
PUBLICATIE = WORTEL / "data" / "publicatie"
LOG = WORTEL / "data" / "bewaking" / "log.jsonl"
SITE = "https://factiz.org"
AFZENDER = "FactizBewakingBot/1.0 (nakijken van factiz.org)"    # Cloudflare weigert die van urllib (1010); Bot telt als robot
TELLINGEN = "factiz-tellingen"
VAST = ("/", "/nl/", "/fact-checks/", "/themes/", "/dossiers/", "/about/")
WORKER = "factiz-site"
BOUW = WORTEL / "site" / "dist-worker" / "server"
EIGEN = {"factiz.org", "www.factiz.org"}
# waar een vaste pagina naartoe mag linken, buiten de site zelf (de voet en Over Factiz)
LINKS = EIGEN | {"github.com", "ideelab.nl", "www.gnu.org", "creativecommons.org"}
TRAAG = 20.0                        # seconden: langer is een probleem, ook als het antwoord goed is


def stand_uit(config: str) -> int:
    """De stand van `FACTIZ_VINDBAAR` in `vars` van site/wrangler.jsonc: 1, 2 of 3, anders 0 (dicht)."""
    m = re.search(r'"FACTIZ_VINDBAAR"\s*:\s*"([0-9])"', config or "")
    return int(m.group(1)) if m and m.group(1) in ("1", "2", "3") else 0


def talen_uit(config: str) -> tuple[str, ...]:
    """De talen van `FACTIZ_TALEN_OPEN` in site/wrangler.jsonc, alleen in stand 2 (`site/src/lib/vindbaar.js`)."""
    m = re.search(r'"FACTIZ_TALEN_OPEN"\s*:\s*"([^"]*)"', config or "")
    return tuple(t.strip() for t in m.group(1).split(",") if t.strip()) if m and stand_uit(config) == 2 else ()


def uitgave_uit(config: str) -> str | None:
    """De uitgave die de Worker leest: `FACTIZ_UITGAVE` bij vars (sinds het bijwerken, 2026-12-04), anders de naam van de
    database `factiz-<uitgave>` in de binding DB."""
    m = re.search(r'"FACTIZ_UITGAVE":\s*"([0-9a-z-]+)"', config or "")
    if m:
        return m.group(1)
    m = re.search(r'"binding":\s*"DB",\s*"database_name":\s*"factiz-([0-9a-z-]+)"', config or "")
    return m.group(1) if m else None


def kies(bestand: Path, n: int, rng: random.Random) -> list[str]:
    """`n` willekeurige factchecks uit de uitgave: elke keer andere, zodat ze niet uit de cache komen."""
    with sqlite3.connect(f"file:{bestand}?mode=ro", uri=True) as c:
        nummers = [r[0] for r in c.execute("SELECT nummer FROM pagina")]
    return rng.sample(nummers, min(n, len(nummers)))


def adressen(nummers: list[str], rng: random.Random) -> list[str]:
    """De vaste pagina's, robots.txt, en per factcheck de pagina en het deelplaatje, in een willekeurige sitetaal."""
    uit = [*VAST, "/robots.txt"]
    for nummer in nummers:
        taal = rng.choice(i18n.TALEN)
        uit += [i18n.pad(taal, "fact-checks", nummer), f"/deelbeeld/{taal}/{nummer}.jpg"]
    return uit


def robots_klopt(robots: str, stand: int) -> str | None:
    """Of robots.txt past bij de stand: dicht in stand 0, open met de sitemap in een open stand. Dicht of open gaat over de
    groep van elke robot (`*`), niet over de robots die geweerd zijn."""
    regels, ster = robots.splitlines(), groep_ster(robots)
    if not stand and "Disallow: /" not in ster:
        return "robots.txt staat open, maar de stand is 0"
    if stand and ("Disallow: /" in ster or f"Sitemap: {SITE}/sitemap.xml" not in regels):
        return f"robots.txt past niet bij stand {stand}"
    return None


def groep_ster(robots: str) -> list[str]:
    """De regels van de groep `User-agent: *` (RFC 9309): wat voor elke robot zonder eigen groep geldt. Een groep van een
    geweerde robot met `Disallow: /` (PO 2026-12-04) zet de site niet dicht."""
    uit, binnen = [], False
    for regel in robots.splitlines():
        if regel.lower().startswith("user-agent:"):
            if binnen and uit and not uit[-1].lower().startswith("user-agent:"):
                binnen = False
            if regel.split(":", 1)[1].strip() == "*":
                binnen = True
        elif not regel.strip():
            continue
        if binnen:
            uit.append(regel)
    return uit


def storingen(rijen: list[tuple]) -> dict[str, int]:
    """Per dag het aantal storingen uit de tellingen (dag, wat, taal, n)."""
    uit: dict[str, int] = {}
    for dag, wat, _, n in rijen:
        if wat == "storing":
            uit[dag] = uit.get(dag, 0) + n
    return dict(sorted(uit.items()))


def vreemd(pad: str, html: str) -> list[str]:
    """Wat er op een pagina staat dat er niet hoort: een script, frame, formulier of doorverwijzing van een ander, en op een
    vaste pagina een link naar een site die er niet hoort. Een factcheck linkt naar haar bronnen, dus daar tellen links niet."""
    uit = set()
    for tag in re.findall(r"<(?:script|iframe|object|embed|form|base|link|meta)\b[^>]*>", html, re.I):
        naam = re.match(r"<(\w+)", tag).group(1).lower()
        if naam in ("iframe", "object", "embed", "base"):
            uit.add(f"<{naam}>")
        if naam == "meta":
            if re.search(r"http-equiv\s*=\s*[\"']?refresh", tag, re.I):
                uit.add("<meta refresh>")
            continue
        if naam == "link" and not re.search(r"rel\s*=\s*[\"']?[^\"'>]*(stylesheet|preload|modulepreload|icon)", tag, re.I):
            continue
        host = _host(tag, "src|href|action")
        if host and host not in EIGEN:
            uit.add(f"<{naam}> van {host}")
    if pad in VAST:
        for tag in re.findall(r"<a\b[^>]*>", html, re.I):
            host = _host(tag, "href")
            if host and host not in LINKS:
                uit.add(f"link naar {host}")
    return sorted(uit)


def _host(tag: str, sleutels: str) -> str | None:
    m = re.search(rf"\b(?:{sleutels})\s*=\s*[\"']?\s*(?:https?:)?//([^/\"'\s>?#]+)", tag, re.I)
    return m.group(1).lower() if m else None


def _tekst(html: str) -> str:
    return " ".join(htmllib.unescape(re.sub(r"<[^>]+>", "", html)).split()).casefold()


def afdruk(html: str) -> str:
    return hashlib.sha256(html.encode("utf-8")).hexdigest()[:16]


def verandering(antwoorden: dict, versie: dict | None, vorige: dict | None, beweringen: dict[str, str] | None = None,
                gebouwd: str | None = None) -> tuple[list[str], dict[str, str]]:
    """Wat er anders is zonder dat wij het deden, en de afdrukken van de vaste pagina's voor de volgende ronde.

    `versie`: {"id", "tijd"} van de uitrol die live staat; `gebouwd`: wanneer de Worker op deze Mac het laatst gebouwd is.
    Bij dezelfde uitrol is een vaste pagina elke keer byte voor byte gelijk, uit de cache of opnieuw gemaakt."""
    problemen, afdrukken, vorige = [], {}, vorige or {}
    for pad, (status, _, lijf) in antwoorden.items():
        if status != 200 or not lijf or pad == "/robots.txt":
            continue
        problemen += [f"{pad}: {v}, dat hoort er niet" for v in vreemd(pad, lijf)]
        if pad in VAST:
            afdrukken[pad] = afdruk(lijf)
        bewering = (beweringen or {}).get(pad)
        if bewering and " ".join(bewering.split()).casefold() not in _tekst(lijf):
            problemen.append(f"{pad} toont niet de bewering uit de uitgave")
    eerder, nu = (vorige.get("versie") or {}).get("id"), (versie or {}).get("id")
    if eerder and nu and eerder != nu and (gebouwd is None or gebouwd < str(vorige.get("tijd"))):
        problemen.append(f"een nieuwe uitrol ({nu[:8]}, {versie['tijd'][:16]}) die niet op deze Mac gebouwd is")
    if eerder and eerder == nu:
        for pad, a in afdrukken.items():
            if (vorige.get("afdrukken") or {}).get(pad, a) != a:
                problemen.append(f"{pad} is veranderd zonder uitrol")
    return problemen, afdrukken


def lees_versie(uit: str) -> dict | None:
    """De uitrol die live staat, uit `wrangler deployments list --json`: de laatste."""
    rijen = json.loads(uit[uit.index("["):])
    if not rijen:
        return None
    laatste = max(rijen, key=lambda r: r["created_on"])
    return {"id": laatste["versions"][0]["version_id"], "tijd": laatste["created_on"]}


def _versie() -> dict | None:  # pragma: no cover - het account, alleen lezen
    uit = subprocess.run([str(tellen.WRANGLER), "deployments", "list", "--name", WORKER, "--json"], cwd=WORTEL / "site",
                         capture_output=True, text=True, timeout=120)
    if uit.returncode:
        raise SystemExit("de uitrol die live staat niet gelezen")
    return lees_versie(uit.stdout)


def _gebouwd() -> str | None:  # pragma: no cover - bestanden
    tijden = [p.stat().st_mtime for p in BOUW.rglob("*") if p.is_file()] if BOUW.exists() else []
    return datetime.fromtimestamp(max(tijden), timezone.utc).isoformat(timespec="seconds") if tijden else None


def beweringen_uit(bestand: Path, paden: list[str]) -> dict[str, str]:
    """Per factcheckpagina de bewering uit de uitgave. Niet bij een afgeschermde pagina (daar kan een naam weg zijn) en niet
    bij een eigen factcheck (die stuurt door naar de Radar)."""
    uit = {}
    with sqlite3.connect(f"file:{bestand}?mode=ro", uri=True) as c:
        over = {r[0] for r in c.execute("SELECT pagina FROM afscherming UNION "
                                        "SELECT pagina FROM check_ WHERE bron = 'factiz-redactie'")}
        for pad in paden:
            m = re.search(r"/fact-checks/([0-9a-f]{16})/$", pad)
            rij = c.execute("SELECT bewering FROM pagina WHERE nummer = ?", (m.group(1),)).fetchone() if m else None
            if rij and m.group(1) not in over:
                uit[pad] = rij[0]
    return uit


def _haal(pad: str) -> tuple[int, float, str]:  # pragma: no cover - het net
    begin = time.monotonic()
    verzoek = urllib.request.Request(SITE + pad, headers={"User-Agent": AFZENDER})
    try:
        with urllib.request.urlopen(verzoek, timeout=45) as r:
            lijf = r.read()
            return r.status, time.monotonic() - begin, "" if pad.endswith(".jpg") else lijf.decode("utf-8", "replace")
    except urllib.error.HTTPError as fout:
        return fout.code, time.monotonic() - begin, ""
    except Exception as fout:                      # een afgebroken verbinding, een time-out
        return 0, time.monotonic() - begin, type(fout).__name__


def nakijken(paden: list[str], stand: int, rijen: list[tuple] | None, vorige: dict | None, haal=_haal,
             dag: str | None = None, versie: dict | None = None, beweringen: dict[str, str] | None = None,
             gebouwd: str | None = None) -> dict:
    """Eén ronde: elk adres goed en op tijd, robots.txt bij de stand, en geen nieuwe storing sinds de vorige ronde."""
    with ThreadPoolExecutor(4) as pool:
        antwoorden = dict(zip(paden, pool.map(haal, paden)))
    problemen = []
    for pad, (status, duur, _) in antwoorden.items():
        if status != 200:
            problemen.append(f"{pad} gaf {status or 'geen antwoord'}")
        elif duur > TRAAG:
            problemen.append(f"{pad} duurde {duur:.0f} s")
    robots = antwoorden.get("/robots.txt")
    if robots and robots[0] == 200:
        fout = robots_klopt(robots[2], stand)
        if fout:
            problemen.append(fout)
    per_dag = storingen(rijen) if rijen is not None else None
    if per_dag is not None:
        # elke dag sinds de vorige ronde, niet alleen vandaag: een storing na de ronde van gisteren telt ook (2026-11-27)
        dag = dag or datetime.now(timezone.utc).date().isoformat()
        sinds = str((vorige or {}).get("tijd") or dag)[:10]
        eerder = (vorige or {}).get("storingen") or {}
        for d in sorted(per_dag):
            if d >= sinds and per_dag[d] > eerder.get(d, 0):
                wanneer = "vandaag" if d == dag else f"op {d}"
                problemen.append(f"{per_dag[d] - eerder.get(d, 0)} nieuwe storing(en) {wanneer}, {per_dag[d]} samen")
    anders, afdrukken = verandering(antwoorden, versie, vorige, beweringen, gebouwd)
    problemen += anders
    if versie is None:                             # niet te lezen: de volgende ronde vergelijkt met wat er het laatst bekend was
        versie, afdrukken = (vorige or {}).get("versie"), (vorige or {}).get("afdrukken") or {}
    tijden = sorted(d for _, d, _ in antwoorden.values())
    return {"tijd": datetime.now(timezone.utc).isoformat(timespec="seconds"), "goed": not problemen,
            "problemen": problemen, "gevraagd": len(paden), "stand": stand,
            "mediaan_s": round(tijden[len(tijden) // 2], 2) if tijden else None, "storingen": per_dag,
            "versie": versie, "afdrukken": afdrukken}


def _vorige() -> dict | None:
    if not LOG.exists():
        return None
    regels = LOG.read_text(encoding="utf-8").strip().splitlines()
    return json.loads(regels[-1]) if regels else None


def _melding(tekst: str) -> None:  # pragma: no cover - alleen op een Mac
    if sys.platform == "darwin":
        script = f"display notification {json.dumps(tekst[:200])} with title \"factiz.org\""
        subprocess.run(["osascript", "-e", script], check=False)


def main() -> None:  # pragma: no cover - CLI
    n = int(sys.argv[sys.argv.index("--n") + 1]) if "--n" in sys.argv else 12
    config = CONFIG.read_text(encoding="utf-8")
    rng = random.Random()
    release = uitgave_uit(config)
    bestand = PUBLICATIE / release / "publicatie.db" if release else None
    nummers = kies(bestand, n, rng) if bestand and bestand.exists() else []
    rijen, versie, d1_fout = None, None, None
    if "--zonder-d1" not in sys.argv:
        try:
            rijen = tellen.rijen_d1(TELLINGEN, dagen=2)
            versie = _versie()
        except SystemExit as fout:          # wrangler niet aangemeld of geen net: de pagina's toch nakijken
            d1_fout = str(fout)[:200]
    paden = adressen(nummers, rng)
    uit = nakijken(paden, stand_uit(config), rijen, _vorige(), versie=versie, gebouwd=_gebouwd(),
                   beweringen=beweringen_uit(bestand, paden) if nummers else None)
    if not nummers:
        uit["opmerking"] = f"geen uitgave {release} op deze Mac: alleen de vaste pagina's nagekeken"
    if d1_fout:
        uit["problemen"].append(f"het account niet gelezen: {d1_fout}")
        uit["goed"] = False
    LOG.parent.mkdir(parents=True, exist_ok=True)
    with LOG.open("a", encoding="utf-8") as f:
        f.write(json.dumps(uit, ensure_ascii=False) + "\n")
    print(("goed" if uit["goed"] else "PROBLEEM") + f": {uit['gevraagd']} adressen, mediaan {uit['mediaan_s']} s, "
          f"storingen {uit['storingen']}" + "".join(f"\n- {p}" for p in uit["problemen"]))
    if not uit["goed"] and "--melding" in sys.argv:
        _melding("; ".join(uit["problemen"]))
    sys.exit(0 if uit["goed"] else 1)


if __name__ == "__main__":  # pragma: no cover
    main()
