"""De collages van de site (PLAN #34.2ck, SPECS E9.S37, DESIGNSYSTEEM §3.7): foto's uit open archieven, uitgescheurd of
uitgeknipt, met een drukraster, op papier over elkaar gelegd. Lokaal, zonder model en zonder netwerk, vast zaad per stuk.

    python -m doublecheck.knipsels maken

leest de foto's uit `data/knipsels/` (buiten git; de bronnen staan in `content/fotos.json`) en schrijft de beelden naar
`factiz_site/static/knipsels/`, de opmaak naar `site/src/styles/knipsels.css` en wat er is naar `site/src/lib/knipsels.json`.
Het vrijstaand knippen (de maskers in `data/knipsels/mask/`) doet `data/knipsels/knip.swift` met Vision van macOS."""
import hashlib
import json
import sys
import zlib
from pathlib import Path

import numpy as np
from PIL import Image, ImageEnhance
from scipy.ndimage import binary_fill_holes, gaussian_filter, label
from scipy.ndimage import distance_transform_edt as edt

WORTEL = Path(__file__).resolve().parent.parent
BRON = WORTEL / "data" / "knipsels"
UIT = WORTEL / "factiz_site" / "static" / "knipsels"
CSS = WORTEL / "site" / "src" / "styles" / "knipsels.css"
LIJST = WORTEL / "site" / "src" / "lib" / "knipsels.json"
PAPIER = np.array([240, 233, 218.0])
INKT = np.array([30, 27, 25.0])
ORANJE = "#f25c05"
PAD = 34                # de rand om een stuk waar de rafel in loopt
DIM = 0.88              # een foto in de donkere stand: iets gedimd, nooit omgekeerd
DEELBAND = (1200, 228)  # de band boven een deelplaatje (`factiz_site/deelbeeld.py`)
DEEL_COLLAGE = 600      # hoe breed de collage er rechts op ligt
UITSNEDE = {"start": .22, "thema:people": .1, "thema:climate": .05}     # waar de band haar uitsnijdt: 0 boven, 1 onder
SCHAAL = 1.6            # pixels per punt, voor een scherp scherm


def _hex(kleur: str) -> np.ndarray:
    return np.array([int(kleur[i:i + 2], 16) for i in (1, 3, 5)], float)


def _ruis(rng, vorm, s) -> np.ndarray:
    r = gaussian_filter(rng.standard_normal(vorm), s, mode="wrap")
    return r / r.std()


def _raster(l, cel, hoek) -> np.ndarray:
    """Drukpunten op een gedraaid raster: 1 is papier, 0 is inkt."""
    h, w = l.shape
    y, x = np.mgrid[:h, :w]
    c, s = np.cos(np.radians(hoek)), np.sin(np.radians(hoek))
    u, v = (x * c + y * s) / cel, (-x * s + y * c) / cel
    punt = (np.cos(2 * np.pi * u) + np.cos(2 * np.pi * v)) / 4 + .5
    return np.clip((l - punt) * 3.2 + .5, 0, 1)


