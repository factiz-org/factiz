// De foto's in de collages (PLAN #34.2ck, SPECS E9.S37): de lijst staat in `content/fotos.json`, en welke plekken al een
// collage hebben, schrijft `python -m doublecheck.knipsels maken` in `knipsels.json`.
import fotos from '../../../content/fotos.json';
import knipsels from './knipsels.json';

// alleen wat een bezoeker echt ziet: de foto's van een plek zonder collage wachten
export const PLEKKEN = fotos.plekken.filter((p) => knipsels.plekken.includes(p.plek));
// de pagina staat in de voet, de sitemap en zoekmachines zodra er een collage op de site staat
export const FOTOS_OPEN = PLEKKEN.length > 0;
// de collage van een dossier; een nieuw dossier zonder eigen collage krijgt die van zijn thema, zoals op het deelplaatje
export const collageVan = (d) => (knipsels.plekken.includes(`dossier:${d.sleutel}`) ? d.sleutel : `thema-${d.thema_sleutel ?? d.thema ?? 'world'}`);
