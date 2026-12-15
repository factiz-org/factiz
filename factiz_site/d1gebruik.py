"""Het gebruik van D1 op het account, tegen wat in het abonnement zit (PO 2026-12-04: "let hier scherp op").

    python -m factiz_site.d1gebruik [--melding]

De aanleiding: een melding van Cloudflare op 2026-12-04, $63,57 in de periode van 14 november tot 14 december, boven het
maandbudget van $50. Elke uitgave werd in zijn geheel in een nieuwe database ingelezen (~7,8 miljoen geschreven rijen per
keer, 26 keer sinds 14 november) en er stonden acht kopieën van samen 11,9 GB.

Geen dagelijkse controle (PO 2026-12-04: "alleen als we grote werkzaamheden doen en de volle database inlezen moeten
we dit even overleggen + oude versies weggooien om onder de 5GB te blijven"). Twee dingen:
- `uitrol live` vraagt `ruimte_voor_uitrol` voor het aanmaken van een nieuwe database: een volle inleesbeurt alleen na
  overleg (`--vol`, met het akkoord van de PO), en nooit als de opslag daarmee boven de 5 GB komt of er al drie
  Factiz-databases staan; dan eerst de oudste weg, met een ja.
- Met de hand, bij groot werk: `python -m factiz_site.d1gebruik` geeft één regel in `data/bewaking/d1.jsonl` met de grootte
  van elke database en de geschreven en gelezen rijen van de laatste 24 uur (`wrangler d1 list` en `wrangler d1 info`,
  alleen lezen), naast wat inbegrepen is in de factuurperiode (van de 14e tot de 14e).
- Sinds de factuur van 2026-12-14 ($89,92: $73 voor D1, $10,08 voor rekentijd; PO: "voor de volgende maand moeten we
  daarop letten") ook de rekentijd en de verzoeken van alle Workers op het account, per dag uit de GraphQL Analytics API
  van Cloudflare (`workersInvocationsAdaptive`, alleen lezen, met de aanmelding van wrangler), doorgetrokken tot het eind
  van de periode: die gaan gelijkmatig mee met de bezoekers.
"""
from __future__ import annotations

import json
import subprocess
import sys
from datetime import date, datetime, timezone
from pathlib import Path

WORTEL = Path(__file__).resolve().parent.parent
LOG = WORTEL / "data" / "bewaking" / "d1.jsonl"
WRANGLER = WORTEL / "site" / "node_modules" / ".bin" / "wrangler"

# Workers Paid, D1 (developers.cloudflare.com/d1/platform/pricing): per maand inbegrepen, en de prijs daarboven
INBEGREPEN = {"opslag": 5_000_000_000, "geschreven": 50_000_000, "gelezen": 25_000_000_000}
PRIJS = {"opslag": 0.75 / 1e9, "geschreven": 1.00 / 1e6, "gelezen": 0.001 / 1e6}   # per byte-maand en per rij
WAARSCHUW = 0.8          # vanaf 80% van wat inbegrepen is een melding
FACTUURDAG = 14          # de periode loopt van de 14e tot de 14e
FACTIZ_HOOGSTENS = 3     # de live uitgave, de vorige en factiz-tellingen
RIJEN_PER_UITGAVE = 7_800_000

# Workers Paid (developers.cloudflare.com/workers/platform/pricing): per maand inbegrepen, en de prijs daarboven
WORKERS_INBEGREPEN = {"rekentijd_ms": 30_000_000, "verzoeken": 10_000_000}
WORKERS_PRIJS = {"rekentijd_ms": 0.02 / 1e6, "verzoeken": 0.30 / 1e6}

# wat vóór de eerste meting al vaststond: de periode waarin de grens al over was
BEKEND = {"2026-11-14": {"geschreven_over": True,
                         "bron": "melding van Cloudflare 2026-12-04: $63,57, 26 volle uitgaven ingelezen"}}


def periode_begin(dag: date) -> date:
    """De eerste dag van de factuurperiode waarin `dag` valt."""
    if dag.day >= FACTUURDAG:
        return dag.replace(day=FACTUURDAG)
    jaar, maand = (dag.year, dag.month - 1) if dag.month > 1 else (dag.year - 1, 12)
    return date(jaar, maand, FACTUURDAG)


def periode_eind(begin: date) -> date:
    jaar, maand = (begin.year, begin.month + 1) if begin.month < 12 else (begin.year + 1, 1)
    return date(jaar, maand, FACTUURDAG)


