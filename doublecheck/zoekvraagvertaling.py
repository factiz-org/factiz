"""De zoekvraag in elke taal waarin een factcheck vindbaar is (PLAN #37.32, 2a; voorstel 2026-12-14-eerste-pagina §2).

Een factcheck heeft één zoekvraag, in de taal van haar bewering (`zoekvragen.py`, B87). Een vertaling die zoekmachines zien
(de open talen, `FACTIZ_TALEN_OPEN` in `site/wrangler.jsonc`) kreeg daarom als titel de bewering, afgekapt op 45 tekens. Hier
vertaalt Haiku de nagelezen zoekvraag en haar onderwerp naar die taal (`zoekvraagvertaling-v1`, 25 per vraag): dezelfde
vraag, dezelfde namen en dezelfde kant op, niets erbij. Ze gaan pas in de uitgave na mijn leesproef van 100 (`poort`).

    python -m doublecheck.zoekvraagvertaling kandidaten|proef [--n 100]|lezen|tellen|indienen|ophalen [--wacht M]

Leest de nieuwste publicatiedatabase alleen-lezen. Uitvoer in `data/zoekvraagvertaling/`; mijn lezing in
`docs/steekproeven/37.32-zoekvraag-vertaling.json`.
"""

from __future__ import annotations

import argparse
import json
import math
import random
import re
import sqlite3
import unicodedata
from collections import Counter
from pathlib import Path

from doublecheck import zoekvragen as zv

WORTEL = Path(__file__).resolve().parent.parent
MAP = WORTEL / "data" / "zoekvraagvertaling"
ANTWOORDEN = MAP / "antwoorden.jsonl"
BATCHES = MAP / "batches.jsonl"
LABELS = WORTEL / "docs" / "steekproeven" / "37.32-zoekvraag-vertaling.json"
VERSIE = "zoekvraagvertaling-v1"
GRENS = 15.00              # dollar, alles samen (PO 2026-12-14: "tot 15 dollar API krediet")
SCHATTING = 0.00003        # per pagina direct; via de Batch API de helft
PER_VRAAG = 25
DRADEN = 8
ZAAD = 3732
PROEF_N = 100
MIN_GELEZEN = 95
MAX_FOUT = 1
MAX_KLEIN = 5
SCHRIFTEN = ("LATIN", "ARABIC", "DEVANAGARI", "CYRILLIC")   # de schriften die in één woord niet samen horen
LEESLABELS = ("goed", "klein", "fout", "twijfel")


class Weigering(Exception):
    pass


def open_talen(pad: Path = WORTEL / "site" / "wrangler.jsonc") -> tuple[str, ...]:
    """De talen waarin vertalingen vindbaar zijn: `FACTIZ_TALEN_OPEN` van de site (`indexnow.talen_uit`)."""
    from doublecheck import indexnow

    return indexnow.talen_uit(pad.read_text(encoding="utf-8"))


def verzoek(taal: str, items: list[dict]) -> dict:
    """Eén vraag over een rijtje zoekvragen naar dezelfde taal. Elk item: de vraag en het onderwerp, en uit welke taal."""
    from doublecheck.modellen import MODELLEN

    naam = zv.TAALNAMEN.get(taal, taal)
    systeem = (
        f"You translate search questions into {naam} for a public archive of fact-checked claims. Each numbered item is a "
        "question someone would type into a search engine to find out whether a claim is true, with a short topic. For "
        f"each item return, in {naam}:\n"
        f"1. vraag: the same question as an ordinary {naam}-speaking person would type it, in the most natural form, for "
        f"example {zv.VORMEN.get(taal, zv.VORMEN['en'])}. Rules:\n"
        "- Translate; do not answer, judge or explain. Keep it neutral: a yes must still mean the claim is true, so never "
        "turn a negative question into a positive one or the other way round.\n"
        "- Keep every name, place, number and date. Write names in the usual spelling of the target language and script "
        "(transliterate if that language uses another script); keep words in quotation marks as written.\n"
        "- Add nothing and leave nothing out: no country, year, event or title that is not in the question.\n"
        "- Exactly one question with one question mark, at most 110 characters.\n"
        f"2. onderwerp: the topic in {naam}, a short neutral noun phrase of at most 50 characters, no full stop.")
    schema = {"type": "object", "additionalProperties": False, "required": ["antwoorden"], "properties": {
        "antwoorden": {"type": "array", "items": {
            "type": "object", "additionalProperties": False, "required": ["nr", "vraag", "onderwerp"],
            "properties": {"nr": {"type": "integer"}, "vraag": {"type": "string"}, "onderwerp": {"type": "string"}}}}}}
    tekst = f"Translate into {naam}.\n\n" + "\n".join(
        f"{i}. question: {' '.join(k['vraag'].split())} | topic: {' '.join(k['onderwerp'].split())}" for i, k in enumerate(items, 1))
    return {"model": MODELLEN["haiku"]["id"], "max_tokens": 6000, "system": systeem,
            "messages": [{"role": "user", "content": [{"type": "text", "text": tekst}]}],
            "output_config": {"effort": "low", "format": {"type": "json_schema", "schema": schema}}}


