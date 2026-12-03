"""Sonnet kijkt de bestaande Haiku-vertalingen na (PLAN #37.15, PO 2026-12-03: "Nieuwe volgorde").

    python -m doublecheck.vertaalcontrole plan|indienen [--n 2000]|ophalen [--wacht M]|lezen --taal ru|tellen

Alle zes de doeltalen van een bewering gaan samen in één vraag (`weergave.controleverzoek`, `controle-v2`), via de Batch API
op openbare beweringen. Wat Sonnet afkeurt of niet noemt, blijft voorlopig (B93). Een doeltaal gaat pas open na een
leesproef van 100 uit wat doorgelaten is, met de regel van B32. Alleen de vertaling die nagekeken is telt: `sha` hoort bij
de tekst. Uitvoer in `data/vertalingen/nakijken*.jsonl`.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import random
import re
import time
from collections import Counter
from pathlib import Path

from doublecheck import weergave as wg

TALEN = ("hi", "tr", "ru", "uk", "zh", "ja")
VERSIE = "controle-v2"
MODEL = "sonnet"
GRENS = 130.00          # dollar (PO 2026-12-03: "Nieuwe volgorde", december met een grens van $130)
SCHATTING = 0.0022      # dollar per bewering vóór er een batch terug is, uit de proef van 2026-12-03
MARGE = 1.05
PORTIE = 10_000
OORDELEN = wg.MAP / "nakijken.jsonl"
BATCHES = wg.MAP / "nakijken-batches.jsonl"
LABELS = wg.NAKIJKLABELS
ZAAD = 3716
PROEF_N = 100
MAX_FOUT = 2
MIN_BRON = 30           # zoveel gelezen uit een brontaal en één fout sluit haar niet


def sha(tekst: str) -> str:
    return hashlib.sha256(tekst.encode("utf-8")).hexdigest()[:12]


def teksten(antwoorden: list[dict], talen: tuple[str, ...] = TALEN) -> dict[str, dict[str, str]]:
    """Per bewering de vertaling van de methode van nu in elk van de talen; een latere ronde gaat voor."""
    uit: dict[str, dict[str, str]] = {}
    for a in sorted(antwoorden, key=wg._ronde):
        for taal, tekst in (a.get("vertalingen") or {}).items():
            if taal in talen and tekst and wg.methode(a) == wg.METHODE.get(taal):
                uit.setdefault(a["nummer"], {})[taal] = tekst
    return uit


def doorgelaten(rijen: list[dict], vertalingen: dict[str, dict[str, str]]) -> dict[str, set[str]]:
    """Per doeltaal de beweringen waarvan precies deze vertaling nagekeken en goed is. Geen oordeel is niet door."""
    uit: dict[str, set[str]] = {}
    for r in rijen:
        for taal, o in (r.get("oordelen") or {}).items():
            tekst = (vertalingen.get(r["nummer"]) or {}).get(taal)
            if tekst and o.get("oordeel") in wg.DOOR and o.get("sha") == sha(tekst):
                uit.setdefault(taal, set()).add(r["nummer"])
    return uit


def vereenvoudigd(tekst: str) -> bool:
    """Staat er een Chinees teken in dat het traditionele Big5 niet kent?"""
    for c in tekst:
        if "\u4e00" <= c <= "\u9fff":
            try:
                c.encode("big5")
            except UnicodeEncodeError:
                return True
    return False


def verdacht(taal: str, tekst: str, origineel: str, oordelen: dict[str, dict]) -> bool:
    """Hoort deze doorgelaten vertaling bij de groep waarin de meeste overgebleven fouten zaten (11 van 17, 18% van de
    gelezen vertalingen)? Een klein verschil volgens Sonnet, dezelfde check afgekeurd in een andere taal, een origineel
    dat met 'Claim' begint, of vereenvoudigd Chinees."""
    return ((oordelen.get(taal) or {}).get("oordeel") == "klein"
            or any(o.get("oordeel") == "verschil" for t, o in oordelen.items() if t != taal)
            or bool(re.match(r"\s*claim\b", origineel, re.I))
            or (taal == "zh" and vereenvoudigd(tekst)))


def zonder_verdacht(taal: str, nummers: set[str], rijen: list[dict], vertalingen: dict[str, dict[str, str]],
                    originelen: dict[str, str]) -> set[str]:
    per = {r["nummer"]: r.get("oordelen") or {} for r in rijen}
    return {nr for nr in nummers if nr in originelen
            and not verdacht(taal, vertalingen[nr][taal], originelen[nr], per.get(nr) or {})}


def leesproef(door: set[str], gelezen: set[str], taal: str, n: int = PROEF_N) -> list[str]:
    """Honderd willekeurige uit wat doorgelaten is en nog niet eerder gelezen."""
    return random.Random(f"{ZAAD}-{taal}").sample(sorted(door - gelezen), min(n, len(door - gelezen)))


def poort(taal: str, blad: dict, bronnen: dict[str, str]) -> tuple[bool, str, frozenset[str]]:
    """De regel van B32 op de vastgelegde greep: hoogstens twee fouten of twijfels. Een brontaal gaat dicht bij twee
    fouten, of bij één als er minder dan dertig van gelezen zijn (PO 2026-12-03: "Ja, versoepel die regel"). Met een tweede
    leesproef (`rest`: alleen wat niet verdacht is) beslist die."""
    if taal in (blad.get("rest") or {}):
        blad = blad["rest"][taal]
        blad = {"greep": {taal: blad.get("greep")}, "labels": {taal: blad.get("labels")}}
    greep = (blad.get("greep") or {}).get(taal) or []
    labels = (blad.get("labels") or {}).get(taal) or {}
    gelezen = {nr: labels[nr] for nr in greep if labels.get(nr) in wg.GELDIG}
    if len(greep) < PROEF_N or len(gelezen) < len(greep):
        return False, f"na het nakijken {len(gelezen)} van de {PROEF_N} gelezen", frozenset()
    mis = [nr for nr, w in gelezen.items() if w in wg.FOUT]
    if len(mis) > MAX_FOUT:
        return False, f"na het nakijken {len(mis)} van de {len(greep)} fout of onzeker: blijft voorlopig", frozenset()
    per_bron = Counter(bronnen.get(nr) or "und" for nr in greep)
    uit = frozenset(b for b, n in Counter(bronnen.get(nr) or "und" for nr in mis).items()
                    if n >= 2 or per_bron[b] < MIN_BRON)
    return True, f"na het nakijken {len(greep)} gelezen, {len(mis)} fout of onzeker", uit


def vrij(rijen: list[dict], vertalingen: dict[str, dict[str, str]], blad: dict, bronnen: dict[str, str],
         fout: frozenset[tuple[str, str]], originelen: dict[str, str]) -> tuple[dict[str, dict[str, str]], dict[str, str]]:
    """Per doeltaal met een open poort de doorgelaten vertalingen, zonder de brontalen die uit bleven, wat ik fout las of
    een woord half in een ander schrift; en per doeltaal waarom wel of niet."""
    lagen = [blad.get("labels") or {}, {t: d.get("labels") or {} for t, d in (blad.get("rest") or {}).items()}]
    gelezen_fout = fout | {(t, nr) for laag in lagen for t, per in laag.items() for nr, w in per.items() if w in wg.FOUT}
    door, uit, waarom = doorgelaten(rijen, vertalingen), {}, {}
    for taal in TALEN:
        open_, waarom[taal], zonder = poort(taal, blad, bronnen)
        if open_:
            mag = door.get(taal, set())
            if taal in (blad.get("rest") or {}):
                mag = zonder_verdacht(taal, mag, rijen, vertalingen, originelen)
            uit[taal] = {nr: vertalingen[nr][taal] for nr in mag if nr in originelen
                         and len(originelen[nr]) <= wg.AFGEKAPT
                         and (bronnen.get(nr) or "und") not in zonder and (taal, nr) not in gelezen_fout
                         and not wg.gemengd(vertalingen[nr][taal], taal, originelen[nr])}
    return uit, waarom


def geldig(antwoorden: list[dict], paginas: dict[str, tuple[str, str]]
           ) -> tuple[dict[str, dict[str, str]], dict[str, str]]:  # pragma: no cover - bestanden
    return vrij(wg._jsonl(OORDELEN), teksten(antwoorden), _blad(), {nr: b for nr, (_, b) in paginas.items()},
                wg.bekend_fout(), {nr: t for nr, (t, _) in paginas.items()})


def _blad() -> dict:  # pragma: no cover - een bestand
    return json.loads(LABELS.read_text(encoding="utf-8")) if LABELS.exists() else {}


def _uitgegeven() -> float:  # pragma: no cover - een bestand
    return sum(b["werkelijk"] if b.get("werkelijk") is not None else b["schatting"] for b in wg._jsonl(BATCHES))


def _per_bewering() -> float:  # pragma: no cover - een bestand
    klaar = [b for b in wg._jsonl(BATCHES) if b.get("werkelijk")]
    return sum(b["werkelijk"] for b in klaar) / sum(len(b["nummers"]) for b in klaar) if klaar else SCHATTING


def _werk() -> tuple[list[str], dict, dict]:  # pragma: no cover - bestanden
    from doublecheck import reikwijdte as rw

    paginas, vertalingen, fout = wg._paginas(), teksten(wg._jsonl(wg.ANTWOORDEN)), wg.bekend_fout()
    scan = rw.laatste(rw._jsonl(rw.VOL))
    al = {r["nummer"] for r in wg._jsonl(OORDELEN)} | {
        nr for b in wg._jsonl(BATCHES) if b.get("werkelijk") is None for nr in b["nummers"]}
    te_doen = {}
    for nr, (tekst, bron) in paginas.items():
        s = scan.get(nr) or {}
        if nr in al or s.get("oordeel") != "internationaal" or s.get("bewering") != tekst:
            continue
        per = {t: v for t, v in (vertalingen.get(nr) or {}).items()
               if t != bron and (t, nr) not in fout and not wg.gemengd(v, t, tekst)}
        if per:
            te_doen[nr] = per
    werk = sorted(te_doen)
    random.Random(ZAAD).shuffle(werk)       # een eerste deel is een eerlijke greep voor de prijs
    return werk, te_doen, paginas


def _indienen(n: int | None, plan: bool = False) -> None:  # pragma: no cover - de Batch API
    import anthropic

    from doublecheck.varianten import laad_sleutel

    werk, te_doen, paginas = _werk()
    werk, per = werk[:n] if n else werk, _per_bewering()
    schatting = per * len(werk)
    print(f"{len(werk)} beweringen, {sum(len(te_doen[nr]) for nr in werk)} vertalingen, geschat ${schatting:.2f} "
          f"(${per:.5f} per bewering); uitgegeven ${_uitgegeven():.2f} van ${GRENS:.2f}")
    if plan or not werk:
        return
    if _uitgegeven() + schatting * MARGE > GRENS:
        raise wg.Weigering("geweigerd: dat past niet onder de grens")
    laad_sleutel()
    client, tweede = anthropic.Anthropic(), wg._tweede()
    for begin in range(0, len(werk), PORTIE):
        deel = werk[begin:begin + PORTIE]
        batch = client.messages.batches.create(requests=[
            {"custom_id": nr, "params": wg.controleverzoek(*paginas[nr], te_doen[nr], VERSIE, MODEL, tweede.get(nr), TALEN)}
            for nr in deel])
        wg._schrijf(BATCHES, [{"id": batch.id, "nummers": deel, "schatting": round(per * len(deel), 2), "versie": VERSIE,
                               "sha": {nr: {t: sha(v) for t, v in te_doen[nr].items()} for nr in deel}}])
        print(f"batch {batch.id}: {len(deel)} beweringen", flush=True)


def _ophalen(wacht: int) -> None:  # pragma: no cover - de Batch API
    import anthropic

    from doublecheck.modellen import MODELLEN
    from doublecheck.varianten import laad_sleutel

    laad_sleutel()
    client, prijs, batches = anthropic.Anthropic(max_retries=6), MODELLEN[MODEL], wg._jsonl(BATCHES)
    einde = time.time() + 60 * wacht
    while True:
        open_ = 0
        for b in batches:
            if b.get("werkelijk") is not None:
                continue
            if client.messages.batches.retrieve(b["id"]).processing_status != "ended":
                open_ += 1
                continue
            kosten, rijen, leeg = 0.0, [], Counter()
            for r in client.messages.batches.results(b["id"]):
                oordelen = {}
                if r.result.type == "succeeded":
                    msg = r.result.message
                    kosten += (msg.usage.input_tokens * prijs["in"] + msg.usage.output_tokens * prijs["uit"]) / 1e6
                    tekst = None if msg.stop_reason == "max_tokens" else "".join(
                        getattr(x, "text", "") or "" for x in msg.content)
                    oordelen = wg.lees_controle(tekst, list(b["sha"][r.custom_id]))
                for t, o in oordelen.items():
                    o["sha"] = b["sha"][r.custom_id][t]
                if not oordelen:
                    leeg[r.result.type] += 1
                    if r.result.type != "succeeded":
                        continue            # niet beantwoord: mag nog eens gevraagd worden
                rijen.append({"nummer": r.custom_id, "oordelen": oordelen})
            wg._schrijf(OORDELEN, rijen)
            b["werkelijk"] = round(kosten, 4)
            BATCHES.write_text("".join(json.dumps(x) + "\n" for x in batches), encoding="utf-8")
            print(f"batch {b['id']}: {len(rijen)} beweringen, zonder oordeel {dict(leeg)}, ${kosten:.2f}", flush=True)
        if not open_ or time.time() > einde:
            break
        time.sleep(60)
    print(f"{open_} batch(es) lopen nog; ${_uitgegeven():.2f} van ${GRENS:.2f}; ${_per_bewering():.5f} per bewering")


def _lezen(taal: str) -> None:  # pragma: no cover - bestanden
    """Legt de greep één keer vast in het labelbestand en schrijft het leesbestand."""
    antwoorden, paginas = wg._jsonl(wg.ANTWOORDEN), wg._paginas()
    vertalingen, blad = teksten(antwoorden), _blad()
    greep = (blad.get("greep") or {}).get(taal)
    if not greep:
        if any(b.get("werkelijk") is None for b in wg._jsonl(BATCHES)):
            raise wg.Weigering("eerst alles ophalen: de greep komt uit de hele ronde")
        door = doorgelaten(wg._jsonl(OORDELEN), vertalingen).get(taal, set()) & set(paginas)
        eerder = set(wg.leesproef(antwoorden, taal))
        greep = leesproef(door, eerder, taal)
        blad.setdefault("_meta", {"bron": "eigen leesproef op data/vertalingen/nakijken.jsonl (PLAN #37.15)",
                                  "licentie": "eigen werk; de beweringen komen uit de vrije feed (CC BY)"})
        blad.setdefault("greep", {})[taal] = greep
        LABELS.write_text(json.dumps(blad, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    tweede = wg._tweede()
    pad = wg.MAP / f"te-lezen-nakijken-{taal}.json"
    pad.write_text(json.dumps([{"nummer": nr, "bron": paginas[nr][1], "origineel": paginas[nr][0],
                                "engels": tweede.get(nr, ""), "vertaling": vertalingen[nr][taal]} for nr in greep],
                              ensure_ascii=False, indent=1), encoding="utf-8")
    print(pad, len(greep), Counter(paginas[nr][1] for nr in greep).most_common(8))


def _lezen_rest(taal: str) -> None:  # pragma: no cover - bestanden
    """De tweede en laatste leesproef: honderd nieuwe uit wat doorgelaten en niet verdacht is, één keer vastgelegd."""
    antwoorden, paginas, rijen, blad = wg._jsonl(wg.ANTWOORDEN), wg._paginas(), wg._jsonl(OORDELEN), _blad()
    vertalingen, tweede = teksten(antwoorden), wg._tweede()
    rest = blad.setdefault("rest", {}).setdefault(taal, {"labels": {}})
    if not rest.get("greep"):
        door = doorgelaten(rijen, vertalingen).get(taal, set()) & set(paginas)
        mag = zonder_verdacht(taal, door, rijen, vertalingen, {nr: t for nr, (t, _) in paginas.items()})
        eerder = set(wg.leesproef(antwoorden, taal)) | set((blad.get("greep") or {}).get(taal) or [])
        rest["greep"] = leesproef(mag, eerder, taal + "-rest")
        LABELS.write_text(json.dumps(blad, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
        print(f"{taal}: {len(mag)} van {len(door)} niet verdacht ({len(mag) / len(door):.0%})")
    pad = wg.MAP / f"te-lezen-nakijken-rest-{taal}.json"
    pad.write_text(json.dumps([{"nummer": nr, "bron": paginas[nr][1], "origineel": paginas[nr][0],
                                "engels": tweede.get(nr, ""), "vertaling": vertalingen[nr][taal]} for nr in rest["greep"]],
                              ensure_ascii=False, indent=1), encoding="utf-8")
    print(pad, len(rest["greep"]), Counter(paginas[nr][1] for nr in rest["greep"]).most_common(6))


def _tellen() -> None:  # pragma: no cover - bestanden
    rijen, blad = wg._jsonl(OORDELEN), _blad()
    bronnen = {nr: b for nr, (_, b) in wg._paginas().items()}
    for taal in TALEN:
        c = Counter(o[taal]["oordeel"] for o in (r["oordelen"] for r in rijen) if taal in o)
        print(f"{taal}: {dict(c)}; afgekeurd {c['verschil'] / max(1, sum(c.values())):.1%}; {poort(taal, blad, bronnen)}")
    print(f"{len(rijen)} beweringen; ${_uitgegeven():.2f} van ${GRENS:.2f}")


def main() -> None:  # pragma: no cover - CLI
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("stap", choices=["plan", "indienen", "ophalen", "lezen", "tellen"])
    p.add_argument("--n", type=int)
    p.add_argument("--wacht", type=int, default=0)
    p.add_argument("--taal", choices=TALEN)
    p.add_argument("--rest", action="store_true", help="lezen: de tweede leesproef, alleen wat niet verdacht is")
    a = p.parse_args()
    try:
        if a.stap in ("plan", "indienen"):
            _indienen(a.n, a.stap == "plan")
        elif a.stap == "ophalen":
            _ophalen(a.wacht)
        elif a.stap == "lezen":
            if not a.taal:
                raise wg.Weigering("lezen vraagt --taal")
            (_lezen_rest if a.rest else _lezen)(a.taal)
        else:
            _tellen()
    except wg.Weigering as fout:
        raise SystemExit(str(fout)) from None


if __name__ == "__main__":  # pragma: no cover
    main()
