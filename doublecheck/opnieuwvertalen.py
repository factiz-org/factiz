"""Een taal opnieuw vertaald (PLAN #34.2bn, #37.15; PO 2026-12-03: "Ja, Arabisch").

    python -m doublecheck.opnieuwvertalen proef|plan|indienen|ophalen [--wacht M]|lezen|tellen --taal ar

Een Engelse bewering gaat naar Haiku, elke andere naar Sonnet, beide met `weergave-v6`, alleen de internationale checks
(`reikwijdte`). Eerst een proef van 100, gelezen vóór de volle ronde. Daarna via de Batch API op openbare beweringen, en een
leesproef van 100 met de poort van `vertaalcontrole`. Uitvoer in `data/vertalingen/opnieuw-<taal>*.jsonl`.
"""
from __future__ import annotations

import argparse
import json
import random
import time
from collections import Counter

from doublecheck import vertaalcontrole as vc
from doublecheck import weergave as wg

TALEN = ("ar", "nl", "de")
# het Nederlands en Duits missen vooral wat uit het Engels komt (B32 sloot die brontaal); alleen dat, ook de regionale checks
# (PO 2026-12-03: "Ja, doe Nederlands en Duits nu", samen hoogstens $10)
ALLEEN_ENGELS = ("nl", "de")
GRENZEN = {"nl": 5.00, "de": 5.00}
GRENS_PROEF = 1.00      # dollar
GRENS = 48.00           # dollar per taal, proef en ronde samen
PORTIE = 10_000
LABELS = wg.WORTEL / "docs" / "steekproeven" / "37.15-opnieuw.json"
ZAAD = 3717
MAKERS = {"ar": "claude-haiku-5-5 en claude-sonnet-5-5, weergave-v6",
          **dict.fromkeys(ALLEEN_ENGELS, "claude-haiku-5-5, weergave-v1 en weergave-v6")}


def model_voor(bron: str) -> str:
    return "haiku" if bron == "en" else "sonnet"


def _pad(taal: str, soort: str = ""):  # pragma: no cover
    return wg.MAP / f"opnieuw-{taal}{soort}.jsonl"


def _blad() -> dict:  # pragma: no cover - een bestand
    return json.loads(LABELS.read_text(encoding="utf-8")) if LABELS.exists() else {}


def _paginas(taal: str) -> dict[str, tuple[str, str]]:  # pragma: no cover - bestanden
    """De internationale checks die niet al in deze taal zijn."""
    from doublecheck import reikwijdte as rw

    if taal in ALLEEN_ENGELS:
        return {nr: x for nr, x in wg._paginas().items() if x[1] == "en"}
    scan = rw.laatste(rw._jsonl(rw.VOL))
    return {nr: (t, b) for nr, (t, b) in wg._paginas().items() if b != taal
            and (scan.get(nr) or {}).get("oordeel") == "internationaal" and scan[nr].get("bewering") == t}


def _uitgegeven(taal: str) -> float:  # pragma: no cover - bestanden
    return (sum(r["kosten"] for r in wg._jsonl(_pad(taal, "-proef")))
            + sum(b["werkelijk"] if b.get("werkelijk") is not None else b["schatting"]
                  for b in wg._jsonl(_pad(taal, "-batches"))))


def _kosten(msg, model: str, batch: bool) -> float:  # pragma: no cover
    from doublecheck.modellen import MODELLEN

    p = MODELLEN[model]
    return (1 if batch else 2) * (msg.usage.input_tokens * p["in"] + msg.usage.output_tokens * p["uit"]) / 1e6


def _tekst(msg) -> str | None:  # pragma: no cover
    return None if msg.stop_reason == "max_tokens" else "".join(
        getattr(b, "text", "") or "" for b in msg.content if getattr(b, "type", "") == "text")