def stuk(naam: str, w: int, crop=(0, 0, 1, 1), stijl="zw", rand="scheur", cel=7.0, zaad="", h=None, gat=False, dun=False) -> Image.Image:
    """Eén stuk papier met doorzichtige rand. `naam` is een foto of een kleur (#rrggbb); `stijl` is zw, kleur of nacht (een
    kaart of brief met licht en donker omgedraaid); `rand` is scheur of knip; `gat` laat een open vorm open; `dun` houdt
    smalle delen, zoals het oor van een beker, in beeld op een klein stuk."""
    rng = np.random.default_rng(zlib.crc32((naam + stijl + rand + zaad).encode()))
    vlak, mk = naam.startswith("#"), None
    if vlak:
        rgb = np.ones((h, w, 3)) * _hex(naam)
    else:
        im = Image.open(next((BRON / "fotos").glob(f"{naam}.*"))).convert("RGB")
        b = tuple(int(q * m) for q, m in zip(crop, im.size * 2))
        h = round(w * (b[3] - b[1]) / (b[2] - b[0]))
        if rand == "knip":
            m = Image.open(BRON / "mask" / f"{naam}.png").convert("L").resize(im.size).crop(b)
            mk = np.asarray(m.resize((w, h), Image.LANCZOS), float) > 110
        rgb = np.asarray(im.crop(b).resize((w, h), Image.LANCZOS), float)
    rgb = np.pad(rgb, ((PAD, PAD), (PAD, PAD), (0, 0)), mode="edge")
    hh, ww = rgb.shape[:2]
    if not vlak:
        l = rgb @ [.3, .59, .11] / 255
        kern = l[PAD:-PAD, PAD:-PAD]
        lo, hi = np.percentile(kern if mk is None else kern[mk], (1.5, 98.5))
        l = np.clip((l - lo) / (hi - lo + 1e-6), 0, 1)
        ls = l + (l - gaussian_filter(l, 3)) * .7
        if stijl == "zw":
            t = .42 * np.clip(ls, 0, 1) + .58 * _raster(np.clip(ls * .92 + .04, 0, 1), cel, 45)
            rgb = INKT + (PAPIER - INKT) * t[..., None]
        else:                       # iets vaal, met een licht raster eroverheen
            g = (l * 255)[..., None]
            rgb = np.clip(rgb * .80 + g * .20, 0, 255) / 255 * PAPIER * 1.03
            rgb = rgb * (1 - .22 * (1 - _raster(np.clip(ls * .8 + .25, 0, 1), cel, 45)[..., None]))
            if stijl == "nacht":    # licht en donker omgedraaid, de tint blijft
                mx, mn = rgb.max(2, keepdims=True), rgb.min(2, keepdims=True)
                rgb = np.clip(rgb + 255 - mx - mn, 0, 255)
                g = rgb.mean(2, keepdims=True)
                rgb = np.clip(g + (rgb - g) * .6, 0, 255) / 255
                rgb = np.array([22, 34, 48.]) + rgb ** 1.35 * np.array([225, 208, 186.])
    rgb = rgb + (_ruis(rng, (hh, ww), .7) * 3 + _ruis(rng, (hh, ww), (.6, 5)) * 1.8 + _ruis(rng, (hh, ww), 40) * 2.5)[..., None]
    if mk is not None:
        mk = np.pad(mk, PAD)
        lab, n = label(mk)
        mk = np.isin(lab, [i for i in range(1, n + 1) if (lab == i).sum() > 900])
        mk = mk if gat else binary_fill_holes(mk)
        d = gaussian_filter(np.where(mk, edt(mk), -edt(~mk)), 2.2)
        binnen = np.where(mk, edt(mk), -edt(~mk)) if dun else d - 1.0
        buiten = d + 10 + _ruis(rng, (hh, ww), 26) * 1.6 + _ruis(rng, (hh, ww), 2) * .35
        wit = PAPIER * 1.03
    else:
        y, x = np.mgrid[:hh, :ww]
        d = np.minimum.reduce([x - PAD, y - PAD, ww - 1 - PAD - x, hh - 1 - PAD - y]).astype(float)
        golf = (_ruis(rng, (hh, ww), 46) * 6.5 + _ruis(rng, (hh, ww), 13) * 2.8 + _ruis(rng, (hh, ww), 4) * 1.3
                + _ruis(rng, (hh, ww), 1.3) * .8)
        breed = np.clip(_ruis(rng, (hh, ww), 34) * 8 + 7, 0, 26) + _ruis(rng, (hh, ww), 3) * 1.3
        buiten = d - 8 + golf
        binnen = buiten - breed
        wit = np.array([250, 247, 240.])
    a, b = np.clip(buiten + .5, 0, 1), np.clip(binnen / 1.4 + .5, 0, 1)[..., None]
    rafel = (wit + (_ruis(rng, (hh, ww), 1.1) * 5 + _ruis(rng, (hh, ww), 3) * 4)[..., None]
             - 16 * np.clip(1 - buiten / 4, 0, 1)[..., None])
    uit = rgb * b + rafel * (1 - b)
    return Image.fromarray(np.dstack([np.clip(uit, 0, 255), a * 255]).astype("uint8"), "RGBA")


def grond(kleur: str, maat=400) -> Image.Image:
    """Papier met vezels; de randen sluiten op elkaar aan, dus de browser herhaalt het."""
    rng = np.random.default_rng(1)
    v = (maat, maat)
    r = _ruis(rng, v, .8) * 2.1 + _ruis(rng, v, (.7, 9)) * 1.3 + _ruis(rng, v, 60) * 1.2
    return Image.fromarray(np.clip(np.ones((*v, 3)) * _hex(kleur) + r[..., None], 0, 255).astype("uint8"))


# De stukken: (wat, x, y, breedte, draai), in punten op een vlak van de gegeven maat; het eerste ligt onderop.
def _p(naam, *crop, **k) -> dict:
    return dict(naam=naam, **({"crop": crop} if crop else {}), **k)


def _v(kleur, h) -> dict:
    return dict(naam=kleur, stijl="vlak", h=h)


