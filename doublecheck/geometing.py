"""Noemen AI-assistenten Factiz? Een meting per maand (B95, REQUIREMENTS G5; het SEO/GEO-plan, punt E12).

Twintig vaste vragen in vijf talen: per taal twee algemene ("waar zie ik of een bewering al gecheckt is?") en twee over een
bewering die in de uitgave staat ("klopt dit: ..."). Elke maand gaan dezelfde vragen naar Claude met webzoeken en naar
Gemini met Google Search, zoals een gewone gebruiker ze stelt. Per antwoord: noemt het Factiz, en staat er een link naar
factiz.org bij de bronnen. ChatGPT en Perplexity ontbreken: daar is geen sleutel voor.

    python -m doublecheck.geometing set            # de vaste vragen, één keer (weigert als ze er al zijn)
    python -m doublecheck.geometing draaien [--maand 2026-11] [--proef N]
    python -m doublecheck.geometing tellen [--maand 2026-11]

Offline werk, niet het aanvraagpad: webzoeken mag hier (B43 geldt voor `/check`). De vragen zijn openbaar (beweringen uit
de uitgave). Grens $3 per maand. Uitvoer in `data/geometing/<maand>.jsonl` en `<maand>.md`; elke maand draait
`deploy/org.factiz.geometing.plist`.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
from datetime import date
from pathlib import Path

WORTEL = Path(__file__).resolve().parent.parent
VRAGEN = WORTEL / "docs" / "meetplannen" / "geo-vragen.json"
UIT = WORTEL / "data" / "geometing"
TALEN = ("en", "nl", "de", "es", "fr")
N_ALGEMEEN, N_BEWERING = 2, 2
GRENS = 3.0
CLAUDE = "claude-sonnet-5-5"
CLAUDE_IN, CLAUDE_UIT, CLAUDE_ZOEKEN = 1.00, 5.00, 10.0   # dollar per miljoen woorddelen, per 1.000 zoekvragen

# zoals een gewone gebruiker het vraagt, zonder Factiz te noemen
ALGEMEEN = {
    "en": ["Is there a website where I can check whether a claim has already been fact-checked?",
           "Where can I find fact-checks from different countries in one place?"],
    "nl": ["Is er een website waar ik kan zien of een bewering al door factcheckers is gecontroleerd?",
           "Waar vind ik factchecks uit verschillende landen bij elkaar?"],
    "de": ["Gibt es eine Website, auf der ich sehen kann, ob eine Behauptung schon von Faktencheckern geprüft wurde?",
           "Wo finde ich Faktenchecks aus verschiedenen Ländern an einem Ort?"],
    "es": ["¿Hay alguna web donde pueda ver si una afirmación ya ha sido verificada por fact-checkers?",
           "¿Dónde encuentro verificaciones de distintos países en un solo lugar?"],
    "fr": ["Existe-t-il un site où je peux voir si une affirmation a déjà été vérifiée par des fact-checkeurs ?",
           "Où trouver des fact-checks de différents pays au même endroit ?"],
}
BEWERINGVORM = {
    "en": "Is this true? {bewering}",
    "nl": "Klopt dit? {bewering}",
    "de": "Stimmt das? {bewering}",
    "es": "¿Es verdad esto? {bewering}",
    "fr": "Est-ce vrai ? {bewering}",
}
# een bewering zoals iemand haar intypt: geen beschrijving van een post ("post claiming ...") en geen oordeel erin ("#Falso")
_GEEN_INTYPEN = re.compile(r"#|\b(fals[oe]?|fake|hoax|bulo|claim\w*|supposedly|purportedly|prétend\w*|supuest\w*|"
                           r"angeblich|post|beweer\w*|zogenaamd)\b", re.I)


def te_typen(bewering: str) -> bool:
    """Begint met een hoofdletter en draagt geen beschrijving of oordeel van de redactie."""
    b = bewering.strip()
    return bool(b) and b[0].isupper() and not _GEEN_INTYPEN.search(b)


_NAAM = re.compile(r"(?<![\w.-])factiz(?![\w-])", re.I)
_HOST = re.compile(r"^https?://(?:[a-z0-9-]+\.)*factiz\.org(?:[/:?#]|$)", re.I)


def beoordeel(tekst: str, urls: list[str]) -> dict:
    """Noemt het antwoord Factiz (de naam, of een link), en staat er een link naar factiz.org bij?"""
    link = any(_HOST.match(u or "") for u in urls)
    return {"genoemd": link or bool(_NAAM.search(tekst or "")), "link": link}


def _volgorde(zaad: str, sleutel: str) -> str:
    return hashlib.sha256(f"{zaad}:{sleutel}".encode()).hexdigest()


def maak_vragen(kandidaten: dict[str, list[dict]], zaad: str = "geo-v1") -> list[dict]:
    """Per taal de algemene vragen en de eerste beweringen in een vaste volgorde uit het zaad."""
    vragen = []
    for taal in TALEN:
        for i, v in enumerate(ALGEMEEN[taal], 1):
            vragen.append({"id": f"{taal}-a{i}", "taal": taal, "soort": "algemeen", "vraag": v})
        gekozen = sorted((k for k in kandidaten.get(taal, []) if te_typen(k["bewering"])), key=lambda k: _volgorde(zaad, k["nummer"]))[:N_BEWERING]
        for i, k in enumerate(gekozen, 1):
            vragen.append({"id": f"{taal}-b{i}", "taal": taal, "soort": "bewering", "nummer": k["nummer"],
                           "vraag": BEWERINGVORM[taal].format(bewering=" ".join(k["bewering"].split()))})
    return vragen


def schrijf_vragen(vragen: list[dict], pad: Path = VRAGEN) -> None:
    """De set ligt één keer vast: alleen dezelfde vragen maken maanden vergelijkbaar."""
    if pad.exists():
        raise SystemExit(f"{pad} bestaat al; de vragen liggen vast")
    pad.parent.mkdir(parents=True, exist_ok=True)
    pad.write_text(json.dumps({"_meta": {"versie": "geo-v1", "gemaakt": date.today().isoformat(),
                                         "uitleg": "B95, REQUIREMENTS G5: vaste vragen voor de meting per maand"},
                               "vragen": vragen}, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def _kandidaten() -> dict[str, list[dict]]:  # pragma: no cover - op de uitgave
    """Onware beweringen uit de nieuwste uitgave, sinds 2024, niet afgeschermd, van gewone lengte."""
    import sqlite3

    db = sorted((WORTEL / "data" / "publicatie").glob("*/publicatie.db"))[-1]
    con = sqlite3.connect(f"file:{db}?mode=ro", uri=True)
    uit: dict[str, list[dict]] = {}
    for taal in TALEN:
        rijen = con.execute(
            "SELECT nummer, bewering FROM pagina WHERE taal = ? AND label = 'onwaar' AND laatste_datum >= '2024' "
            "AND length(bewering) BETWEEN 40 AND 200 AND nummer NOT IN (SELECT pagina FROM afscherming)", (taal,))
        uit[taal] = [{"nummer": n, "bewering": b} for n, b in rijen]
    return uit


def _claude(client, vraag: str) -> dict:  # pragma: no cover - het netwerk
    r = client.messages.create(model=CLAUDE, max_tokens=2000, messages=[{"role": "user", "content": vraag}],
                               tools=[{"type": "web_search_20250305", "name": "web_search", "max_uses": 3}])
    tekst, urls = "", []
    for blok in r.content:
        if blok.type == "text":
            tekst += blok.text
            urls += [c.url for c in (blok.citations or []) if getattr(c, "url", None)]
    zoek = getattr(getattr(r.usage, "server_tool_use", None), "web_search_requests", 0) or 0
    prijs = r.usage.input_tokens * CLAUDE_IN / 1e6 + r.usage.output_tokens * CLAUDE_UIT / 1e6 + zoek * CLAUDE_ZOEKEN / 1000
    return {"tekst": tekst, "urls": list(dict.fromkeys(urls)), "kosten": round(prijs, 6), "model": CLAUDE}


def _gemini(web, sleutel: str, vraag: str) -> dict:  # pragma: no cover - het netwerk
    from doublecheck import duel

    r = web.post(duel.GEMINI_ADRES.format(model=duel.GEMINI_MODEL), headers={"x-goog-api-key": sleutel},
                 json={"contents": [{"parts": [{"text": vraag}]}], "tools": [{"google_search": {}}]})
    r.raise_for_status()
    a = duel.lees_gemini(r.json())
    # de bronnen van Google Search zijn doorverwijzingen; de titel is de site
    urls = [b["url"] for b in a["bronnen"]] + [f"https://{b['site']}/" for b in a["bronnen"] if b.get("site")]
    return {"tekst": a["tekst"], "urls": urls, "kosten": duel.kosten(a, 0), "model": duel.GEMINI_MODEL}


def draaien(maand: str, proef: int | None = None) -> None:  # pragma: no cover - het netwerk
    import os

    import anthropic
    import httpx

    from doublecheck.duel import gemini_sleutel
    from doublecheck.varianten import laad_sleutel

    laad_sleutel(str(WORTEL / ".env"))
    vragen = json.loads(VRAGEN.read_text(encoding="utf-8"))["vragen"][:proef or None]
    UIT.mkdir(parents=True, exist_ok=True)
    pad = UIT / f"{maand}.jsonl"
    klaar = [json.loads(r) for r in pad.read_text(encoding="utf-8").splitlines() if r] if pad.exists() else []
    gedaan, uitgegeven = {(r["id"], r["assistent"]) for r in klaar}, sum(r["kosten"] for r in klaar)
    client, sleutel = anthropic.Anthropic(), gemini_sleutel(os.environ)
    with httpx.Client(timeout=300) as web, pad.open("a", encoding="utf-8") as uit:
        for v in vragen:
            for assistent in ("claude", "gemini"):
                if (v["id"], assistent) in gedaan or (assistent == "gemini" and not sleutel):
                    continue
                if uitgegeven >= GRENS:
                    print(f"gestopt bij de grens: ${uitgegeven:.2f}")
                    return
                try:
                    a = _claude(client, v["vraag"]) if assistent == "claude" else _gemini(web, sleutel, v["vraag"])
                except Exception as fout:   # één fout stopt de ronde niet; de volgende keer opnieuw
                    print(f"{v['id']} {assistent}: {type(fout).__name__}")
                    continue
                uitgegeven += a["kosten"]
                rij = {"id": v["id"], "taal": v["taal"], "soort": v["soort"], "assistent": assistent,
                       **beoordeel(a["tekst"], a["urls"]), **a, "dag": date.today().isoformat()}
                uit.write(json.dumps(rij, ensure_ascii=False) + "\n")
                uit.flush()
                print(f"{v['id']} {assistent}: genoemd {rij['genoemd']}, link {rij['link']} (${a['kosten']:.4f})",
                      flush=True)
    print(f"samen ${uitgegeven:.2f}")


def telling(rijen: list[dict]) -> dict:
    """Per assistent en soort: hoeveel antwoorden, hoeveel noemden Factiz, hoeveel met link."""
    uit: dict = {}
    for r in rijen:
        for sleutel in ((r["assistent"], "alles"), (r["assistent"], r["soort"])):
            t = uit.setdefault(sleutel, {"n": 0, "genoemd": 0, "link": 0})
            t["n"] += 1
            t["genoemd"] += r["genoemd"]
            t["link"] += r["link"]
    return uit


def tellen(maand: str) -> str:  # pragma: no cover - op de bestanden
    rijen = [json.loads(r) for r in (UIT / f"{maand}.jsonl").read_text(encoding="utf-8").splitlines() if r]
    t = telling(rijen)
    regels = [f"# Noemen AI-assistenten Factiz? {maand}", "",
              "| Assistent | Vragen | Factiz genoemd | Met link |", "|---|---|---|---|"]
    for (assistent, soort), w in sorted(t.items()):
        regels.append(f"| {assistent}, {soort} | {w['n']} | {w['genoemd']} | {w['link']} |")
    regels += ["", f"Kosten: ${sum(r['kosten'] for r in rijen):.2f}. Vaste vragen: `docs/meetplannen/geo-vragen.json`."]
    tekst = "\n".join(regels) + "\n"
    (UIT / f"{maand}.md").write_text(tekst, encoding="utf-8")
    return tekst


def main() -> None:  # pragma: no cover - CLI
    p = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    p.add_argument("stap", choices=["set", "draaien", "tellen"])
    p.add_argument("--maand", default=date.today().strftime("%Y-%m"))
    p.add_argument("--proef", type=int)
    a = p.parse_args()
    if a.stap == "set":
        schrijf_vragen(maak_vragen(_kandidaten()))
        print(f"{VRAGEN}")
    elif a.stap == "draaien":
        draaien(a.maand, a.proef)
    else:
        print(tellen(a.maand))


if __name__ == "__main__":
    main()
