// Een klik naar het artikel van een redactie (PLAN #36.5c): de browser meldt hem met `ping` op de knop, en stuurt het adres
// waar hij heen ging mee als `Ping-To`. Geteld wordt alleen een artikel van een check op deze pagina, per dag, redactie en
// sitetaal (`lib/doorverwijzingen.js`); de user-agent alleen om een robot over te slaan, en die gaat niet mee (B78).
import { gegevens } from '#gegevens';
import { rijen } from '../../../../platform/db.ts';
import { redactieVoorPing, telDoorverwijzing } from '../../../../lib/doorverwijzingen.js';
import { TALEN } from '../../../../lib/talen.js';

const ROBOT = /bot|crawl|spider|slurp|preview|fetch|curl|wget|python|httpclient|headless|lighthouse|monitor/i;
const KLAAR = () => new Response(null, { status: 204, headers: { 'cache-control': 'no-store' } });

export async function POST({ params, request }) {
  const naar = request.headers.get('ping-to');
  if (!TALEN.includes(params.taal) || !/^[0-9a-f]{16}$/.test(params.nummer) || !naar) return KLAAR();
  const robot = ROBOT.test(request.headers.get('user-agent') ?? '');
  if (robot) return KLAAR();
  try {
    const checks = await rijen(gegevens(), 'SELECT redactie, url FROM check_ WHERE pagina = ?', params.nummer);
    telDoorverwijzing(params.taal, redactieVoorPing(checks, naar, robot));
  } catch { /* een teller breekt nooit een antwoord */ }
  return KLAAR();
}