BAK = _p("hom-kaarten", .05, .07, .95, .93)
MAN = _p("hom-man", .27, .14, .94, .93, rand="knip", zaad="m2")
LOEP = _p("hom-loep3", .2, .1, .85, .9, rand="knip", stijl="kleur")
TYP = _p("hom-type", .0, .05, .95, .97, rand="knip")
KAART = _p("kal-kaart", .0, .36, .62, .92, stijl="kleur")
BRIEF = _p("kal-brief", .02, .03, .98, .97, stijl="kleur")
DOM = _p("kal-dom", .1, .02, .72, .95, rand="knip")
GRENS = _p("kal-grens", .45, .16, .70, .95, rand="knip", stijl="kleur")
SCHIP = _p("kal-schip", .04, .06, 1, .52, rand="knip")
STREEP = _p("che-streep", 0, .05, 1, .85, stijl="kleur")
DUST = _p("che-duster", .05, .2, 1, .95)
BAL = _p("che-ballon", .12, .05, .75, .79, rand="knip")
CSI = _p("che-csiro", .08, .3, 1, .65, rand="knip")
ICC = _p("dut-icc", stijl="kleur")
FIL = _p("dut-kaart", .06, .05, .96, .97, stijl="kleur")
RAL = _p("dut-rally", 0, .22, 1, 1)
DUT = _p("dut-portret", .22, .37, .98, 1, rand="knip")
TEMPEL = _p("the-tempel", 0, 0.03, 1, 1, rand="knip")
ROEPER = _p("the-roeper", 0, 0.03, 1, 1, rand="knip")
URN = _p("the-urn", 0.02, 0.02, 1, 0.94, rand="knip")
HELM = _p("the-helm", 0.06, 0.2, 0.95, 0.93, rand="knip")
GLOBE = _p("the-globe", 0.13, 0.08, 0.87, 0.9, rand="knip")
STETH = _p("the-steth2", 0.05, 0.17, 1, 0.88, rand="knip", gat=True)
HAMER = _p("the-hamer", 0.03, 0.44, 0.89, 0.96, rand="knip")
KASSA = _p("the-kassa", 0.08, 0.05, 0.88, 0.89, rand="knip")
MUNT = _p("the-munt", 0.02, 0.02, 0.98, 0.99, rand="knip", stijl="kleur")
SEISMO = _p("the-seismo", 0.09, 0.1, 0.87, 0.89, rand="knip")
MOLEN = _p("the-molen", 0.2, 0, 0.75, 0.88, rand="knip", dun=True)
KOFFER = _p("the-koffer", 0.05, 0.17, 0.97, 0.92, rand="knip")
KANDELAAR = _p("the-kandelaar", 0.3, 0.11, 0.69, 0.92, rand="knip")
MICRO = _p("the-micro", 0.24, 0.07, 0.77, 0.98, rand="knip")
CAMERA = _p("the-camera", 0.03, 0.02, 0.94, 0.94, rand="knip")
BEKER = _p("the-beker", 0.11, 0.14, 0.87, 0.92, rand="knip", stijl="kleur", gat=True, dun=True)
# per thema: de kleur van zijn familie (`ThemaTegel.jsx`, iets lichter waar het papier erom vraagt), en het voorwerp in de
# kop en op de tegel. Een voorwerp, nooit een bewering: geen mens van nu en geen partij.
THEMAS = {
    "politics": ("#7a89c2", [(TEMPEL, 103, 85, 454, -2), (ROEPER, 454, 66, 272, 3)], [(TEMPEL, 66, 45, 247, -2), (ROEPER, 274, 28, 164, 3)]),
    "elections": ("#7a89c2", [(URN, 221, 28, 297, -3)], [(URN, 149, 16, 166, -3)]),
    "war": ("#2b2b63", [(HELM, 210, 39, 320, 3)], [(HELM, 141, 20, 183, 3)]),
    "world": ("#7a89c2", [(GLOBE, 246, 20, 249, -2)], [(GLOBE, 163, 14, 137, -2)]),
    "health": ("#3f9f7b", [(STETH, 120, 72, 500, 2)], [(STETH, 87, 39, 290, 2)]),
    "crime": ("#2b2b63", [(HAMER, 100, 105, 540, -3)], [(HAMER, 77, 57, 310, -3)]),
    "economy": ("#6b6a35", [(KASSA, 164, 25, 352, 2), (MUNT, 495, 188, 210, 8)], [(KASSA, 97, 16, 198, 2), (MUNT, 293, 93, 118, 8)]),
    "disasters": ("#2b2b63", [(SEISMO, 217, 22, 307, -2)], [(SEISMO, 146, 14, 171, -2)]),
    "climate": ("#6b6a35", [(MOLEN, 276, 12, 187, 3)], [(MOLEN, 180, 8, 105, 3)]),
    "migration": ("#2f6f80", [(KOFFER, 110, 46, 520, -3)], [(KOFFER, 82, 24, 300, -3)]),
    "society": ("#2f6f80", [(KANDELAAR, 271, 16, 198, 4)], [(KANDELAAR, 178, 12, 109, 4)]),
    "science": ("#3f9f7b", [(MICRO, 274, 16, 193, -3)], [(MICRO, 179, 12, 106, -3)]),
    "people": ("#2f6f80", [(CAMERA, 160, 14, 278, -3), (BEKER, 450, 130, 240, 4)], [(CAMERA, 100, 10, 156, -3), (BEKER, 270, 66, 136, 4)]),
}
OMKEREN = {"kal-kaart", "kal-brief", "dut-kaart", "dos-indie", "dos-bengalen", "dos-kasjmir", "dos-perzie", "dos-europa",
           "dos-middellandse", "dos-kozak", "dos-oekraine", "dos-palestina"}         # oude kaarten en brieven, nooit een mens, gebouw of ding

