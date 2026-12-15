// De tekening van het deelplaatje (B80, PLAN #34.2bo stap 5), gelijk aan `factiz_site/deelbeeld.py`: dezelfde maten, kleuren
// en volgorde. Alles wordt één SVG (de band met de collage, het label, de tekst als paden en het
// woordmerk); resvg maakt er pixels van en jpeg-js een JPEG. Vlakken die Pillow zonder zachte rand tekent (het label)
// krijgen hier `crispEdges`.
import { Resvg } from '@resvg/resvg-wasm';
import encode from 'jpeg-js/lib/encoder.js';
import type { Zetter } from './deelbeeld-tekst.ts';

export const BREED = 1200;
export const HOOG = 630;
const BAND = 228;                 // de hoogte van de band met de collage
const MARGE = 64;                 // de rand rond de tekst
const MAX_REGELS = 3;             // de bewering: hoogstens zoveel regels
const GROOTTES = [52, 46, 40];    // zo groot als past
const ZIN_GROOTTE = 24;
const LABEL_GROOTTE = 26;
const STEMPEL_HOOGTE = 52;
const INKT = '#171717';
const ZACHT = '#5f6461';
const KWALITEIT = 86;             // zoals `deelbeeld._jpeg`
// resvg vraagt alleen een beeld met een webadres van buiten (`resolveImage`); dit adres bestaat niet en wordt nooit gehaald
const BEELD = 'https://deelbeeld.invalid/';

// de kleuren van het label zoals op de site (`deelbeeld.LABELKLEUREN`)
type Kleuren = { inkt: string; vlak: string; rand: string; stip: string };
const LABELKLEUREN: Record<string, Kleuren> = {
  onwaar: { inkt: '#7a3600', vlak: '#fbe0c2', rand: '#eeb27a', stip: '#c45f0a' },
  misleidend: { inkt: '#5c5000', vlak: '#fbf7dc', rand: '#e5d98f', stip: '#a38900' },
  deels: { inkt: '#5f5240', vlak: '#f3eee5', rand: '#ddd1bd', stip: '#9c8763' },
  waar: { inkt: '#1d4a8c', vlak: '#e8f0fc', rand: '#bdd1f1', stip: '#3a6fc6' },
  omstreden: { inkt: '#573a8e', vlak: '#f1ecfa', rand: '#d6caef', stip: '#7b58c2' },
  satire: { inkt: '#86306a', vlak: '#fbedf6', rand: '#edc6df', stip: '#b4468c' },
  onbewezen: { inkt: '#474d5c', vlak: '#f0f1f4', rand: '#d1d5dd', stip: '#868d9e' },
};
const GEEN_LABEL: Kleuren = { inkt: '#171717', vlak: '#ffffff', rand: '#d9dbd9', stip: '#8b908d' };
const KLASSE_KLEUR: Record<string, string> = {
  onwaar: 'onwaar', 'onwaar-of-misleidend': 'onwaar', misleidend: 'misleidend', 'deels-waar': 'deels', waar: 'waar',
  omstreden: 'omstreden', satire: 'satire', onbewezen: 'onbewezen',
};

// Wat een tekening nodig heeft naast de tekst: de band als JPEG en het woordmerk als PNG, uit de voorraad.
export type Beelden = { band: (naam: string) => Promise<Uint8Array>; merk: Uint8Array; merkMaat: [number, number] };

const g = (n: number) => String(Math.round(n * 1000) / 1000);
// Python rondt een half af naar het even getal (`round`); Pillow rondt de hoeken van een vlak zo af
const rond = (n: number) => { const f = Math.floor(n); const d = n - f; return d > 0.5 || (d === 0.5 && f % 2 === 1) ? f + 1 : f; };

// Welke collage in de band ligt (`deelbeeld._band`, PLAN #34.2ck): die van het dossier, anders het thema, anders de start.
export function bandnaam(banden: Set<string>, thema: string | null, dossier: string | null): string {
  if (dossier && banden.has(dossier)) return dossier;
  if (thema && banden.has(`thema-${thema}`)) return `thema-${thema}`;
  return 'start';
}

