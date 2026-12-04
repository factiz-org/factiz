"""Sonnet kijkt vertalingen uit het Engels na, tien beweringen in één vraag, en noemt alleen wat niet klopt (PLAN #37.15).

    python -m doublecheck.tiencontrole proef|plan|indienen|ophalen [--wacht M]|lezen|tellen --taal nl

De vaste tekst telt zo één keer per tien, en een goede vertaling kost geen antwoord. De proef gaat over de paren die al
gelezen zijn (`37.15-opnieuw.json`), met het model dat de lezer niet kent.
"""
from __future__ import annotations

import argparse
import json
import random
import time
from collections import Counter

from doublecheck import opnieuwvertalen as ov
from doublecheck import vertaalcontrole as vc
from doublecheck import weergave as wg

PER_VRAAG = 10
VERSIE = "tien-v1"
PROEF = wg.MAP / "tiencontrole-proef.jsonl"
GRENS_PROEF = 1.00
GRENS = 17.00           # dollar per taal (PO 2026-12-03: "Ja, Nederlands")
SCHATTING = 0.0003      # dollar per bewering, uit de proef
TALEN = ("nl",)
PORTIE = 2_000          # vragen per batch

SYSTEEM = (
    "You check machine translations of claims that fact-checkers have checked, for a public archive. A translation must "
    "say what the original says: no more and no less. The claim itself may be false, offensive or badly written; judge "
    "only whether the translation matches it.\n"
    "For every numbered item compare piece by piece: who (people, organisations, offices and their rank), what was done "
    "and who did it to whom, where, when, how many, and whether something is stated, denied, asked or only alleged. "
    "Watch for opposites, idioms taken literally, a possibility that became a fact (may / cannot), a word with two "
    "meanings read the wrong way, and parts attached to the wrong person or thing.\n"
    "Report an item only if a reader of the translation would learn a different fact, or if the meaning was lost or "
    "invented. Style, grammar, word choice and untranslated names are fine. Give the item number and a few English words "
    "on what differs. If everything matches, return an empty list.")


def verzoek(paren: list[tuple[str, str]], taal: str, effort: str = "low") -> dict:
    from doublecheck.modellen import MODELLEN

    schema = {"type": "object", "additionalProperties": False, "required": ["wrong"], "properties": {
        "wrong": {"type": "array", "items": {"type": "object", "additionalProperties": False, "required": ["item", "note"],
                                             "properties": {"item": {"type": "integer"}, "note": {"type": "string"}}}}}}
    vraag = "\n\n".join(f"[{i}] English: {o}\n{wg.NAAM[taal]}: {v}" for i, (o, v) in enumerate(paren, 1))
    return {"model": MODELLEN["sonnet"]["id"], "max_tokens": 6000, "system": SYSTEEM,
            "messages": [{"role": "user", "content": vraag}],
            "output_config": {"effort": effort, "format": {"type": "json_schema", "schema": schema}}}


def lees(tekst: str | None, n: int) -> dict[int, str] | None:
    """De gemelde nummers met hun reden, of niets als het antwoord niet te lezen is (dan is er niets nagekeken)."""
    try:
        return {r["item"]: " ".join(r["note"].split()) for r in json.loads(tekst or "")["wrong"] if 1 <= r["item"] <= n}
    except (json.JSONDecodeError, KeyError, TypeError):
        return None


def _pad(taal: str, soort: str = ""):  # pragma: no cover
    return wg.MAP / f"tien-{taal}{soort}.jsonl"


def goedgekeurd(rijen: list[dict], vertalingen: dict[str, str]) -> set[str]:
    """Wat nagekeken en niet gemeld is, en nog precies dezelfde vertaling heeft. Zonder oordeel is niet goed."""
    return {r["nummer"] for r in rijen if r["goed"] and r["nummer"] in vertalingen
            and r["sha"] == vc.sha(vertalingen[r["nummer"]])}


def _stand(taal: str):  # pragma: no cover - bestanden
    paginas = ov._paginas(taal)
    vert = {nr: r["vertaling"] for nr, r in ov.goede(wg._jsonl(ov._pad(taal)), taal, paginas).items()}
    return paginas, vert, wg._jsonl(_pad(taal)), wg._jsonl(_pad(taal, "-batches"))


def _uitgegeven(batches: list[dict]) -> float:
    return sum(b["werkelijk"] if b.get("werkelijk") is not None else b["schatting"] for b in batches)