# per plek: de grond (licht, donker) en de collages: `kop` is doorzichtig en staat naast de tekst, `kaart` heeft zijn grond
PLEKKEN = {
    "start": dict(grond=("#e4ddcf", "#211f1c"), schaal=1.3, kop=((700, 600), [
        (BAK, 22, 18, 790, 2), (_v(ORANJE, 300), 380, 340, 400, -5), (MAN, 20, 92, 520, -2), (TYP, 408, 356, 320, 4),
        (LOEP, 486, 44, 140, 24)])),
    "dossier:kaliningrad-blokkade": dict(grond=("#e4ddcf", "#211f1c"), kop=((760, 420), [
        (KAART, 60, 8, 740, -2), (BRIEF, 480, -60, 330, 6), (_v(ORANJE, 170), 400, 232, 420, -5), (DOM, 236, 20, 240, 2),
        (SCHIP, 440, 228, 400, 2), (GRENS, 100, 60, 92, -6)]), kaart=((560, 487), [
        (KAART, -17, 11, 460, -4), (_v(ORANJE, 170), 190, 290, 330, -6), (DOM, 206, 26, 232, 3), (SCHIP, 170, 330, 360, -2),
        (GRENS, 92, 70, 92, -7)])),
    "dossier:chemtrails": dict(grond=("#dbe2e2", "#182024"), kop=((760, 420), [
        (STREEP, 110, 6, 720, 2), (_v(ORANJE, 150), 470, 262, 330, 5), (DUST, 30, 226, 360, -4), (CSI, 260, 196, 500, -4),
        (BAL, 60, 16, 300, -2)]), kaart=((560, 487), [
        (STREEP, 34, 6, 549, 3), (_v(ORANJE, 146), 246, 314, 291, 5), (DUST, -11, 269, 347, -5), (CSI, 101, 224, 448, -5),
        (BAL, 17, 17, 291, -2)])),
    "dossier:duterte-icc": dict(grond=("#e6dfd1", "#211e1b"), kop=((760, 420), [
        (ICC, 150, 8, 680, 2), (FIL, 40, 14, 250, -5), (_v(ORANJE, 190), 490, 214, 320, 5), (RAL, 70, 244, 400, -2),
        (DUT, 296, 70, 380, 0)]), kaart=((560, 487), [
        (ICC, 67, 6, 504, 3), (FIL, -11, 17, 241, -6), (_v(ORANJE, 185), 314, 241, 224, 6), (RAL, 0, 314, 448, -3),
        (DUT, 162, 106, 347, 0)])),
}
for _t, (_kleur, _kop, _tegel) in THEMAS.items():
    _d = 3 if len(_t) % 2 else -3
    PLEKKEN[f"thema:{_t}"] = dict(
        grond=("#e4ddcf", "#211f1c"),
        kop=((760, 420), [(_v(_kleur, 290), 70, 62, 600, _d), (_v(ORANJE, 120), 452, 286, 360, -_d * 2), *_kop]),
        kaart=((464, 240), [(_v(_kleur, 150), 46, 44, 370, _d), *_tegel]))