// Het label zoals op de site: een pil met een stip en het woord (`_label`); Pillow rondt de hoeken af op hele pixels en
// tekent de rand van 2 binnen het vlak.
async function label(z: Zetter, x: number, y: number, tekst: string, klasse: string | null): Promise<string> {
  const k = LABELKLEUREN[KLASSE_KLEUR[klasse ?? ''] ?? ''] ?? GEEN_LABEL;
  const hoogte = 52;
  const binnen = 22;
  const stip = 12;
  const breedte = binnen * 2 + stip + 12 + (await z.breedte(tekst, LABEL_GROOTTE, 600));
  const [x0, y0, x1, y1] = [rond(x), rond(y), rond(x + breedte), rond(y + hoogte)];
  const [w, h] = [x1 - x0 + 1, y1 - y0 + 1];
  const tekstpad = await z.schrijf(x + binnen + stip + 12, y + hoogte / 2, tekst, LABEL_GROOTTE, 600, 'lm');
  return `<rect x="${x0}" y="${y0}" width="${w}" height="${h}" rx="${g(h / 2)}" fill="${k.rand}" shape-rendering="crispEdges"/>`
    + `<rect x="${x0 + 2}" y="${y0 + 2}" width="${w - 4}" height="${h - 4}" rx="${g(h / 2 - 2)}" fill="${k.vlak}" `
    + 'shape-rendering="crispEdges"/>'
    + `<circle cx="${g(rond(x + binnen) + 6.5)}" cy="${g(rond(y + (hoogte - stip) / 2) + 6.5)}" r="6.5" fill="${k.stip}" `
    + 'shape-rendering="crispEdges"/>'
    + `<path d="${tekstpad}" fill="${k.inkt}"/>`;
}

const tekst = (d: string, kleur: string) => (d ? `<path d="${d}" fill="${kleur}"/>` : '');

// Het oordeel als stempel (`deelbeeld._stempel`, PLAN #34.2cc): het woord in hoofdletters in een dubbel kader, zonder vlak,
// rechtop. Pillow tekent een rand van 3 en 2 binnen het vak; hier dezelfde vakken als lijnen in het midden van die rand.
async function stempel(z: Zetter, x: number, y: number, woord: string, klasse: string | null): Promise<[string, number]> {
  const k = LABELKLEUREN[KLASSE_KLEUR[klasse ?? ''] ?? ''] ?? GEEN_LABEL;
  const binnen = 20;
  const hoofd = woord.toUpperCase();
  const breedte = Math.round(binnen * 2 + (await z.breedte(hoofd, LABEL_GROOTTE, 700)));
  const [x0, y0] = [Math.round(x), Math.round(y)];
  const pad = await z.schrijf(x0 + binnen, y0 + STEMPEL_HOOGTE / 2, hoofd, LABEL_GROOTTE, 700, 'lm');
  const svg = `<rect x="${x0 + 1.5}" y="${y0 + 1.5}" width="${breedte - 2}" height="${STEMPEL_HOOGTE - 2}" fill="none" `
    + `stroke="${k.stip}" stroke-width="3" shape-rendering="crispEdges"/>`
    + `<rect x="${x0 + 7}" y="${y0 + 7}" width="${breedte - 13}" height="${STEMPEL_HOOGTE - 13}" fill="none" `
    + `stroke="${k.stip}" stroke-width="2" shape-rendering="crispEdges"/>`
    + `<path d="${pad}" fill="${k.inkt}"/>`;
  return [svg, breedte];
}

// Het wit met de band erboven en het woordmerk rechtsonder, en daarop wat `inhoud` tekent; als JPEG.
async function plaatje(b: Beelden, bandNaam: string, inhoud: string): Promise<Uint8Array> {
  const [mw, mh] = b.merkMaat;
  const svg = `<svg xmlns="http://www.w3.org/2000/svg" width="${BREED}" height="${HOOG}" viewBox="0 0 ${BREED} ${HOOG}">`
    + `<rect width="${BREED}" height="${HOOG}" fill="#fff"/>`
    + `<image href="${BEELD}band" x="0" y="0" width="${BREED}" height="${BAND}" image-rendering="optimizeSpeed"/>`
    + `<image href="${BEELD}merk" x="${BREED - MARGE - mw}" y="${HOOG - 52 - mh}" width="${mw}" height="${mh}" image-rendering="optimizeSpeed"/>`
    + `${inhoud}</svg>`;
  const r = new Resvg(svg, { font: { loadSystemFonts: false } });
  try {
    r.resolveImage(`${BEELD}band`, await b.band(bandNaam));
    r.resolveImage(`${BEELD}merk`, b.merk);
    const beeld = r.render();
    try {
      const pixels = beeld.pixels;
      const jpeg = encode({ data: pixels, width: beeld.width, height: beeld.height }, KWALITEIT).data as Uint8Array;
      return new Uint8Array(jpeg.buffer, jpeg.byteOffset, jpeg.byteLength);
    } finally {
      beeld.free();
    }
  } finally {
    r.free();
  }
}

