// Suggesties tijdens het typen, op dit adres: de vraag gaat in het bericht door, nooit in een adres, en wordt nergens
// bewaard of gelogd.
import { suggestiesOfNiets } from '#gegevens';
import { alsAntwoord, vraag } from '../../../lib/platform.js';
import { TALEN } from '../../../lib/talen.js';

export async function POST({ params, request }) {
  if (!TALEN.includes(params.taal)) return new Response(null, { status: 404 });
  const bericht = await request.text();
  if (bericht.length > 2048) return new Response('Too large', { status: 413 });
  const a = await suggestiesOfNiets(() => vraag(`/api/${params.taal}/suggesties`, { methode: 'POST', bericht }));
  // te druk: geen suggesties, geen storing; het zoekveld werkt gewoon verder
  return a ? alsAntwoord(a, 'no-store') : new Response(null, { status: 429, headers: { 'retry-after': '10', 'cache-control': 'no-store' } });
}
