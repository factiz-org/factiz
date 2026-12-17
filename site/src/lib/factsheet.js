// De factsheet om in te sluiten (PLAN #24.11, SPECS E10.S7, PO 2026-12-17): wat een schrijver in zijn eigen artikel plakt.
// Gewone HTML met de opmaak in attributen, zoals een tweet van vroeger: eerst leesbare tekst in een `blockquote`, pas daarna
// een kaart. Geen script, geen kader, en niets dat van een server laadt: het logo zit in de code (B78). De kaart is altijd
// wit, want ze staat op de pagina van een ander. De kleuren zijn die van het lichte thema (site.css).

// alles uit een factcheck gaat hierdoor: een bewering zet nooit HTML in het artikel van een ander
export const veilig = (s) => String(s ?? '').replace(/[&<>"']/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' })[c]);
const adres = (u) => (/^https?:\/\//.test(u ?? '') ? veilig(u) : '');

// rand en inkt per oordeel, gelijk aan de stempels van de site (tests/test_site_factsheet.py)
export const KLEUREN = {
  onwaar: ['#c45f0a', '#7a3600'], 'onwaar-of-misleidend': ['#c45f0a', '#7a3600'], misleidend: ['#a38900', '#5c5000'],
  'deels-waar': ['#9c8763', '#5f5240'], waar: ['#3a6fc6', '#1d4a8c'], omstreden: ['#7b58c2', '#573a8e'],
  satire: ['#b4468c', '#86306a'], onbewezen: ['#868d9e', '#474d5c'],
};

// Hoofdletters en ruimte tussen de letters alleen waar het schrift ze kent: ruimte breekt het Arabische schrift uit elkaar
const GEWOON = new Set(['ar', 'fa', 'hi', 'zh', 'ja']);
// Chinees en Japans staan rechtop onder elkaar; van rechts naar links wijst de tekst al naar buiten; de rest draait een halve slag
const strook = (taal) => (['zh', 'ja'].includes(taal) ? 'text-align:start;'
  : ['ar', 'fa'].includes(taal) ? 'text-align:end;' : 'text-align:end;transform:rotate(180deg);');

const LETTER = "font-family:system-ui,-apple-system,'Segoe UI',Roboto,sans-serif;";
const ZACHT = 'font-size:13px;line-height:1.5;color:#5f6461;';
const TEKST = 'font-size:15px;line-height:1.55;color:#262626;';
const p = (html, stijl) => `<p style="margin:0;padding:0;border:0;${LETTER}${stijl}">${html}</p>`;
// een link naar Factiz telt voor een zoekmachine niet als aanbeveling (`nofollow`): dat raadt Google aan voor blokjes op andere
// sites (PO 2026-12-17: "Ja, nofollow"); een link naar een redactie blijft gewoon
const rel = (url) => (/^https:\/\/(www\.)?factiz\.org(\/|$)/.test(url ?? '') ? 'noopener nofollow' : 'noopener');
const link = (url, tekst, kleur = '#171717') => (adres(url)
  ? `<a href="${adres(url)}" rel="${rel(url)}" style="color:${kleur};text-decoration:underline;text-underline-offset:2px">${veilig(tekst)}</a>` : veilig(tekst));

// Het woordmerk als adres in de code, zo kort als het scherp blijft (één decimaal).
export function logoInCode(svg) {
  const kort = svg.replace(/\d+\.\d+/g, (g) => String(Math.round(Number(g) * 10) / 10)).replace(/\s*\n\s*/g, '').replaceAll('"', "'");
  return `data:image/svg+xml,${kort.replaceAll('%', '%25').replaceAll('#', '%23').replaceAll('<', '%3C').replaceAll('>', '%3E')}`;
}

// een tekst in een andere taal dan de kaart zegt welke, met haar schrijfrichting
const anders = (x) => (x?.lang ? ` lang="${veilig(x.lang)}" dir="${x.dir === 'rtl' ? 'rtl' : x.dir === 'ltr' ? 'ltr' : 'auto'}"` : '');

// Een oordeel met wie het gaf: het stempel schuin, en *volgens <wie>* in de woorden van de taal, met een link als die er is.
function oordeel({ woord, soort, volgens, wie, url }, taal) {
  const [rand, inkt] = KLEUREN[soort] ?? KLEUREN.onbewezen;
  const vorm = GEWOON.has(taal) ? '' : 'letter-spacing:.08em;text-transform:uppercase;';
  const naam = wie ? veilig(volgens).replace(veilig(wie), () => link(url, wie)) : link(url, volgens);
  return `<strong style="display:inline-block;border:3px double ${rand};color:${inkt};font-size:13px;line-height:1.4;${vorm}padding:1px 8px;margin:2px 8px 2px 2px;transform:rotate(-3deg)">${veilig(woord)}</strong> ${naam}`;
}

/* De hele factsheet. `teksten`: label, door (met {logo}); `kop`; `bron` (het adres op factiz.org); `oordeel`, `zin` en `lees` bij
   een eigen check; `cijfers` en `voorbeelden` bij een dossier; `kopTaal`, `woorden` (van de
   redactie zelf) en `lezen` (de links naar haar artikel) bij een factcheck van een ander; `datum` (de tekst van de vaste link) en `voet` erachter. */
export function factsheet({ taal, lang, dir, teksten, logo, kop, bron, basis, oordeel: o, zin, lees, cijfers, voorbeelden = [], datum, voet = [], kopTaal, woorden, lezen = [] }) {
  const label = GEWOON.has(taal) ? '' : 'text-transform:uppercase;letter-spacing:.16em;';
  const merk = `<a href="${adres(basis)}" rel="${rel(basis)}" style="display:inline-block;color:#171717;text-decoration:none"><img src="${veilig(logo)}" alt="Factiz" width="72" height="22" style="display:block;width:72px;height:22px;max-width:none;margin:0;padding:0;border:0;box-shadow:none;border-radius:0;font-size:14px;line-height:22px;font-weight:700;color:#171717"></a>`;
  // haalt een blog het logo weg (WordPress bij een gewone auteur), dan staat er *Factiz* in leesbare letters;
  // de tekst en het logo op hetzelfde midden (PO 2026-12-17)
  const afzender = teksten.door.split('{logo}').map((s) => veilig(s.trim())).map((s) => s && `<span>${s}</span>`);
  return [
    `<blockquote cite="${adres(bron)}" lang="${veilig(lang)}" dir="${dir}" style="quotes:none;font-style:normal;display:flex;overflow:hidden;max-width:550px;margin:24px 0;padding:0;box-sizing:border-box;background:#ffffff;border:1px solid #d9dbd9;border-radius:8px;text-align:start">`,
    p(`<strong>${veilig(teksten.label)}</strong>`, `flex:0 0 auto;box-sizing:border-box;writing-mode:vertical-rl;${strook(taal)}background:#ff5900;color:#171717;font-size:13px;line-height:20px;font-weight:700;${label}padding:18px 9px;`),
    '<div style="flex:1 1 0;min-width:0;padding:16px 20px;overflow-wrap:anywhere">',
    p(`<strong${anders(kopTaal)}>${veilig(kop)}</strong>`, 'margin:0 0 12px;font-size:19px;line-height:1.35;color:#171717;'),
    o && p(oordeel(o, taal), TEKST),
    zin && p(veilig(zin), `${TEKST}margin:10px 0 0;`),
    woorden && p(`<span${anders(woorden)}>“${veilig(woorden.tekst)}”</span>`, `${TEKST}margin:10px 0 0;`),
    ...lezen.map((l) => p(link(l.url, l.tekst), `${TEKST}margin:10px 0 0;`)),
    cijfers && p(veilig(cijfers), TEKST),
    voorbeelden.length > 0 && `<ul style="margin:12px 0 0;padding:0;list-style:none">\n${voorbeelden.map((v) => (
      `<li style="margin:0;padding:10px 0;border-top:1px solid #ebebeb;list-style:none;${LETTER}${TEKST}"><span style="display:block;margin:0 0 4px">${veilig(v.tekst)}</span> ${oordeel(v, taal)}</li>`)).join('\n')}\n</ul>`,
    lees && p(link(bron, lees), `${TEKST}margin:10px 0 0;`),
    '<div style="display:flex;flex-wrap:wrap;align-items:center;justify-content:space-between;gap:8px 16px;margin:16px 0 0;padding:12px 0 0;border-top:1px solid #ebebeb">',
    p([link(bron, datum, '#5f6461'), ...voet.filter(Boolean).map(veilig)].join(' · '), `${ZACHT}flex:1 1 200px;`),
    p([afzender[0], merk, afzender[1]].filter(Boolean).join(' '), `${ZACHT}display:flex;align-items:center;gap:8px;margin-inline-start:auto;white-space:nowrap;`),
    '</div>', '</div>', '</blockquote>',
  ].filter(Boolean).join('\n');
}

// Het merkteken van WordPress voor een blok met HTML eromheen: zonder dat maakt de editor bij het plakken een kaal citaat van de
// kaart, met een kapot logo (gemeten in WordPress, 2026-12-17). Elders is het een opmerking die niemand ziet.
export const omPlakken = (html) => `<!-- wp:html -->\n${html}\n<!-- /wp:html -->`;

// Drie beweringen van een dossier voor de factsheet: eerst wat mensen vragen, anders de nieuwste; liefst elk van een andere
// redactie, want daar gaan de links heen.
export function kiesVoorbeelden(d, n = 3) {
  const vragen = (d.vragen ?? []).map((v) => ({ nummer: v.href.split('/').filter(Boolean).at(-1), href: v.href, tekst: v.vraag, woord: v.stempel, soort: v.soort, volgens: v.volgens }));
  const rijen = d.jaren.flatMap((j) => j.regels).filter((r) => r.rij)
    .map(({ rij: r }) => ({ nummer: r.nummer, href: r.href, tekst: r.tekst, woord: r.stempel, soort: r.soort, volgens: r.volgens }));
  const uit = []; const gezien = new Set(); const wie = new Set();
  for (const anders of [true, false]) {
    for (const v of [...vragen, ...rijen]) {
      if (uit.length >= n) return uit;
      if (!v.woord || !v.volgens || gezien.has(v.nummer) || (anders && wie.has(v.volgens))) continue;
      gezien.add(v.nummer); wie.add(v.volgens); uit.push(v);
    }
  }
  return uit;
}

// Een lange tekst op een heel woord afgekapt (Chinees en Japans hebben geen spaties).
export function knip(tekst, n) {
  const s = (tekst ?? '').replace(/\s+/g, ' ').trim();
  if ([...s].length <= n) return s;
  const kort = [...s].slice(0, n).join('');
  const spatie = kort.lastIndexOf(' ');
  return `${(spatie > n * 0.6 ? kort.slice(0, spatie) : kort).replace(/[\s.,;:!?…-]+$/, '')}…`;
}

// De factsheet van een factcheck van een andere redactie (PO 2026-12-17: "Zet de knop ook bij checks van andere redacties"): haar
// oordeel, haar naam en de link naar haar artikel; Factiz geeft alleen door. Geen kaart, dus ook geen knop, waar Factiz de
// pagina afschermt (een privépersoon) of een naam weglaat, waar de vertaling nog opnieuw gemaakt wordt, en bij een eigen check
// (die heeft haar eigen kaart op haar eigen pagina). De kop is de vraag, want een onware bewering los als kop leest als nieuws;
// zonder vraag is het de bewering tussen aanhalingstekens.
export function bladVan(p, { taal, t, bron }) {
  if (p.weggelaten || p.voorlopig || p.vindbaar?.afgeschermd || !p.stempel || !p.volgens) return null;
  const artikelen = [];
  for (const k of p.checks) {
    const url = k.offline ? k.archief : k.url;
    if (adres(url) && !artikelen.some((a) => a.redactie === k.redactie)) artikelen.push({ ...k, url });
  }
  if (!artikelen.length) return null;
  const enkel = p.checks.length === 1 ? artikelen[0] : null;
  const vraag = p.kop.antwoord.kop !== t('antwoord_kop') ? p.kop.antwoord.kop : '';
  const tekst = p.vertaling?.tekst ?? p.bewering;
  const inTaal = p.vertaling?.taal ?? p.taal;
  // haar eigen zin over waarom, alleen in de taal van de kaart
  const uitleg = enkel?.uitleg && enkel.oordeel_taal === taal ? knip(enkel.uitleg, 240) : '';
  return {
    kop: vraag || `“${knip(tekst, 200).replace(/^["“”„«»']+|["“”„«»']+$/g, '')}”`,
    kopTaal: !vraag && inTaal !== taal ? { lang: inTaal, dir: p.vertaling ? 'auto' : p.richting } : undefined,
    oordeel: { woord: p.stempel, soort: p.label_klasse, volgens: p.volgens,
      ...(enkel && p.volgens.includes(enkel.redactie) ? { wie: enkel.redactie, url: enkel.url } : {}) },
    zin: p.kop.antwoord.zin, woorden: uitleg ? { tekst: uitleg } : undefined,
    lezen: artikelen.slice(0, 3).map((a) => ({ tekst: t('lees_bij', { redactie: a.redactie }), url: a.url })),
    bron, datum: t('factsheet_factiz'), voet: [p.vertaling && t('eigen_machinevertaling')],
  };
}