# De overige dossiers: per dossier de grond en de stukken op de kop (760 bij 420). De kaart (560 bij 487) volgt daaruit
# (`_kaart_uit`): dezelfde stukken om hetzelfde midden, iets kleiner. Het onderwerp, nooit de bewering.
PAGINA = ("#fafafa", "#111111")      # --grond in site.css
ZAND, MIST, KLEI = ("#e4ddcf", "#211f1c"), ("#dbe2e2", "#182024"), ("#e6dfd1", "#211e1b")
BLAUW, PAARS, GROEN, MOS, ZEE = "#7a89c2", "#2b2b63", "#3f9f7b", "#6b6a35", "#2f6f80"
INDIE = _p("dos-indie", .02, .04, .72, .74, stijl="kleur")
BENGALEN = _p("dos-bengalen", .05, .05, .95, .95, stijl="kleur")
PUNJAB = _p("dos-kasjmir", .02, .04, .78, .7, stijl="kleur")
PERZIE = _p("dos-perzie", .12, .12, .92, .86, stijl="kleur")
EUROPA = _p("dos-europa", .03, .04, .97, .96, stijl="kleur")
ZEEKAART = _p("dos-middellandse", .01, .04, .99, .98, stijl="kleur")
KOZAK = _p("dos-kozak", .01, .01, .99, .98, stijl="kleur")
VOLHYNIE = _p("dos-oekraine", .03, .05, .97, .95, stijl="kleur")
PALESTINA = _p("dos-palestina", .05, .03, .95, .72, stijl="kleur")
MAIDAN = _p("dos-maidan", 0, .2, 1, 1)
KNIP = dict(rand="knip")
MICRO2 = _p("dos-micro2", .25, .08, .69, .925, rand="knip", stijl="kleur")
DOSSIERS = {
    "air-india-ahmedabad": (MIST, [(INDIE, 110, -20, 660, 2), (_v(ORANJE, 130), 400, 262, 380, 4),
        (_p("dos-vliegtuig", .08, .11, .78, .6, stijl="kleur", **KNIP), 60, 110, 640, -6)]),
    "biolabs-oekraine": (ZAND, [(VOLHYNIE, 80, 4, 690, -2), (_v(GROEN, 190), 410, 214, 370, 5),
        (_p("dos-kolf", .14, .08, .81, .94, stijl="kleur", **KNIP), 452, 46, 178, 5), (MICRO2, 262, 24, 134, -4)]),
    "boerenprotest-india": (KLEI, [(PUNJAB, 150, -30, 610, 3), (_v(MOS, 170), 380, 236, 400, -4),
        (_p("dos-tractor", .12, .12, 1, .95, stijl="kleur", **KNIP), 110, 78, 500, -2)]),
    "epstein-stukken": (KLEI, [(_p("dos-hof", 0, .07, 1, 1, **KNIP), 130, -10, 620, 0), (_v(ORANJE, 160), 60, 258, 380, -5),
        (_p("dos-lade", .14, .18, .9, 1, stijl="kleur", **KNIP), 110, 160, 370, 3)]),
    "gates-vaccins-chips": (MIST, [(_v(BLAUW, 320), 150, 50, 560, -3), (_v(ORANJE, 110), 440, 296, 340, 4),
        (_p("dos-gates", .08, .04, .9, 1, **KNIP), 110, 46, 430, 0),
        (_p("dos-flesje", .22, .15, .59, .715, stijl="kleur", **KNIP), 572, 96, 140, 8)]),
    "gaza-oorlog": (ZAND, [(PALESTINA, 330, -40, 430, 4), (_v(ORANJE, 130), 30, 282, 400, -4),
        (_p("dos-moskee", 0, .02, 1, .84, **KNIP), 70, 70, 560, -1)]),
    "great-reset-wef": (MIST, [(_p("dos-davos", .01, .01, .99, .93, stijl="kleur"), 90, -6, 680, 2), (_v(ORANJE, 130), 40, 282, 380, -5),
        (_p("dos-wef", .02, .02, 1, .98, stijl="kleur"), 170, 66, 430, -4)]),
    "herkomst-coronavirus": (MIST, [(_p("dos-wuhan", 0, .2, 1, 1, stijl="kleur"), 70, -10, 700, -2), (_v(ORANJE, 150), 420, 250, 360, 5),
        (_p("dos-virus", .03, 0, .955, .975, stijl="kleur", **KNIP), 290, 70, 300, 0)]),
    "hindoes-bangladesh": (ZAND, [(BENGALEN, 100, -24, 680, 3), (_v(MOS, 140), 40, 270, 400, -4),
        (_p("dos-kantajew", .01, .05, .975, .94, stijl="kleur", **KNIP), 190, 70, 440, 0)]),
    "imane-khelif": (KLEI, [(_v(BLAUW, 300), 200, 50, 540, 3), (_p("dos-eiffel", .09, .07, .92, .925, dun=True, **KNIP), 440, -10, 306, 2),
        (_v(ORANJE, 120), 60, 290, 380, -4), (_p("dos-handschoen", 0, 0, 1, 1, stijl="kleur", **KNIP), 90, 120, 430, -5)]),
    "iran-oorlog": (ZAND, [(PERZIE, 110, -30, 640, -3), (_v(ORANJE, 120), 400, 290, 380, 4),
        (_p("dos-azadi", .1, .17, .92, .93, **KNIP), 110, 84, 540, 0)]),
    "kennedy-vaccins": (MIST, [(_p("dos-hhs", .02, .04, .99, .92, **KNIP), 70, 4, 560, -2), (_v(ORANJE, 170), 400, 240, 380, 5),
        (_p("dos-kennedy", 0, .06, 1, 1, stijl="kleur", **KNIP), 420, 52, 300, 0)]),
    "migranten-zondebok": (KLEI, [(EUROPA, 190, -50, 570, 4), (_v(ORANJE, 140), 30, 276, 400, -5),
        (_p("hom-pers", .19, .21, .81, .85, stijl="kleur"), 60, 70, 480, -3)]),
    "migratie-europa": (MIST, [(ZEEKAART, 60, 0, 710, -2), (_v(ZEE, 150), 400, 254, 380, 5),
        (_p("dos-ring", .2, .05, .81, .815, stijl="kleur", gat=True, **KNIP), 300, 66, 310, 6)]),
    "navo-uitbreiding": (KLEI, [(EUROPA, 260, -60, 560, 4), (_v(ORANJE, 130), 30, 290, 400, -5),
        (_p("dos-navo", .52, .3, .93, .99, stijl="kleur"), 470, 70, 280, 4), (_p("dos-gorbatsjov", .0, .04, 1, .96, stijl="kleur"), 60, 84, 490, -3)]),
    "nazi-oekraine": (ZAND, [(KOZAK, 80, -30, 690, 2), (_v(ORANJE, 130), 60, 280, 380, -4),
        (_p("dos-sofia", .03, 0, .925, .89, stijl="kleur", **KNIP), 110, 70, 500, 0)]),
    "oorlog-oekraine-2025-2026": (KLEI, [(MAIDAN, 60, -10, 720, -2), (_v(ORANJE, 150), 380, 256, 390, 5),
        (_p("dos-egel", .24, .23, .745, 1, stijl="kleur", **KNIP), 230, 40, 390, 0)]),
    "operation-sindoor": (MIST, [(_p("dos-dalmeer", 0, .04, 1, .86, stijl="kleur"), 70, -6, 700, 2), (_v(ORANJE, 120), 30, 296, 360, -4),
        (PUNJAB, 70, 120, 330, -5)]),
    "ram-mandir": (ZAND, [(INDIE, 150, -60, 600, 3), (_v(ORANJE, 170), 40, 236, 420, -4),
        (_p("dos-ram", .18, .26, 1, .86, stijl="kleur", **KNIP), 80, 108, 600, -1)]),
    "turbokanker": (MIST, [(_p("dos-cel", .01, .01, .99, .99, stijl="kleur"), 130, -30, 610, 3), (_v(GROEN, 150), 60, 250, 400, -5),
        (MICRO2, 270, 18, 142, 3)]),
    "verkiezing-vs-2020": (KLEI, [(_p("dos-capitool", 0, .03, 1, 1, **KNIP), 110, 14, 410, 0), (_v(ORANJE, 160), 420, 250, 350, 5),
        (_p("dos-stemmachine", .11, .065, .885, .95, stijl="kleur", **KNIP), 476, 32, 236, 3)]),
    "zelensky-luxury": (ZAND, [(MAIDAN, 60, 0, 700, 2), (_v(BLAUW, 180), 60, 226, 380, -5),
        (_p("dos-zelensky", 0, .035, 1, 1, stijl="kleur", **KNIP), 270, 40, 310, 0)]),
}