// Het plaatje van een factcheck, 1200 bij 630 (`deelbeeld.teken`). `bewering` is leeg als geen lettertype haar kan tonen.
export async function teken(z: Zetter, b: Beelden, g_: { bewering: string; label: string; klasse: string | null; zin: string;
  thema: string | null; volgens?: string[] }): Promise<Uint8Array> {
  const [mw] = b.merkMaat;
  const delen: string[] = [];
  // van onder naar boven: de zin, het label, en de bewering in wat er overblijft; zonder bewering staan het label en de
  // zin midden in het vlak
  let zinY = HOOG - 52 - ZIN_GROOTTE * 1.2;
  if (!g_.bewering) zinY = BAND + (HOOG - BAND - (52 + 18 + ZIN_GROOTTE * 1.2)) / 2 + 52 + 18;
  const [zinRegels] = await z.regels(g_.zin, ZIN_GROOTTE, BREED - 2 * MARGE - mw - 32, 1, 400);
  if (zinRegels.length) delen.push(tekst(await z.schrijf(MARGE, zinY, zinRegels[0], ZIN_GROOTTE, 400), ZACHT));
  const labelY = zinY - 18 - 52;
  // het stempel met klein wie het zegt ernaast (PLAN #34.2cc, DESIGN §4y)
  const [stempelSvg, stempelBreed] = await stempel(z, MARGE, labelY, g_.label, g_.klasse);
  delen.push(stempelSvg);
  // de vormen van lang naar kort: de eerste die heel past, anders de kortste afgekapt (`deelbeeld.teken`)
  if (g_.volgens?.length) {
    let volgensRegels: string[] = [];
    for (const vorm of g_.volgens) {
      const [r, afgekapt] = await z.regels(vorm, ZIN_GROOTTE, BREED - MARGE - (MARGE + stempelBreed + 18), 1, 500);
      volgensRegels = r;
      if (!afgekapt) break;
    }
    if (volgensRegels.length) {
      delen.push(tekst(await z.schrijf(MARGE + stempelBreed + 18, labelY + STEMPEL_HOOGTE / 2, volgensRegels[0], ZIN_GROOTTE, 500, 'lm'), ZACHT));
    }
  }
  if (g_.bewering) {
    const boven = BAND + 36;
    const onder = labelY - 28;
    let regels: string[] = [];
    let grootte = GROOTTES[0];
    for (grootte of GROOTTES) {
      const [r, afgekapt] = await z.regels(g_.bewering, grootte, BREED - 2 * MARGE, MAX_REGELS);
      regels = r;
      const past = regels.length * grootte * 1.18 <= onder - boven;
      if (past && (!afgekapt || grootte === GROOTTES[GROOTTES.length - 1])) break;
    }
    while (regels.length * grootte * 1.18 > onder - boven && regels.length > 1) {
      regels = regels.slice(0, -1);
      const laatste = regels[regels.length - 1].replace(/\u2026+$/u, '');
      regels[regels.length - 1] = `${laatste.includes(' ') ? laatste.slice(0, laatste.lastIndexOf(' ')) : laatste}\u2026`;
    }
    for (const [i, regel] of regels.entries()) {
      delen.push(tekst(await z.schrijf(MARGE, boven + i * grootte * 1.18, regel, grootte, 600, 'la', BREED - MARGE), INKT));
    }
  }
  return plaatje(b, bandnaam(z.banden, g_.thema, null), delen.join(''));
}

// Het plaatje van een thema, onderdeel of dossier (`deelbeeld.teken_ingang`): de soort klein, de naam groot en het aantal
// eronder, onder de band met de collage.
export async function tekenIngang(z: Zetter, b: Beelden, g_: { kicker: string; titel: string; regel: string;
  thema: string | null; dossier: string | null }): Promise<Uint8Array> {
  const [mw] = b.merkMaat;
  const delen: string[] = [];
  const boven = BAND + 44;
  if (g_.kicker && await z.kanTonen(g_.kicker)) delen.push(tekst(await z.schrijf(MARGE, boven, g_.kicker, ZIN_GROOTTE, 600), ZACHT));
  const regelY = HOOG - 52 - ZIN_GROOTTE * 1.2;
  const ruimte = regelY - 24 - (boven + ZIN_GROOTTE * 1.2 + 14);
  if (g_.titel && await z.kanTonen(g_.titel)) {
    let regels: string[] = [];
    let grootte = 64;
    for (grootte of [64, 56, 48]) {
      const [r, afgekapt] = await z.regels(g_.titel, grootte, BREED - 2 * MARGE, 2, 700);
      regels = r;
      if (!afgekapt && regels.length * grootte * 1.12 <= ruimte) break;
    }
    for (const [i, r] of regels.entries()) {
      delen.push(tekst(await z.schrijf(MARGE, boven + ZIN_GROOTTE * 1.2 + 14 + i * grootte * 1.12, r, grootte, 700, 'la',
        BREED - MARGE), INKT));
    }
  }
  const [regelRegels] = await z.regels(g_.regel, ZIN_GROOTTE, BREED - 2 * MARGE - mw - 32, 1, 400);
  if (regelRegels.length && await z.kanTonen(regelRegels[0])) {
    delen.push(tekst(await z.schrijf(MARGE, regelY, regelRegels[0], ZIN_GROOTTE, 400), ZACHT));
  }
  return plaatje(b, bandnaam(z.banden, g_.thema, g_.dossier), delen.join(''));
}