def lees(tekst: str | None, taal: str, items: list[dict]) -> list[dict | None]:
    """De antwoorden op nummer: alleen een vraag met één vraagteken aan het eind, niet te lang, met een onderwerp zonder
    punt, beide in de gevraagde taal. Een nummer dat ontbreekt of twee keer voorkomt, telt niet."""
    uit: list[dict | None] = [None] * len(items)
    try:
        antwoorden = json.loads(tekst or "")["antwoorden"]
        gezien = Counter(a["nr"] for a in antwoorden)
    except (json.JSONDecodeError, KeyError, TypeError):
        return uit
    for a in antwoorden:
        nr = a.get("nr")
        if not (isinstance(nr, int) and 1 <= nr <= len(items) and gezien[nr] == 1):
            continue
        vraag, onderwerp = " ".join(str(a.get("vraag") or "").split()), " ".join(str(a.get("onderwerp") or "").split())
        if (vraag_klopt(vraag) and schrift_heel(vraag) and schrift_heel(onderwerp) and onderwerp and len(onderwerp) <= zv.MAX_ONDERWERP and not onderwerp.endswith(zv.EINDE_ZIN)
                and zv.in_taal(vraag, taal) and zv.onderwerp_in_taal(onderwerp, taal)):
            uit[nr - 1] = {"vraag": vraag, "onderwerp": onderwerp}
    return uit


def schrift_heel(tekst: str) -> bool:
    """Geen woord in twee schriften door elkaar, zoals "فيفيكانanda" (de proef van 2026-12-14): een naam staat heel in het
    Latijn of heel in het schrift van de taal. Cijfers en leestekens tellen niet mee, en het Japans ook niet: daar staan
    kanji, kana en Latijn zonder spatie naast elkaar ("COVID-19を")."""
    for woord in tekst.split():
        schriften = {soort for naam in (unicodedata.name(c, "") for c in woord if c.isalpha())
                     for soort in SCHRIFTEN if soort in naam}
        if len(schriften) > 1:
            return False
    return True


def vraag_klopt(vraag: str) -> bool:
    """Eén vraag: een vraagteken aan het eind en nergens anders, en hoogstens `zoekvragen.MAX_VRAAG` tekens."""
    return (bool(vraag) and len(vraag) <= zv.MAX_VRAAG and vraag.endswith(zv.VRAAGTEKENS)
            and sum(vraag.count(t) for t in zv.VRAAGTEKENS) == 1)


def _laatste(antwoorden: list[dict]) -> dict[tuple[str, str], dict]:
    return {(a["pagina"], a["taal"]): a for a in antwoorden if a.get("vraag") and a.get("versie") == VERSIE}