for _s, (_grond, _stukken) in DOSSIERS.items():
    PLEKKEN[f"dossier:{_s}"] = dict(grond=_grond, kop=((760, 420), _stukken))


def _hoogte(wat: dict, w: float) -> float:
    if "h" in wat:
        return wat["h"]
    with Image.open(next((BRON / "fotos").glob(f"{wat['naam']}.*"))) as im:
        x0, y0, x1, y1 = wat.get("crop", (0, 0, 1, 1))
        return w * (y1 - y0) * im.height / ((x1 - x0) * im.width)


def _kaart_uit(kop, maat=(560, 487), deel=.84) -> tuple:
    (W, H), stukken = kop
    uit = []
    for wat, x, y, w, draai in stukken:
        h, b = _hoogte(wat, w), round(w * deel)
        wat = {**wat, "h": round(wat["h"] * deel)} if "h" in wat else wat
        # wie of wat op de kop van onderen afloopt, staat op de kaart ook op de rand
        boven = maat[1] + 3 - h * deel if wat.get("rand") == "knip" and y + h >= H else (y + h / 2) / H * maat[1] - h * deel / 2
        uit.append((wat, round((x + w / 2) / W * maat[0] - b / 2), round(boven), b, draai))
    return maat, uit


def naam_van(plek: str) -> str:
    """De naam in de bestanden en klassen: start, de sleutel van een dossier, of thema-<sleutel>."""
    soort, _, sleutel = plek.rpartition(":")
    return f"thema-{sleutel}" if soort == "thema" else sleutel


def fotos_van(plek: str) -> set[str]:
    """De foto's in de collages van een plek; elk hoort in `content/fotos.json` te staan."""
    return {s[0]["naam"] for wat in ("kop", "kaart") if wat in PLEKKEN[plek] for s in PLEKKEN[plek][wat][1]
            if not s[0]["naam"].startswith("#")}


def collage(maat, stukken, donker=False, gespiegeld=False, schaal=SCHAAL) -> Image.Image:
    """Legt de stukken op een doorzichtig vlak. `gespiegeld` spiegelt de plekken voor talen van rechts naar links, nooit de
    foto's zelf: een krantenkop blijft leesbaar."""
    W, H = (round(m * schaal) for m in maat)
    vlak = Image.new("RGBA", (W, H))
    for wat, x, y, w, draai in stukken:
        a = dict(wat)
        om = donker and a["naam"] in OMKEREN
        if om:
            a["stijl"] = "nacht"
        if "h" in a:
            a["h"] = round(a["h"] * schaal)
        p = stuk(w=round(w * schaal), cel=5.4 if w < 300 else 6.4, **a)
        if donker and not om and not a["naam"].startswith("#"):
            zonder = ImageEnhance.Brightness(p.convert("RGB")).enhance(DIM)
            zonder.putalpha(p.getchannel("A"))
            p = zonder
        if gespiegeld:
            x, draai = maat[0] - x - w, -draai
        mx = x * schaal - PAD + p.width / 2
        my = y * schaal - PAD + p.height / 2
        p = p.rotate(-draai, Image.BICUBIC, expand=True)
        px, py = round(mx - p.width / 2), round(my - p.height / 2)
        # twee schaduwen: een smalle tegen het papier en een zachte eronder
        alfa = np.zeros((H + 80, W + 80), float)
        laag = Image.new("L", (W + 80, H + 80))
        laag.paste(p.getchannel("A"), (px + 40, py + 40))
        alfa = np.asarray(laag, float) / 255
        sch = 1 - (1 - .30 * np.roll(gaussian_filter(alfa, 1.2 * schaal), (round(schaal), 0), (0, 1))) * (
            1 - .28 * np.roll(gaussian_filter(alfa, 5 * schaal), (round(7 * schaal), round(2.5 * schaal)), (0, 1)))
        s = np.zeros((H, W, 4), "uint8")
        s[..., 3] = np.clip(sch[40:-40, 40:-40] * 255, 0, 255)
        vlak = Image.alpha_composite(vlak, Image.fromarray(s, "RGBA"))
        boven = Image.new("RGBA", (W, H))
        boven.paste(p, (px, py))
        vlak = Image.alpha_composite(vlak, boven)
    return vlak