def _proef(taal: str) -> None:  # pragma: no cover - een model
    """Honderd willekeurige: elk met het model van haar brontaal, en de Engelse ook met Sonnet om te vergelijken."""
    from concurrent.futures import ThreadPoolExecutor

    import anthropic

    from doublecheck.varianten import laad_sleutel

    paginas, tweede = _paginas(taal), wg._tweede()
    greep = random.Random(f"{ZAAD}-{taal}-proef").sample(sorted(paginas), 100)
    klaar = {(r["nummer"], r["model"]) for r in wg._jsonl(_pad(taal, "-proef"))}
    werk = [(nr, m) for nr in greep for m in ([model_voor(paginas[nr][1])] if taal in ALLEEN_ENGELS
            else sorted({model_voor(paginas[nr][1]), "sonnet"})) if (nr, m) not in klaar]
    if 0.005 * sum(m == "sonnet" for _, m in werk) > GRENS_PROEF:
        raise wg.Weigering("geweigerd: de proef past niet onder de grens")
    laad_sleutel()
    client = anthropic.Anthropic(max_retries=6)

    def een(x):
        nr, m = x
        msg = client.messages.create(**wg.verzoek(*paginas[nr], [taal], m, wg.VERSIE_V6, engels=tweede.get(nr)))
        return {"nummer": nr, "bron": paginas[nr][1], "model": m, "kosten": round(_kosten(msg, m, False), 7),
                "vertaling": wg.lees(_tekst(msg), [taal]).get(taal, "")}

    with ThreadPoolExecutor(8) as pool:
        wg._schrijf(_pad(taal, "-proef"), list(pool.map(een, werk)))
    rijen = {(r["nummer"], r["model"]): r for r in wg._jsonl(_pad(taal, "-proef"))}
    for naam, kies in (("", lambda nr: model_voor(paginas[nr][1])), ("-en-sonnet", lambda nr: "sonnet"))[:1 if taal in ALLEEN_ENGELS else 2]:
        uit = [{"nummer": nr, "bron": paginas[nr][1], "origineel": paginas[nr][0], "engels": tweede.get(nr, ""),
                "vertaling": rijen[(nr, kies(nr))]["vertaling"]} for nr in greep
               if not naam or paginas[nr][1] == "en"]
        (wg.MAP / f"te-lezen-opnieuw-{taal}-proef{naam}.json").write_text(
            json.dumps(uit, ensure_ascii=False, indent=1), encoding="utf-8")
        print(naam or "proef", len(uit), Counter(u["bron"] for u in uit).most_common(6),
              "leeg", sum(not u["vertaling"] for u in uit),
              "gemengd", sum(wg.gemengd(u["vertaling"], taal, u["origineel"]) for u in uit))
    per = {m: [r["kosten"] / 2 for r in rijen.values() if r["model"] == m and (m == "haiku" or r["bron"] != "en")]
           for m in ("haiku", "sonnet")}
    telling = Counter(model_voor(b) for _, b in paginas.values())
    for m, k in per.items():
        if not k:
            continue
        print(f"{m}: ${sum(k) / len(k):.6f} per vertaling via de batch; {telling[m]} te doen: "
              f"${sum(k) / len(k) * telling[m]:.2f}")
    print(f"uitgegeven ${_uitgegeven(taal):.2f} van ${GRENZEN.get(taal, GRENS):.2f}")


def goede(rijen: list[dict], taal: str, paginas: dict[str, tuple[str, str]]) -> dict[str, dict]:
    """Per bewering de laatste bruikbare vertaling: niet leeg en zonder een woord half in een ander schrift."""
    uit = {}
    for r in rijen:
        if r["nummer"] in paginas and r["vertaling"] and not wg.gemengd(r["vertaling"], taal, paginas[r["nummer"]][0]):
            uit[r["nummer"]] = r
    return uit


def te_vragen(rijen: list[dict], taal: str, paginas: dict[str, tuple[str, str]], onderweg: set[str]) -> dict[str, str]:
    """Per bewering het model: dat van haar brontaal, en Sonnet waar Haiku niets bruikbaars gaf; nooit twee keer hetzelfde."""
    goed, gehad = goede(rijen, taal, paginas), {(r["nummer"], r["model"]) for r in rijen}
    uit = {}
    for nr, (_, bron) in paginas.items():
        if nr in goed or nr in onderweg:
            continue
        for m in dict.fromkeys((model_voor(bron), *(() if taal in ALLEEN_ENGELS else ("sonnet",)))):
            if (nr, m) not in gehad:
                uit[nr] = m
                break
    return uit