def poort(antwoorden: list[dict], pad: str | Path = LABELS) -> tuple[bool, str]:
    """Mogen de vertaalde zoekvragen in de uitgave? Alleen als ik er minstens `MIN_GELEZEN` las, elk nog zoals het antwoord
    nu luidt, zonder twijfel, met hoogstens `MAX_FOUT` fout en `MAX_KLEIN` klein."""
    try:
        labels = json.loads(Path(pad).read_text(encoding="utf-8"))["labels"]
    except (OSError, json.JSONDecodeError, KeyError, TypeError):
        return False, "nog niets gelezen"
    laatste = _laatste(antwoorden)
    gelezen = Counter()
    for sleutel, l in labels.items():
        pagina, _, taal = sleutel.partition("|")
        a = laatste.get((pagina, taal))
        if a and l.get("label") in LEESLABELS and (l.get("vraag"), l.get("onderwerp")) == (a["vraag"], a["onderwerp"]):
            gelezen[l["label"]] += 1
    n = sum(gelezen.values())
    if n < MIN_GELEZEN:
        return False, f"{n} gelezen, minstens {MIN_GELEZEN}"
    if gelezen["twijfel"] or gelezen["fout"] > MAX_FOUT or gelezen["klein"] > MAX_KLEIN:
        return False, f"{gelezen['fout']} fout, {gelezen['klein']} klein en {gelezen['twijfel']} twijfel van de {n}"
    return True, f"{gelezen['goed']} goed, {gelezen['klein']} klein en {gelezen['fout']} fout van de {n}"


def geldig(antwoorden: list[dict], pad: str | Path = LABELS) -> tuple[dict[tuple[str, str], dict], str]:
    """De vertaalde zoekvragen voor de uitgave, per (pagina, taal), met de vraag waaruit ze kwamen; niets als de poort dicht
    is. De uitgave neemt er een alleen over als die vraag nog precies zo luidt."""
    open_, reden = poort(antwoorden, pad)
    if not open_:
        return {}, reden
    return {s: {k: a[k] for k in ("van_vraag", "vraag", "onderwerp")} for s, a in _laatste(antwoorden).items()}, reden


def voor_de_uitgave() -> tuple[dict[tuple[str, str], dict], str]:  # pragma: no cover - bestanden
    return geldig(_jsonl(ANTWOORDEN))


# --- bestanden en het model ------------------------------------------------------------------------------------------

def _jsonl(pad: Path) -> list[dict]:
    if not pad.exists():
        return []
    return [json.loads(regel) for regel in pad.read_text(encoding="utf-8").splitlines() if regel.strip()]


def _kandidaten() -> list[dict]:  # pragma: no cover - een bestand
    """Per open taal elke pagina met een zoekvraag in een andere taal en een vertaling in deze taal die zoekmachines zien
    (niet voorlopig, niet afgeschermd)."""
    paden = sorted((WORTEL / "data" / "publicatie").glob("*/publicatie.db"), key=lambda p: p.stat().st_mtime)
    if not paden:
        raise Weigering("geen publicatiedatabase")
    pub = sqlite3.connect(f"{paden[-1].resolve().as_uri()}?mode=ro", uri=True)
    uit = []
    for taal in open_talen():
        for pagina, van, vraag, onderwerp in pub.execute(
                "SELECT z.pagina, z.taal, z.vraag, z.onderwerp FROM zoekvraag z JOIN vertaling v ON v.pagina = z.pagina "
                "AND v.taal = ? AND v.voorlopig = 0 WHERE z.taal <> ? AND NOT EXISTS (SELECT 1 FROM afscherming a "
                "WHERE a.pagina = z.pagina) AND instr(z.vraag || z.onderwerp, '⟦') = 0 ORDER BY z.pagina", (taal, taal)):
            uit.append({"pagina": pagina, "taal": taal, "van": van, "van_vraag": vraag, "vraag": vraag, "onderwerp": onderwerp})
    return uit


def _werk(kandidaten: list[dict]) -> list[dict]:
    klaar = {(a["pagina"], a["taal"], a["van_vraag"]) for a in _jsonl(ANTWOORDEN) if a.get("vraag") and a.get("versie") == VERSIE}
    lopend = {(p, t) for b in _jsonl(BATCHES) if b.get("werkelijk") is None for p, t in b["items"]}
    return [k for k in kandidaten if (k["pagina"], k["taal"], k["van_vraag"]) not in klaar and (k["pagina"], k["taal"]) not in lopend]


def _groepen(werk: list[dict]) -> list[list[dict]]:
    per: dict[str, list[dict]] = {}
    for k in werk:
        per.setdefault(k["taal"], []).append(k)
    return [lijst[i:i + PER_VRAAG] for lijst in per.values() for i in range(0, len(lijst), PER_VRAAG)]