def op_papier(beeld: Image.Image, kleur: str) -> Image.Image:
    t = grond(kleur)
    uit = Image.new("RGB", beeld.size)
    for x in range(0, beeld.width, t.width):
        for y in range(0, beeld.height, t.height):
            uit.paste(t, (x, y))
    uit.paste(beeld, (0, 0), beeld)
    return uit


def deelband(plek: str) -> Image.Image:
    """De band boven een deelplaatje: het papier van de plek met een gescheurde onderrand op wit, en de collage rechts. Altijd
    de lichte stand: een plaatje in een bericht kent geen donkere."""
    d, (breed, hoog), beeld_b = PLEKKEN[plek], DEELBAND, DEEL_COLLAGE
    vel = op_papier(Image.new("RGBA", (breed, hoog)), d["grond"][0]).convert("RGBA")
    maat, stukken = d["kop"]
    c = collage(maat, stukken, schaal=beeld_b / maat[0])
    boven = round((c.height - hoog) * UITSNEDE.get(plek, .42))
    vel.alpha_composite(c.crop((0, boven, c.width, boven + hoog)), (breed - beeld_b, 0))
    rng = np.random.default_rng(zlib.crc32(plek.encode()))
    y = np.mgrid[:hoog, :breed][0]
    golf = (_ruis(rng, (hoog, breed), 46) * 2.5 + _ruis(rng, (hoog, breed), 13) * 1.6 + _ruis(rng, (hoog, breed), 3) * .9)
    buiten = hoog - 9 - y + golf
    binnen = np.clip((buiten - 5 - np.abs(_ruis(rng, (hoog, breed), 30)) * 3) / 1.4 + .5, 0, 1)[..., None]
    rafel = np.array([250, 247, 240.]) + (_ruis(rng, (hoog, breed), 1.1) * 5)[..., None] - 22 * np.clip(1 - buiten / 4, 0, 1)[..., None]
    dek = np.clip(buiten + .5, 0, 1)[..., None]
    uit = (np.asarray(vel.convert("RGB"), float) * binnen + rafel * (1 - binnen)) * dek + 255 * (1 - dek)
    return Image.fromarray(np.clip(uit, 0, 255).astype("uint8"))


def plekken() -> dict:
    """Alle plekken met hun kaart erbij; die van `DOSSIERS` heeft de foto's nodig voor haar maten, dus pas bij het maken."""
    return {**PLEKKEN, **{p: {**PLEKKEN[p], "kaart": _kaart_uit(PLEKKEN[p]["kop"])} for p in (f"dossier:{s}" for s in DOSSIERS)}}


def scheurrand(kleur: str, onder: bool, maat=(1600, 28), dik=1.0, vlak=False) -> Image.Image:
    """Een strook papier met één gescheurde rand, doorzichtig erbuiten; `onder` zet de scheur onderaan. De uiteinden sluiten op
    elkaar aan, dus de browser herhaalt haar naast elkaar (de voet, de strook onder de kop en de onderkant van een kop).
    `vlak` is papier zonder vezels: de grond van de pagina zelf."""
    (w, h), rng = maat, np.random.default_rng(7 + onder)
    lijn = np.zeros(w)
    for s, sterk in ((60, 3.4), (16, 1.9), (4, 1.0), (1.2, .6)):
        r = gaussian_filter(rng.standard_normal(w), s, mode="wrap")
        lijn += r / r.std() * sterk * dik
    breed = gaussian_filter(rng.standard_normal(w), 22, mode="wrap")
    breed = np.clip(3.5 + breed / breed.std() * 3, 1, 12) * dik
    diep = np.mgrid[:h, :w][0] - (h * .42 + lijn)
    papier = np.resize(np.asarray(grond(kleur), float), (400, w, 3))[:h] if w % 400 == 0 and not vlak else np.ones((h, w, 3)) * _hex(kleur)
    binnen = np.clip((diep - breed) / 1.2 + .5, 0, 1)[..., None]
    rafel = np.array([250, 247, 240.]) * (.62 if sum(_hex(kleur)) < 300 else 1) + (rng.standard_normal((h, w)) * 3)[..., None]
    uit = np.dstack([np.clip(papier * binnen + rafel * (1 - binnen), 0, 255), np.clip(diep + .5, 0, 1) * 255]).astype("uint8")
    return Image.fromarray(uit[::-1] if onder else uit, "RGBA")


