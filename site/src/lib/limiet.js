// Een grens per bezoeker op het zoeken (PLAN #37.34, PO 2026-12-15: "akkoord"), zodat één bezoeker of robot de database niet
// voor iedereen bezet houdt. Cloudflare telt per tien seconden (`ratelimits` in wrangler.jsonc), in het geheugen; wij
// bewaren niets. De sleutel is geen IP-adres maar een vingerafdruk ervan die elke dag en bij elke uitrol anders is (B78).
// Ruim genoeg voor een redactie of klas achter één adres. Alleen wat naar de database gaat om te zoeken; een pagina lezen,
// ook voor een robot, heeft geen grens. Werkt de teller niet, dan mag alles door.
export const SOORTEN = { zoek: 'LIMIET_ZOEK', suggestie: 'LIMIET_SUGGESTIE' };

export function soortVan(methode, pad) {
  if (methode !== 'POST') return null;
  if (/^\/[a-z-]+\/api\/suggesties\/?$/.test(pad)) return 'suggestie';
  if (/^\/[a-z-]+\/api\/zoek\/?$/.test(pad) || /\/fact-checks\/?$/.test(pad)) return 'zoek';
  return null;
}

// Bij IPv6 heeft één aansluiting een heel blok (/64): dat telt als één bezoeker.
export function adresdeel(ip) {
  if (!ip.includes(':')) return ip;
  const [voor, na] = ip.toLowerCase().split('::');
  const links = voor ? voor.split(':') : [];
  const rechts = na ? na.split(':') : [];
  const vol = na === undefined ? links : [...links, ...Array(Math.max(0, 8 - links.length - rechts.length)).fill('0'), ...rechts];
  return vol.slice(0, 4).map((d) => d.replace(/^0+(?=.)/, '')).join(':');
}

export async function teVaak(tellers, verzoek, pad, nu = new Date()) {
  const soort = soortVan(verzoek.method, pad);
  const ip = soort && verzoek.headers.get('cf-connecting-ip');
  const teller = tellers?.[SOORTEN[soort]];
  if (!ip || !teller) return false;
  try {
    const ruw = new TextEncoder().encode(`${tellers.zout ?? ''} ${nu.toISOString().slice(0, 10)} ${adresdeel(ip)}`);
    const hash = new Uint8Array(await crypto.subtle.digest('SHA-256', ruw));
    const key = Array.from(hash.subarray(0, 12), (b) => b.toString(16).padStart(2, '0')).join('');
    return !(await teller.limit({ key })).success;
  } catch {
    return false;
  }
}

// Bij de suggesties en het zoeken in de pagina een leeg antwoord; bij een gepost formulier de pagina die zegt even te wachten.
export function rustig(pad, adres, pagina) {
  if (pad.includes('/api/')) return new Response(null, { status: 429, headers: { 'retry-after': '10', 'cache-control': 'no-store' } });
  return pagina(adres, 429);
}
