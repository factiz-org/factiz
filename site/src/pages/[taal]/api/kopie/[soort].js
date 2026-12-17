// Een factsheet gekopieerd (PLAN #24.11, SPECS E10.S7 AC8): de browser meldt het, en de site telt per dag, soort pagina en
// taal één getal, in dezelfde tabel als de bezoeken (`tel`, B78). Geen adres van de factcheck, geen IP, geen cookie; een robot
// telt niet, en een andere site kan hier niets optellen.
import { TALEN } from '../../../../lib/talen.js';
import { telKopie } from '../../../../lib/platform.js';

export function POST({ params, request }) {
  if (TALEN.includes(params.taal) && request.headers.get('sec-fetch-site') === 'same-origin') telKopie(params.soort, params.taal, request);
  return new Response(null, { status: 204, headers: { 'cache-control': 'no-store' } });
}