def _bewaar(im: Image.Image, naam: str, kwaliteit=74) -> str:
    pad = UIT / f"{naam}.webp"
    im.save(pad, quality=kwaliteit, alpha_quality=70, method=6)
    return f"/static/knipsels/{naam}.webp?v={hashlib.sha256(pad.read_bytes()).hexdigest()[:8]}"


def _regels(selector: str, licht: dict, donker: dict) -> str:
    def z(d):
        return "; ".join(f"{k}: {v}" for k, v in d.items())
    return (f"{selector} {{ {z(licht)}; }}\n"
            f"@media (prefers-color-scheme: dark) {{ :root:not([data-weergave=\"licht\"]) {selector} {{ {z(donker)}; }} }}\n"
            f":root[data-weergave=\"donker\"] {selector} {{ {z(donker)}; }}\n")


def _randen(gronden: dict[str, str]) -> list[str]:
    """De gescheurde randen van de site: de voet, de strook onder de kop, en de onderkant van een kop met collage, waar de grond van
    de pagina met haar scheur over het papier en de collage ligt (PO 2026-12-15: "full bleed ... ook een gerafelde rand")."""
    css, stand = [], ("licht", "donker")
    for selector, naam, onder, maat, dik in ((":is(.fz .voet-b, .fz .knipselbeeld)", "rand-voet", False, (1600, 28), 1.0),
                                             (".fz .strook", "rand-kop", True, (1600, 16), .5)):
        css.append(_regels(selector, *({"--papier": f"{kleur} url({gronden[kleur]})",
                                        "--rand": f"url({_bewaar(scheurrand(kleur, onder, maat, dik), f'{naam}-{s}', 80)})"}
                                       for kleur, s in zip(ZAND, stand))))
    css.append(_regels(".fz .knipselkop", *({"--rand": f"url({_bewaar(scheurrand(kleur, False, (2800, 72), 1.9, vlak=True), f'rand-onder-{s}', 80)})"}
                                      for kleur, s in zip(PAGINA, stand))))
    return css


def maken() -> None:
    UIT.mkdir(parents=True, exist_ok=True)
    css = ["/* Geschreven door `python -m doublecheck.knipsels maken` (PLAN #34.2ck); niet met de hand wijzigen. De browser haalt\n"
           "   alleen het beeld van zijn eigen stand en schrijfrichting op. */\n"]
    gronden: dict[str, str] = {}
    for plek, d in plekken().items():
        sleutel = naam_van(plek)
        for kleur in d["grond"]:
            gronden.setdefault(kleur, _bewaar(grond(kleur), f"papier-{kleur[1:]}", 92))
        beelden = {}
        for donker in (False, True):
            stand = "donker" if donker else "licht"
            for rtl in (False, True):
                beelden[stand, rtl] = _bewaar(collage(*d["kop"], donker=donker, gespiegeld=rtl, schaal=d.get("schaal", SCHAAL)), f"{sleutel}-kop-{stand}{'-rtl' if rtl else ''}")
            if "kaart" in d:
                beelden[stand, "kaart"] = _bewaar(op_papier(collage(*d["kaart"], donker=donker, schaal=1.0 if d["kaart"][0][0] > 500 else 1.3), d["grond"][donker]),
                                                  f"{sleutel}-kaart-{stand}")
        kl = f".fz .knipsel-{sleutel}"
        css.append(_regels(kl, {"--papier": f"{d['grond'][0]} url({gronden[d['grond'][0]]})", "--collage": f"url({beelden['licht', False]})"},
                           {"--papier": f"{d['grond'][1]} url({gronden[d['grond'][1]]})", "--collage": f"url({beelden['donker', False]})"}))
        css.append(_regels(f"{kl}:dir(rtl)", {"--collage": f"url({beelden['licht', True]})"}, {"--collage": f"url({beelden['donker', True]})"}))
        if "kaart" in d:
            css.append(_regels(f".fz .knipselkaart-{sleutel}", {"--beeld": f"url({beelden['licht', 'kaart']})"},
                               {"--beeld": f"url({beelden['donker', 'kaart']})"}))
        (UIT / "deel").mkdir(exist_ok=True)
        deelband(plek).save(UIT / "deel" / f"{sleutel}.jpg", quality=90, subsampling=0, optimize=True)
        print(plek)
    css += _randen(gronden)
    CSS.write_text("".join(css), encoding="utf-8")
    LIJST.write_text(json.dumps({"toelichting": "Welke plekken een collage hebben; geschreven door python -m doublecheck.knipsels maken. De foto's en "
                                                "hun licenties staan in content/fotos.json.", "plekken": list(PLEKKEN)}, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    for p in sorted(UIT.glob("*.webp")):
        print(f"{p.name} {p.stat().st_size // 1024} KB")


if __name__ == "__main__":
    if sys.argv[1:] != ["maken"]:
        raise SystemExit(__doc__)
    maken()
