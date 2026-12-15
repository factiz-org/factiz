// Wat er achter het vraagteken in een adres mag staan (veiligheid, PO 2026-12-15: "Yes, build them"). Een pagina leest alleen
// haar eigen sleutels; al het andere (utm_source, fbclid, een willekeurig getal) valt weg vóór de paginacache en het
// platform. Zo komt `/about/?x=123` uit de cache in plaats van elke keer opnieuw uit D1, en geeft een gedeelde link met
// `?fbclid=` op een lijst geen 404 meer. Een filter dat wel bestaat, gaat zoals altijd langs de cache. De browser houdt het
// hele adres, dus tellen na een ja werkt gewoon door.

// De filters van een lijst, gelijk aan FILTERS in factiz_site/app.py en platform/gedeeld.ts (een test bewaakt dat), met de
// volgorde en het blad. Dit bestand leent niets, zodat het ook in kale Node te toetsen is.
export const LIJST = ['taal', 'jaar', 'oordeel', 'soort', 'vorm', 'redactie', 'thema', 'onderdeel', 'land', 'naam', 'sorteer', 'p'];
const TAAL = /^[a-z]{2}(-[a-z]{2,4})?$/;                    // /nl/, /pt-br/, /zh-hant/

// De sleutels die dit pad leest, of null als de vraag moet blijven zoals ze is (de ingangen onder /<taal>/api/ weigeren
// zelf, en een pad zonder slash stuurt eerst door en neemt zijn vraag mee).
export function sleutelsVan(pad) {
  const delen = pad.split('/').filter(Boolean);
  if (delen[0] === 'deelbeeld') return [];
  if (delen[1] === 'api' || delen[0] === 'api') return null;
  if (!pad.endsWith('/')) return /\.(xml|txt)$/.test(pad) ? [] : null;
  if (TAAL.test(delen[0] ?? '')) delen.shift();
  const [soort, sleutel] = delen;
  if (soort === 'fact-checks' && !sleutel) return LIJST;
  if (soort === 'themes' && sleutel) return LIJST;
  if (soort === 'names' && !sleutel) return ['soort', 'letter'];
  if (soort === 'explore' && !sleutel) return ['thema', 'maat'];
  if (soort === 'explore' && sleutel === 'network') return ['naam'];
  return [];
}

// Het adres met alleen wat de pagina leest; hetzelfde adres (dezelfde URL) als er niets weg hoeft.
export function schoonAdres(adres) {
  if (!adres.search) return adres;
  const mag = sleutelsVan(adres.pathname);
  if (!mag) return adres;
  const alle = [...adres.searchParams];
  const houd = alle.filter(([k]) => mag.includes(k));
  if (houd.length === alle.length && alle.length) return adres;
  const uit = new URL(adres);
  uit.search = new URLSearchParams(houd).toString();
  return uit;
}