def in_periode(log: list[dict], dag: date) -> list[dict]:
    """De regels van de periode van `dag`, één per dag (de laatste telt)."""
    begin = periode_begin(dag)
    per_dag = {r["dag"]: r for r in log if begin.isoformat() <= r["dag"] <= dag.isoformat()}
    return [per_dag[d] for d in sorted(per_dag)]


def beoordeel(databases: list[dict], log: list[dict], dag: date, workers: dict[str, dict] | None = None) -> dict:
    """De stand nu en aan het eind van de periode, met elk probleem in gewone woorden.

    `databases`: [{"naam", "grootte"}] van het hele account; `log`: de dagregels met `geschreven_24h` en `gelezen_24h`."""
    begin, eind = periode_begin(dag), periode_eind(periode_begin(dag))
    regels = in_periode(log, dag)
    dagen_gemeten = len(regels)
    dagen_periode = (eind - begin).days
    opslag = sum(d["grootte"] for d in databases)
    uit = {"dag": dag.isoformat(), "periode": [begin.isoformat(), eind.isoformat()], "opslag": opslag,
           "dagen_gemeten": dagen_gemeten, "problemen": []}
    for soort in ("geschreven", "gelezen"):
        som = sum(r.get(f"{soort}_24h", 0) for r in regels)
        uit[soort] = som
        # gelezen gaat gelijkmatig mee met de bezoekers en mag doorgetrokken worden; geschreven komt in stoten bij een
        # uitrol, dus daar telt alleen wat er al is (doortrekken gaf op 2026-12-04 $430)
        uit[f"{soort}_prognose"] = (round(som / dagen_gemeten * dagen_periode)
                                    if dagen_gemeten and soort == "gelezen" else None)
    p = uit["problemen"]
    if opslag > INBEGREPEN["opslag"] * WAARSCHUW:
        p.append(f"opslag {opslag / 1e9:.2f} GB van {INBEGREPEN['opslag'] / 1e9:.0f} GB inbegrepen")
    factiz = sorted(d["naam"] for d in databases if d["naam"].startswith("factiz-"))
    if len(factiz) > FACTIZ_HOOGSTENS:
        p.append(f"{len(factiz)} Factiz-databases, hoogstens {FACTIZ_HOOGSTENS} (live, vorige, tellingen): "
                 + ", ".join(factiz))
    if BEKEND.get(begin.isoformat(), {}).get("geschreven_over"):
        p.append(f"geschreven rijen al boven de {INBEGREPEN['geschreven'] / 1e6:.0f} miljoen in deze periode "
                 f"(tot {eind.isoformat()}): elke uitrol kost nu ~${RIJEN_PER_UITGAVE * PRIJS['geschreven']:.0f}")
    for soort in ("geschreven", "gelezen"):
        grens = INBEGREPEN[soort]
        for waarde, wat in ((uit[soort], "tot nu"), (uit[f"{soort}_prognose"], "verwacht tot het eind")):
            if waarde is not None and waarde > grens * WAARSCHUW:
                p.append(f"{soort} rijen {wat} {_aantal(waarde)} van {_aantal(grens)} inbegrepen")
                break
    uit["kosten_boven"] = round(sum(max(0, (uit[f"{s}_prognose"] or uit[s]) - INBEGREPEN[s]) * PRIJS[s]
                                    for s in ("geschreven", "gelezen"))
                                + max(0, opslag - INBEGREPEN["opslag"]) * PRIJS["opslag"], 2)
    if BEKEND.get(begin.isoformat(), {}).get("geschreven_over"):
        uit["kosten_boven"] = None      # wat er vóór de eerste meting geschreven werd, weet alleen Cloudflare
    if workers is not None:
        uit.update(beoordeel_workers(workers, dag))
        p.extend(uit.pop("workers_problemen"))
        if uit["kosten_boven"] is not None:
            uit["kosten_boven"] = round(uit["kosten_boven"] + uit["workers_kosten_boven"], 2)
    uit["goed"] = not p
    return uit