def _uitgegeven() -> float:  # pragma: no cover - bestanden
    return (sum(a.get("kosten", 0.0) for a in _jsonl(ANTWOORDEN))
            + sum(b["schatting"] for b in _jsonl(BATCHES) if b.get("werkelijk") is None))


def _schrijf(groep: list[dict], antwoorden: list[dict | None], kosten: float) -> None:
    with ANTWOORDEN.open("a", encoding="utf-8") as f:
        for k, a in zip(groep, antwoorden):
            f.write(json.dumps({"pagina": k["pagina"], "taal": k["taal"], "van": k["van"], "van_vraag": k["van_vraag"],
                                **(a or {"vraag": None, "onderwerp": None}), "versie": VERSIE,
                                "kosten": round(kosten / len(groep), 7)}, ensure_ascii=False) + "\n")


def _proef(n: int) -> None:  # pragma: no cover - een model
    import threading
    from concurrent.futures import ThreadPoolExecutor

    import anthropic

    from doublecheck.modellen import MODELLEN
    from doublecheck.varianten import laad_sleutel

    alle = _kandidaten()
    gekozen = random.Random(ZAAD).sample(alle, min(n, len(alle)))
    werk = _werk(gekozen)
    if _uitgegeven() + SCHATTING * len(werk) > GRENS:
        raise Weigering("geweigerd: boven de grens")
    laad_sleutel()
    client, slot, prijs = anthropic.Anthropic(max_retries=6), threading.Lock(), MODELLEN["haiku"]
    MAP.mkdir(parents=True, exist_ok=True)

    def een(groep: list[dict]) -> None:
        msg = client.messages.create(**verzoek(groep[0]["taal"], groep))
        kosten = (msg.usage.input_tokens * prijs["in"] + msg.usage.output_tokens * prijs["uit"]) / 1e6
        tekst = None if msg.stop_reason == "max_tokens" else "".join(getattr(b, "text", "") or "" for b in msg.content)
        with slot:
            _schrijf(groep, lees(tekst, groep[0]["taal"], groep), kosten)

    with ThreadPoolExecutor(DRADEN) as pool:
        list(pool.map(een, _groepen(werk)))
    nu = _jsonl(ANTWOORDEN)
    print(f"{len(_laatste(nu))} vertaald, {sum(not a.get('vraag') for a in nu)} zonder; ${_uitgegeven():.3f} van ${GRENS:.2f}")


