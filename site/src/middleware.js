// Elke vraag aan de site (PLAN #34.2bo stap 8): www gaat blijvend naar factiz.org, de rest langs de paginacache
// (`lib/paginacache.js`, in Node is die er niet), en elk antwoord krijgt de beveiligingskoppen (`lib/koppen.js`).
import { defineMiddleware } from 'astro:middleware';
import { limieten, paginacache, perVerzoek } from '#gegevens';
import { metCache } from './lib/paginacache.js';
import { schoonAdres } from './lib/adresvraag.js';
import { INDEXNOW_SLEUTEL, indexnowSleutel, metKoppen, naarHoofdadres, securityTxt, weigerMethode } from './lib/koppen.js';
import { isDruk } from './lib/bundel.js';
import { storingspagina } from './lib/storing.js';
import { stand } from './lib/vindbaar.js';
import { tel, telStoring } from './lib/platform.js';
import { rustig, teVaak } from './lib/limiet.js';
import { weren } from './lib/weren.js';

// Elk verzoek in een eigen context (`perVerzoek`, #34.2bq): in de Worker deelt het zo nooit werk dat een ander verzoek nog doet.
export const onRequest = defineMiddleware((context, next) => perVerzoek(async () => {
  const www = naarHoofdadres(context.url, context.request.headers.get('x-forwarded-proto'));
  if (www) return metKoppen(www);
  const geweigerd = weigerMethode(context.request.method);
  if (geweigerd) return metKoppen(geweigerd);
  // robots die veel kosten en niets opleveren, vóór de cache, het platform en D1 (PO 2026-12-04, `lib/weren.js`)
  const geweerd = weren(context.url, context.request.headers.get('user-agent'), context.request.cf ?? null);
  if (geweerd) return metKoppen(geweerd);
  // te veel zoekvragen van één bezoeker achter elkaar (PLAN #37.34)
  if (await teVaak(limieten(), context.request, context.url.pathname)) {
    return metKoppen(rustig(context.url.pathname, context.url, storingspagina));
  }
  if (context.url.pathname === '/.well-known/security.txt') return metKoppen(securityTxt());
  if (context.url.pathname === `/${INDEXNOW_SLEUTEL}.txt` && stand()) return metKoppen(indexnowSleutel());
  const omgeving = paginacache();
  // een storing telt (PLAN #34.2bv): een antwoord van 500 of hoger, of een fout die de pagina niet afmaakt
  try {
    // wat de pagina niet leest gaat uit het adres, vóór de cache en het platform (`lib/adresvraag.js`); een POST blijft zoals hij is
    const schoon = context.request.method === 'POST' ? context.url : schoonAdres(context.url);
    const anders = schoon !== context.url;
    const verzoek = anders ? new Request(schoon, context.request) : context.request;
    const maak = anders ? () => next(verzoek) : next;
    const antwoord = metKoppen(await metCache(verzoek, context.locals, maak, omgeving && { ...omgeving, tel }));
    if (antwoord.status >= 500) telStoring(context.url);
    return antwoord;
  } catch (fout) {
    telStoring(context.url);
    // alleen de soort fout: een melding van de database kan een woord van de bezoeker bevatten (B78)
    console.error(isDruk(fout) ? 'database druk' : (fout?.name ?? 'fout'));
    return metKoppen(storingspagina(context.url));
  }
}));