def _indienen(taal: str, plan: bool) -> None:  # pragma: no cover - de Batch API
    import anthropic

    from doublecheck.varianten import laad_sleutel

    paginas, vert, rijen, batches = _stand(taal)
    al = {r["nummer"] for r in rijen} | {nr for b in batches if b.get("werkelijk") is None for d in b["delen"].values() for nr in d}
    werk = sorted(set(vert) - al)
    random.Random(f"tien-vol-{taal}").shuffle(werk)
    klaar = [b for b in batches if b.get("werkelijk")]
    per = sum(b["werkelijk"] for b in klaar) / sum(len(d) for b in klaar for d in b["delen"].values()) if klaar else SCHATTING
    print(f"{len(werk)} beweringen, geschat ${per * len(werk):.2f}; uitgegeven ${_uitgegeven(batches):.2f} van ${GRENS:.2f}")
    if plan or not werk:
        return
    if _uitgegeven(batches) + per * len(werk) * 1.1 > GRENS:
        raise wg.Weigering("geweigerd: dat past niet onder de grens")
    laad_sleutel()
    client = anthropic.Anthropic()
    delen = [werk[i:i + PER_VRAAG] for i in range(0, len(werk), PER_VRAAG)]
    for begin in range(0, len(delen), PORTIE):
        portie = {f"d{begin + i}": d for i, d in enumerate(delen[begin:begin + PORTIE])}
        batch = client.messages.batches.create(requests=[
            {"custom_id": k, "params": verzoek([(paginas[nr][0], vert[nr]) for nr in d], taal)} for k, d in portie.items()])
        n = sum(len(d) for d in portie.values())
        wg._schrijf(_pad(taal, "-batches"), [{"id": batch.id, "delen": portie, "schatting": round(per * n, 2),
                                              "sha": {nr: vc.sha(vert[nr]) for d in portie.values() for nr in d}}])
        print(f"batch {batch.id}: {n} beweringen", flush=True)


def _ophalen(taal: str, wacht: int) -> None:  # pragma: no cover - de Batch API
    import anthropic

    from doublecheck.varianten import laad_sleutel

    laad_sleutel()
    client, pad = anthropic.Anthropic(max_retries=6), _pad(taal, "-batches")
    batches, einde = wg._jsonl(pad), time.time() + 60 * wacht
    while True:
        open_ = 0
        for b in batches:
            if b.get("werkelijk") is not None:
                continue
            if client.messages.batches.retrieve(b["id"]).processing_status != "ended":
                open_ += 1
                continue
            kosten, rijen, c = 0.0, [], Counter()
            for r in client.messages.batches.results(b["id"]):
                if r.result.type != "succeeded":
                    c[r.result.type] += 1
                    continue
                kosten += ov._kosten(r.result.message, "sonnet", True)
                deel = b["delen"][r.custom_id]
                gemeld = lees(ov._tekst(r.result.message), len(deel))
                for i, nr in enumerate(deel, 1):
                    goed = gemeld is not None and i not in gemeld
                    c["goed" if goed else "gemeld" if gemeld is not None else "onleesbaar"] += 1
                    rijen.append({"nummer": nr, "goed": goed, "sha": b["sha"][nr], "wat": (gemeld or {}).get(i, "")})
            wg._schrijf(_pad(taal), rijen)
            b["werkelijk"] = round(kosten, 4)
            pad.write_text("".join(json.dumps(x) + "\n" for x in batches), encoding="utf-8")
            print(f"batch {b['id']}: {dict(c)}, ${kosten:.2f}", flush=True)
        if not open_ or time.time() > einde:
            break
        time.sleep(60)
    print(f"{open_} batch(es) lopen nog; ${_uitgegeven(batches):.2f} van ${GRENS:.2f}", flush=True)