def _lezen() -> None:  # pragma: no cover - bestanden
    """De proef op een rij om te lezen, met de bron ernaast, en een labelbestand met alles nog open."""
    alle = _kandidaten()
    gekozen = {(k["pagina"], k["taal"]) for k in random.Random(ZAAD).sample(alle, min(PROEF_N, len(alle)))}
    laatste = _laatste(_jsonl(ANTWOORDEN))
    labels = json.loads(LABELS.read_text(encoding="utf-8")).get("labels", {}) if LABELS.exists() else {}
    for (p, t) in sorted(gekozen, key=lambda x: (x[1], x[0])):
        a = laatste.get((p, t))
        if not a:
            continue
        print(f"{p}|{t}  [{a['van']}] {a['van_vraag']}\n    -> {a['vraag']}  /  {a['onderwerp']}")
        labels.setdefault(f"{p}|{t}", {"vraag": a["vraag"], "onderwerp": a["onderwerp"], "label": None})
    LABELS.parent.mkdir(parents=True, exist_ok=True)
    LABELS.write_text(json.dumps({"versie": VERSIE, "labels": labels}, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")


def _indienen() -> None:  # pragma: no cover - de Batch API, op openbare zoekvragen
    from datetime import date

    import anthropic

    from doublecheck import routinegrens as rg
    from doublecheck.varianten import laad_sleutel

    werk = _werk(_kandidaten())
    groepen = _groepen(werk)
    if not groepen:
        print("niets te vragen")
        return
    schatting = SCHATTING / 2 * len(werk)
    if rg.uitgave():
        if not rg.past(schatting):
            raise Weigering(f"geschat ${schatting:.2f} past niet in de ruimte van de routine (${rg.ruimte():.2f})")
    elif _uitgegeven() + schatting > GRENS:
        raise Weigering(f"geweigerd: ${_uitgegeven():.2f} uitgegeven plus ${schatting:.2f} is meer dan ${GRENS:.2f}")
    laad_sleutel()
    client = anthropic.Anthropic(max_retries=6)
    batch = client.messages.batches.create(requests=[
        {"custom_id": f"g{i}", "params": verzoek(g[0]["taal"], g)} for i, g in enumerate(groepen)])
    MAP.mkdir(parents=True, exist_ok=True)
    (MAP / f"batch-{batch.id}.json").write_text(json.dumps({f"g{i}": g for i, g in enumerate(groepen)}, ensure_ascii=False),
                                                encoding="utf-8")
    with BATCHES.open("a", encoding="utf-8") as f:
        f.write(json.dumps(rg.merk({"id": batch.id, "items": [[k["pagina"], k["taal"]] for k in werk],
                                    "schatting": round(schatting, 4), "versie": VERSIE, "dag": date.today().isoformat(),
                                    "werkelijk": None})) + "\n")
    print(f"batch {batch.id}: {len(werk)} zoekvragen in {len(groepen)} vragen, schatting ${schatting:.2f}")


def _ophalen(wacht: int) -> None:  # pragma: no cover - de Batch API
    import time

    import anthropic

    from doublecheck import berichtcontrole as bc
    from doublecheck.modelpoort import kosten_batch
    from doublecheck.varianten import laad_sleutel

    laad_sleutel()
    client = anthropic.Anthropic()
    einde = time.time() + 60 * wacht
    while True:
        batches, open_ = _jsonl(BATCHES), 0
        for b in batches:
            if b.get("werkelijk") is not None:
                continue
            if client.messages.batches.retrieve(b["id"]).processing_status != "ended":
                open_ += 1
                continue
            groepen = json.loads((MAP / f"batch-{b['id']}.json").read_text(encoding="utf-8"))
            werkelijk, goed, zonder = 0.0, 0, 0
            for r in client.messages.batches.results(b["id"]):
                groep = groepen.get(r.custom_id) or []
                if not groep:
                    continue
                if r.result.type != "succeeded":
                    zonder += len(groep)
                    continue
                msg = r.result.message
                kosten = kosten_batch(bc.gebruik_uit(msg), "haiku")
                werkelijk += kosten
                tekst = None if msg.stop_reason == "max_tokens" else "".join(getattr(x, "text", "") or "" for x in msg.content)
                antwoorden = lees(tekst, groep[0]["taal"], groep)
                goed += sum(bool(a) for a in antwoorden)
                zonder += sum(not a for a in antwoorden)
                _schrijf(groep, antwoorden, kosten)
            b["werkelijk"] = round(werkelijk, 4)
            BATCHES.write_text("".join(json.dumps(x) + "\n" for x in batches), encoding="utf-8")
            print(f"batch {b['id']}: {goed} vertaald, {zonder} zonder, ${werkelijk:.2f}")
        if not open_ or time.time() > einde:
            print(f"{open_} batches nog open; samen ${_uitgegeven():.2f} van ${GRENS:.2f}")
            return
        time.sleep(60)


def main() -> None:  # pragma: no cover - CLI
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("stap", choices=["kandidaten", "proef", "lezen", "tellen", "indienen", "ophalen"])
    p.add_argument("--n", type=int, default=PROEF_N)
    p.add_argument("--wacht", type=int, default=0)
    a = p.parse_args()
    try:
        if a.stap == "kandidaten":
            k = _kandidaten()
            print(len(k), dict(Counter(x["taal"] for x in k)), f"schatting via de Batch API ${SCHATTING / 2 * len(k):.2f}")
        elif a.stap == "proef":
            _proef(a.n)
        elif a.stap == "lezen":
            _lezen()
        elif a.stap == "tellen":
            print(poort(_jsonl(ANTWOORDEN))[1])
        elif a.stap == "indienen":
            _indienen()
        else:
            _ophalen(a.wacht)
    except Weigering as w:
        raise SystemExit(str(w)) from None


if __name__ == "__main__":
    main()