def geldig(alle: dict[str, tuple[str, str]]) -> tuple[dict[str, dict[str, str]], dict[str, str]]:  # pragma: no cover
    """Wat de uitgave mee mag nemen, per taal met een open poort; en waarom wel of niet."""
    blad, uit, waarom = _blad(), {}, {}
    bronnen = {nr: b for nr, (_, b) in alle.items()}
    fout = wg.bekend_fout()
    for taal in TALEN:
        open_, waarom[taal], zonder = vc.poort(taal, blad, bronnen)
        mis = {nr for nr, w in ((blad.get("labels") or {}).get(taal) or {}).items() if w in wg.FOUT}
        mis |= {nr for nr, w in ((blad.get("proef") or {}).get(taal) or {}).items() if w in wg.FOUT}
        if open_:
            mag = None
            if taal in (blad.get("rest") or {}):        # alleen wat Sonnet nakeek en goed vond (`tiencontrole`)
                from doublecheck import tiencontrole as tc

                _, vert, rijen, _ = tc._stand(taal)
                mag = tc.goedgekeurd(rijen, vert)
                mis |= {nr for nr, w in blad["rest"][taal]["labels"].items() if w in wg.FOUT}
            uit[taal] = {nr: r["vertaling"] for nr, r in goede(wg._jsonl(_pad(taal)), taal, alle).items()
                         if (bronnen.get(nr) or "und") not in zonder and (mag is None or nr in mag) and nr not in mis and bronnen.get(nr) != taal}
    return uit, waarom


def is_open(taal: str) -> bool:  # pragma: no cover - bestanden
    return vc.poort(taal, _blad(), {})[0]


def _indienen(taal: str, plan: bool) -> None:  # pragma: no cover - de Batch API
    import anthropic

    from doublecheck.varianten import laad_sleutel

    paginas, rijen, batches = _paginas(taal), wg._jsonl(_pad(taal)), wg._jsonl(_pad(taal, "-batches"))
    onderweg = {nr for b in batches if b.get("werkelijk") is None for nr in b["nummers"]}
    werk = te_vragen(rijen, taal, paginas, onderweg)
    proef = wg._jsonl(_pad(taal, "-proef"))
    per = {}
    for m in ("haiku", "sonnet"):
        k = [r["kosten"] / 2 for r in proef if r["model"] == m and (m == "haiku" or r["bron"] != "en")]
        per[m] = sum(k) / len(k) if k else 0.002
    schatting = sum(per[m] for m in werk.values())
    print(f"{Counter(werk.values())} te vertalen, geschat ${schatting:.2f}; uitgegeven ${_uitgegeven(taal):.2f} van ${GRENZEN.get(taal, GRENS):.2f}")
    if plan or not werk:
        return
    if _uitgegeven(taal) + schatting * 1.1 > GRENZEN.get(taal, GRENS):
        raise wg.Weigering("geweigerd: dat past niet onder de grens")
    laad_sleutel()
    client, tweede = anthropic.Anthropic(), wg._tweede()
    for m in ("haiku", "sonnet"):
        nummers = sorted(nr for nr, x in werk.items() if x == m)
        for begin in range(0, len(nummers), PORTIE):
            deel = nummers[begin:begin + PORTIE]
            batch = client.messages.batches.create(requests=[
                {"custom_id": nr, "params": wg.verzoek(*paginas[nr], [taal], m, wg.VERSIE_V6, engels=tweede.get(nr))}
                for nr in deel])
            wg._schrijf(_pad(taal, "-batches"), [{"id": batch.id, "model": m, "nummers": deel,
                                                  "schatting": round(per[m] * len(deel), 2)}])
            print(f"batch {batch.id}: {len(deel)} met {m}", flush=True)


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
            kosten, rijen, leeg = 0.0, [], Counter()
            for r in client.messages.batches.results(b["id"]):
                if r.result.type != "succeeded":
                    leeg[r.result.type] += 1
                    continue
                kosten += _kosten(r.result.message, b["model"], True)
                vertaling = wg.lees(_tekst(r.result.message), [taal]).get(taal, "")
                leeg["leeg"] += not vertaling
                rijen.append({"nummer": r.custom_id, "model": b["model"], "vertaling": vertaling})
            wg._schrijf(_pad(taal), rijen)
            b["werkelijk"] = round(kosten, 4)
            pad.write_text("".join(json.dumps(x) + "\n" for x in batches), encoding="utf-8")
            print(f"batch {b['id']}: {len(rijen)} met {b['model']}, {dict(leeg)}, ${kosten:.2f}", flush=True)
        if not open_ or time.time() > einde:
            break
        time.sleep(60)
    print(f"{open_} batch(es) lopen nog; ${_uitgegeven(taal):.2f} van ${GRENZEN.get(taal, GRENS):.2f}", flush=True)