def _lezen(taal: str) -> None:  # pragma: no cover - bestanden
    """De leesproef uit wat goedgekeurd is: één keer vastgelegd, zonder wat al gelezen is."""
    paginas, vert, rijen, batches = _stand(taal)
    if any(b.get("werkelijk") is None for b in batches):
        raise wg.Weigering("eerst alles ophalen")
    blad = ov._blad()
    rest = blad.setdefault("rest", {}).setdefault(taal, {"labels": {}})
    if not rest.get("greep"):
        eerder = set((blad.get("proef") or {}).get(taal) or {}) | set((blad.get("greep") or {}).get(taal) or [])
        rest["greep"] = vc.leesproef(goedgekeurd(rijen, vert), eerder, f"tien-{taal}")
        ov.LABELS.write_text(json.dumps(blad, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    pad = wg.MAP / f"te-lezen-tien-{taal}.json"
    pad.write_text(json.dumps([{"nummer": nr, "bron": paginas[nr][1], "origineel": paginas[nr][0], "engels": "",
                                "vertaling": vert[nr]} for nr in rest["greep"]], ensure_ascii=False, indent=1), encoding="utf-8")
    print(pad, len(rest["greep"]), f"{len(goedgekeurd(rijen, vert))} van {len(vert)} goedgekeurd")


def _proefparen(taal: str) -> list[tuple[str, str, str, str]]:  # pragma: no cover - bestanden
    blad = ov._blad()
    paginas, uit = wg._paginas(), []
    proef = {r["nummer"]: r["vertaling"] for r in wg._jsonl(ov._pad(taal, "-proef"))}
    vol = {r["nummer"]: r["vertaling"] for r in wg._jsonl(ov._pad(taal))}
    for laag, bron in ((blad["proef"].get(taal) or {}, proef), ((blad.get("labels") or {}).get(taal) or {}, vol)):
        uit += [(nr, paginas[nr][0], bron[nr], label) for nr, label in laag.items() if nr in paginas and nr in bron]
    random.Random(f"tien-{taal}").shuffle(uit)
    return uit


def _proef(effort: str) -> None:  # pragma: no cover - een model
    from concurrent.futures import ThreadPoolExecutor

    import anthropic

    from doublecheck.varianten import laad_sleutel

    if sum(r["kosten"] for r in wg._jsonl(PROEF)) + 0.3 > GRENS_PROEF:
        raise SystemExit("geweigerd: de grens van de proef is bereikt")
    laad_sleutel()
    client = anthropic.Anthropic(max_retries=6)
    for taal in ("nl", "de"):
        paren = _proefparen(taal)
        delen = [paren[i:i + PER_VRAAG] for i in range(0, len(paren), PER_VRAAG)]

        def een(deel):
            msg = client.messages.create(**verzoek([(o, v) for _, o, v, _ in deel], taal, effort))
            return lees(ov._tekst(msg), len(deel)), ov._kosten(msg, "sonnet", False), msg.usage.output_tokens

        with ThreadPoolExecutor(6) as pool:
            uit = list(pool.map(een, delen))
        c, kosten = Counter(), sum(k for _, k, _ in uit)
        for deel, (gemeld, _, _) in zip(delen, uit, strict=True):
            for i, (nr, o, v, label) in enumerate(deel, 1):
                fout, weg = label in wg.FOUT, gemeld is None or i in gemeld
                c["fout" if fout else label] += 1
                c[("fout" if fout else label) + "_weg"] += weg
                if fout or weg:
                    print(f"  {taal} {nr} [{label}] {'GEMELD ' + (gemeld or {}).get(i, '') if weg else 'gemist'}")
        wg._schrijf(PROEF, [{"taal": taal, "versie": VERSIE, "effort": effort, "n": len(paren), "kosten": kosten}])
        print(f"{taal} {effort}: {c['fout_weg']} van {c['fout']} fouten, {c['trouw_weg']} van {c['trouw']} trouw en "
              f"{c['klein_weg']} van {c['klein']} klein gemeld; ${kosten:.3f}, via de batch ${kosten / 2 / len(paren):.6f} per "
              f"bewering; {sum(t for *_, t in uit) / len(paren):.0f} tokens uit per bewering")


def main() -> None:  # pragma: no cover - CLI
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("stap", choices=["proef", "plan", "indienen", "ophalen", "lezen"])
    p.add_argument("--taal", choices=TALEN, default="nl")
    p.add_argument("--wacht", type=int, default=0)
    p.add_argument("--effort", default="low", choices=["low", "medium", "high"])
    a = p.parse_args()
    try:
        if a.stap == "proef":
            _proef(a.effort)
        elif a.stap in ("plan", "indienen"):
            _indienen(a.taal, a.stap == "plan")
        elif a.stap == "ophalen":
            _ophalen(a.taal, a.wacht)
        else:
            _lezen(a.taal)
    except wg.Weigering as fout:
        raise SystemExit(str(fout)) from None


if __name__ == "__main__":  # pragma: no cover
    main()
