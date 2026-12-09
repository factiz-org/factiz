"""De uitleg van de redactie bij haar oordeel (PLAN #36.6, PO 2026-12-08: "Ja, bouw het").

In ClaimReview zet een redactie naast haar oordeel soms een zin die zegt waarom: `reviewRating.ratingExplanation`.
FactCheck.org vroeg ons die te tonen (2026-12-08). Hij staat in dezelfde feed van Data Commons (CC BY) als de check zelf,
bij 22.709 checks; het lab bewaart hem niet, dus de uitgave leest hem uit de feed, per link van de check.

Eén artikel kan meer beweringen checken, elk met een eigen uitleg. Dan beslist de tekst van de bewering; zonder een
bewering die precies past geen uitleg, nooit die van een andere bewering.
"""

from __future__ import annotations

import json
from pathlib import Path

WORTEL = Path(__file__).resolve().parent.parent
FEEDMAP = WORTEL / "data" / "vooruitblik" / "feed"
OUDE_FEED = WORTEL / "data" / "datacommons-claimreview.json"
LENGTE = 600            # langer is geen zin meer maar een stuk van het artikel


def _schoon(tekst) -> str:
    return " ".join(tekst.split()) if isinstance(tekst, str) else ""


def uit_feed(feed: dict) -> dict[str, list[tuple[str, str]]]:
    """Per link van een check: (bewering, uitleg) voor elke ClaimReview met een uitleg. Een uitleg die alleen het oordeel
    herhaalt, of te lang is, telt niet."""
    per: dict[str, list[tuple[str, str]]] = {}
    for element in feed.get("dataFeedElement") or []:
        inhoud = element.get("item")
        for review in (inhoud if isinstance(inhoud, list) else [inhoud]) or []:
            if not isinstance(review, dict) or not isinstance(review.get("url"), str):
                continue
            rating = review.get("reviewRating")
            rating = rating[0] if isinstance(rating, list) and rating else rating
            if not isinstance(rating, dict):
                continue
            zin = _schoon(rating.get("ratingExplanation"))
            oordeel = _schoon(rating.get("alternateName") or rating.get("name"))
            if not zin or len(zin) > LENGTE or zin.casefold() == oordeel.casefold():
                continue
            paar = (_schoon(review.get("claimReviewed")), zin)
            lijst = per.setdefault(review["url"].strip(), [])
            if paar not in lijst:
                lijst.append(paar)
    return per


def kies(per: dict[str, list[tuple[str, str]]], url: str, bewering: str) -> str:
    """De uitleg bij deze check: de enige die bij de link hoort, of anders die van precies deze bewering."""
    kandidaten = per.get(url) or []
    zinnen = {zin for _, zin in kandidaten}
    if len(zinnen) == 1:
        return zinnen.pop()
    passend = {zin for tekst, zin in kandidaten if tekst.casefold() == _schoon(bewering).casefold()}
    return passend.pop() if len(passend) == 1 else ""


def nieuwste_feed() -> Path | None:
    """De nieuwste stand van de feed die het lab bewaarde (`vooruitblik`), anders de oude download."""
    standen = sorted(FEEDMAP.glob("feed-*.json"))
    if standen:
        return standen[-1]
    return OUDE_FEED if OUDE_FEED.exists() else None


def lees(pad: Path | None = None) -> dict[str, list[tuple[str, str]]]:
    pad = pad or nieuwste_feed()
    if pad is None:
        return {}
    return uit_feed(json.loads(Path(pad).read_text(encoding="utf-8")))