def _lezen(taal: str) -> None:  # pragma: no cover - bestanden
    paginas, blad, tweede = _paginas(taal), _blad(), wg._tweede()
    if any(b.get("werkelijk") is None for b in wg._jsonl(_pad(taal, "-batches"))):
        raise wg.Weigering("eerst alles ophalen")
    goed = goede(wg._jsonl(_pad(taal)), taal, paginas)
    greep = (blad.get("greep") or {}).get(taal)
    if not greep:
        eerder = {r["nummer"] for r in wg._jsonl(_pad(taal, "-proef"))}
        greep = vc.leesproef(set(goed), eerder, f"opnieuw-{taal}")
        blad.setdefault("_meta", {"bron": "eigen leesproef op data/vertalingen/opnieuw-<taal>.jsonl (PLAN #37.15)",
                                  "licentie": "eigen werk; de beweringen komen uit de vrije feed (CC BY)"})
        blad.setdefault("greep", {})[taal] = greep
        LABELS.write_text(json.dumps(blad, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    pad = wg.MAP / f"te-lezen-opnieuw-{taal}.json"
    pad.write_text(json.dumps([{"nummer": nr, "bron": paginas[nr][1], "origineel": paginas[nr][0],
                                "engels": tweede.get(nr, ""), "vertaling": goed[nr]["vertaling"]} for nr in greep],
                              ensure_ascii=False, indent=1), encoding="utf-8")
    print(pad, len(greep), f"{len(goed)} van {len(paginas)} bruikbaar", Counter(paginas[nr][1] for nr in greep).most_common(6))


def _tellen(taal: str) -> None:  # pragma: no cover - bestanden
    paginas = _paginas(taal)
    rijen = wg._jsonl(_pad(taal))
    print(f"{len(goede(rijen, taal, paginas))} van {len(paginas)} bruikbaar; ${_uitgegeven(taal):.2f} van ${GRENZEN.get(taal, GRENS):.2f}; "
          f"{vc.poort(taal, _blad(), {nr: b for nr, (_, b) in paginas.items()})}")


def main() -> None:  # pragma: no cover - CLI
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("stap", choices=["proef", "plan", "indienen", "ophalen", "lezen", "tellen"])
    p.add_argument("--taal", choices=TALEN, required=True)
    p.add_argument("--wacht", type=int, default=0)
    a = p.parse_args()
    try:
        if a.stap == "proef":
            _proef(a.taal)
        elif a.stap in ("plan", "indienen"):
            _indienen(a.taal, a.stap == "plan")
        elif a.stap == "ophalen":
            _ophalen(a.taal, a.wacht)
        elif a.stap == "lezen":
            _lezen(a.taal)
        else:
            _tellen(a.taal)
    except wg.Weigering as fout:
        raise SystemExit(str(fout)) from None


if __name__ == "__main__":  # pragma: no cover
    main()