def beoordeel_workers(per_dag: dict[str, dict], dag: date) -> dict:
    """Rekentijd en verzoeken van alle Workers in de periode van `dag`, tegen wat inbegrepen is.

    `per_dag`: {"2026-12-14": {"rekentijd_ms": ..., "verzoeken": ...}}. Doorgetrokken op de hele dagen die er al zijn
    (vandaag is nog niet om); zonder hele dag nog niet."""
    begin, eind = periode_begin(dag), periode_eind(periode_begin(dag))
    dagen = {d: v for d, v in per_dag.items() if begin.isoformat() <= d <= dag.isoformat()}
    heel = [v for d, v in dagen.items() if d < dag.isoformat()]
    dagen_periode = (eind - begin).days
    uit, problemen, kosten = {"workers_dagen": len(heel)}, [], 0.0
    for soort in ("rekentijd_ms", "verzoeken"):
        som = sum(v.get(soort, 0) for v in dagen.values())
        prognose = round(sum(v.get(soort, 0) for v in heel) / len(heel) * dagen_periode) if heel else None
        uit[soort], uit[f"{soort}_prognose"] = som, prognose
        grens = WORKERS_INBEGREPEN[soort]
        for waarde, wat in ((som, "tot nu"), (prognose, "verwacht tot het eind")):
            if waarde is not None and waarde > grens * WAARSCHUW:
                naam = "rekentijd (ms)" if soort == "rekentijd_ms" else "verzoeken"
                problemen.append(f"Workers {naam} {wat} {_aantal(waarde)} van {_aantal(grens)} inbegrepen, ~$"
                                 f"{max(0, waarde - grens) * WORKERS_PRIJS[soort]:.2f} erboven")
                break
        kosten += max(0, (prognose or som) - grens) * WORKERS_PRIJS[soort]
    uit["workers_kosten_boven"] = round(kosten, 2)
    uit["workers_problemen"] = problemen
    return uit


def ruimte_voor_uitrol(databases: list[dict], grootte: int, *, vol: bool,
                       rijen: int = RIJEN_PER_UITGAVE) -> list[str]:
    """Waarom de uitrol zo niet door mag; leeg als het past. `vol`: een nieuwe database helemaal inlezen."""
    redenen = []
    opslag = sum(d["grootte"] for d in databases)
    if vol and opslag + grootte > INBEGREPEN["opslag"]:
        redenen.append(f"opslag na het inlezen {(opslag + grootte) / 1e9:.2f} GB, boven de "
                       f"{INBEGREPEN['opslag'] / 1e9:.0f} GB inbegrepen: eerst de oudste Factiz-database weg (met een ja)")
    factiz = [d for d in databases if d["naam"].startswith("factiz-")]
    if vol and len(factiz) >= FACTIZ_HOOGSTENS:
        redenen.append(f"er staan al {len(factiz)} Factiz-databases (live, vorige, tellingen): eerst de oudste weg "
                       "(met een ja)")
    return redenen


def _aantal(n: float) -> str:
    return f"{n / 1e9:.1f} miljard" if n >= 1e9 else f"{n / 1e6:.1f} miljoen"


def _wrangler(*args: str) -> str:  # pragma: no cover - het account
    r = subprocess.run([str(WRANGLER), "d1", *args, "--json"], cwd=WORTEL / "site", capture_output=True, text=True,
                       timeout=120)
    if r.returncode:
        raise SystemExit(f"wrangler d1 {args[0]}: {r.stderr.strip()[-200:]}")
    return r.stdout


def meten() -> tuple[list[dict], dict]:  # pragma: no cover - het account
    """De databases van het account en de dagregel: grootte en rijen van de laatste 24 uur, alleen lezen."""
    lijst = json.loads(_wrangler("list"))
    databases, geschreven, gelezen = [], 0, 0
    for d in lijst:
        info = json.loads(_wrangler("info", d["name"]))
        databases.append({"naam": d["name"], "id": d.get("uuid"),
                          "grootte": int(info.get("database_size") or d.get("file_size") or 0)})
        geschreven += int(info.get("rows_written_24h") or 0)
        gelezen += int(info.get("rows_read_24h") or 0)
    regel = {"dag": datetime.now(timezone.utc).date().isoformat(), "tijd": datetime.now(timezone.utc).isoformat(
        timespec="seconds"), "databases": databases, "geschreven_24h": geschreven, "gelezen_24h": gelezen}
    return databases, regel


GRAPHQL = """query($a: String!, $s: Date!, $e: Date!) { viewer { accounts(filter: {accountTag: $a}) {
  workersInvocationsAdaptive(limit: 10000, filter: {date_geq: $s, date_leq: $e}) {
    sum { requests cpuTimeUs } dimensions { date } } } } }"""


