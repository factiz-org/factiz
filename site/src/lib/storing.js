// De pagina als er iets misging (PLAN #37.19): in de taal van het adres, zonder de database, want die kan de oorzaak zijn.
// 503 met Retry-After, zodat een zoekmachine later terugkomt en de pagina niet vergeet; nooit in een cache, niet vindbaar.
// Zonder wat de bezoeker stuurde (B78): opnieuw laden stuurt het zelf nog eens.
import { BCP47, PAD, TALEN, pad, richting } from './talen.js';
import { maakT } from './teksten.js';

export function taalVan(adres) {
  const eerste = adres.pathname.split('/')[1] ?? '';
  return TALEN.find((t) => PAD[t] && PAD[t] === eerste) ?? 'en';
}

const vlucht = (s) => s.replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/"/g, '&quot;');

export function storingspagina(adres, status = 503) {
  const taal = taalVan(adres);
  const t = maakT(taal);
  const html = `<!doctype html><html lang="${BCP47[taal]}" dir="${richting(taal)}"><head><meta charset="utf-8">`
    + '<meta name="viewport" content="width=device-width,initial-scale=1"><meta name="robots" content="noindex">'
    + `<title>${vlucht(t('druk_titel'))} · Factiz</title>`
    + '<style>body{margin:0;font:17px/1.6 system-ui,sans-serif;color:#1b1b1f;background:#fff}main{max-width:34rem;margin:18vh auto 0;'
    + 'padding:0 20px}h1{font-size:1.7rem;line-height:1.2;margin:0 0 .6em}a{color:inherit}'
    + '@media(prefers-color-scheme:dark){body{color:#eee;background:#16161a}}</style></head>'
    + `<body><main><h1>${vlucht(t('druk_titel'))}</h1><p>${vlucht(t('druk_tekst'))}</p>`
    + `<p><a href="${pad(taal)}">${vlucht(t('fout_terug'))}</a></p></main></body></html>`;
  return new Response(html, { status, headers: { 'content-type': 'text/html; charset=utf-8', 'retry-after': '10',
    'cache-control': 'no-store' } });
}
