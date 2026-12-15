// Robots die veel rekentijd kosten en niets opleveren (PO 2026-12-04: "Ja, weer ze"). Een meting van ~500 verzoeken op
// factiz.org die dag: bijna alles waren robots die factcheckpagina's één voor één ophalen, elk ~90 ms rekentijd, omdat zo'n
// pagina nog niet in de cache staat. Twee soorten:
// - robots met een eigen naam, samen ~35% van de rekentijd: GoogleOther (onderzoek en AI van Google, niet Google Zoeken),
//   DataForSeoBot (verkoopt SEO-gegevens), ExaSearchBot en ElevenlabsCrawler. meta-externalagent mag wel (PO 2026-12-04:
//   "Ja, zet Meta weer aan"): Meta AI zit in WhatsApp, Instagram en Facebook, waar het meeste nepnieuws rondgaat, en de
//   robot kost ~$2 per maand.
//   robots.txt weert ze (`pages/robots.txt.js`); tot ze dat gelezen hebben, en voor wie het negeert, krijgen ze hier een 403;
// - een scraper die zich als browser voordoet, vanuit het netwerk van Oracle Cloud, ~45% van de rekentijd; die leest
//   robots.txt niet, dus alleen hier.
// De zoekmachines (Googlebot, Bingbot, Applebot) en de zoekhulpen van AI-assistenten (OAI-SearchBot, ChatGPT-User,
// Claude-User, PerplexityBot) blijven welkom. robots.txt zelf blijft voor iedereen leesbaar.

// PO 2026-12-14 na de factuur ($10,08 rekentijd): "meer de partijen die direct citeren. Dus Google is natuurlijk heel
// belangrijk [...] misschien Reflection Bot, of een SEO-tool: minder belangrijk". Gemeten op 13 december, ~175.000
// verzoeken: Reflectionbot 51.600 (traint modellen, citeert niet), DotBot 10.600 (SEO-gegevens voor Moz), Bytespider en
// RiverBot; de andere SEO-robots (Ahrefs, Semrush, Majestic) om dezelfde reden. Amazonbot mag de pagina's (Alexa en de
// AI van Amazon), maar niet de deelplaatjes: 21.500 per dag, elk opnieuw getekend (`GEEN_DEELBEELD`).
// Welkom, want ze citeren: Googlebot (Zoeken en Gemini), Bingbot (ook Copilot en ChatGPT), OAI-SearchBot, ChatGPT-User,
// GPTBot, ClaudeBot, Claude-SearchBot, Claude-User, PerplexityBot, Applebot, meta-externalagent, DuckDuckBot.
export const GEWEERD = ['GoogleOther', 'DataForSeoBot', 'ExaSearchBot', 'ElevenlabsCrawler', 'Reflectionbot', 'DotBot',
  'AhrefsBot', 'SemrushBot', 'MJ12bot', 'Bytespider', 'RiverBot'];
export const GEEN_DEELBEELD = ['Amazonbot'];
const DEELBEELD = new RegExp(GEEN_DEELBEELD.join('|'), 'i');
const NAAM = new RegExp(GEWEERD.map((n) => n.replace(/[-]/g, '\\-')).join('|'), 'i');
// Oracle Cloud: AS31898, en elk netwerk dat Cloudflare aan Oracle toeschrijft (in de meting ook "Oracle Corp UK Ltd")
const NETWERKNUMMERS = new Set([31898]);
const NETWERK = /\boracle\b/i;

// `cf`: request.cf van Cloudflare (`asn`, `asOrganization`); buiten Cloudflare null. Een 403 of null.
export function weren(adres, userAgent, cf) {
  if (adres.pathname === '/robots.txt') return null;
  const reden = NAAM.test(userAgent ?? '') ? 'naam'
    : adres.pathname.startsWith('/deelbeeld/') && DEELBEELD.test(userAgent ?? '') ? 'deelbeeld'
    : cf && (NETWERKNUMMERS.has(Number(cf.asn)) || NETWERK.test(cf.asOrganization ?? '')) ? 'netwerk' : null;
  if (!reden) return null;
  return new Response('Forbidden\n', {
    status: 403, headers: { 'content-type': 'text/plain; charset=utf-8', 'cache-control': 'no-store', 'x-factiz-geweerd': reden },
  });
}