def workers_meten(dag: date) -> dict[str, dict]:  # pragma: no cover - het account
    """Rekentijd en verzoeken per dag van alle Workers op het account in de periode van `dag`, alleen lezen, met de
    aanmelding van wrangler (de sleutel blijft in het geheugen en komt nergens in een log)."""
    import os
    import re
    import tomllib
    import urllib.request

    wie = subprocess.run([str(WRANGLER), "whoami"], cwd=WORTEL / "site", capture_output=True, text=True, timeout=120)
    account = re.findall(r"\b[a-f0-9]{32}\b", wie.stdout)
    config = Path(os.path.expanduser("~/Library/Preferences/.wrangler/config/default.toml"))
    if not account or not config.exists():
        raise SystemExit("wrangler is niet aangemeld; `npx wrangler login` vanuit site/")
    sleutel = tomllib.loads(config.read_text(encoding="utf-8"))["oauth_token"]
    vraag = json.dumps({"query": GRAPHQL, "variables": {"a": account[0], "s": periode_begin(dag).isoformat(),
                                                        "e": dag.isoformat()}}).encode()
    verzoek = urllib.request.Request("https://api.cloudflare.com/client/v4/graphql", data=vraag, headers={
        "Authorization": f"Bearer {sleutel}", "Content-Type": "application/json", "User-Agent": "factiz-d1gebruik"})
    antwoord = json.load(urllib.request.urlopen(verzoek, timeout=60))
    if antwoord.get("errors"):
        raise SystemExit(f"Cloudflare GraphQL: {antwoord['errors'][0].get('message', '')[:200]}")
    per_dag: dict[str, dict] = {}
    for rij in antwoord["data"]["viewer"]["accounts"][0]["workersInvocationsAdaptive"]:
        d = per_dag.setdefault(rij["dimensions"]["date"], {"rekentijd_ms": 0, "verzoeken": 0})
        d["rekentijd_ms"] += round(rij["sum"]["cpuTimeUs"] / 1000)
        d["verzoeken"] += rij["sum"]["requests"]
    return per_dag


def lees_log() -> list[dict]:
    if not LOG.exists():
        return []
    return [json.loads(r) for r in LOG.read_text(encoding="utf-8").splitlines() if r.strip()]


def ronde() -> dict:  # pragma: no cover - het account
    """Meten, de dagregel bewaren en beoordelen; voor `factiz_site.bewaking` en de CLI."""
    databases, regel = meten()
    regel["workers"] = workers_meten(date.fromisoformat(regel["dag"]))
    LOG.parent.mkdir(parents=True, exist_ok=True)
    with LOG.open("a", encoding="utf-8") as f:
        f.write(json.dumps(regel, ensure_ascii=False) + "\n")
    return beoordeel(databases, lees_log(), date.fromisoformat(regel["dag"]), regel["workers"])


def tekst(uit: dict) -> str:
    regels = [f"D1 {uit['dag']} (periode {uit['periode'][0]} tot {uit['periode'][1]}, {uit['dagen_gemeten']} dag(en) "
              f"gemeten): opslag {uit['opslag'] / 1e9:.2f} GB, geschreven {_aantal(uit['geschreven'])}, gelezen "
              f"{_aantal(uit['gelezen'])}"
              + (f"; Workers rekentijd {_aantal(uit['rekentijd_ms'])} ms, verwacht "
                 f"{_aantal(uit['rekentijd_ms_prognose'] or uit['rekentijd_ms'])} ms" if "rekentijd_ms" in uit else "")
              + "; verwacht boven het abonnement "
              + (f"~${uit['kosten_boven']}" if uit["kosten_boven"] is not None else "onbekend (de rekening van Cloudflare)")]
    return "\n".join(regels + [f"- {p}" for p in uit["problemen"]])


def main() -> None:  # pragma: no cover - CLI
    uit = ronde()
    print(("goed" if uit["goed"] else "LET OP") + ": " + tekst(uit))
    if not uit["goed"] and "--melding" in sys.argv and sys.platform == "darwin":
        script = f"display notification {json.dumps('; '.join(uit['problemen'])[:200])} with title \"Factiz D1\""
        subprocess.run(["osascript", "-e", script], check=False)
    sys.exit(0 if uit["goed"] else 1)


if __name__ == "__main__":  # pragma: no cover
    main()
