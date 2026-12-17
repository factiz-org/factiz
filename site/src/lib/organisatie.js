// Factiz als organisatie voor een zoekmachine (PLAN #34.2db, SPECS E9.S38): dezelfde gegevens op de start en op Over Factiz, met
// de plek waar staat wie betaalt, hoe we kiezen en hoe een fout hersteld wordt. Nooit de naam van een persoon (PO 2026-12-17).
import { BASIS, adresSite } from './talen.js';
import { CONTACT } from './platform.js';
import { REPO } from './versies.js';

export function organisatie(taal, omschrijving) {
  const over = adresSite(taal, 'about');
  return { '@type': 'Organization', '@id': `${BASIS}/#factiz`, name: 'Factiz', url: `${BASIS}/`, description: omschrijving,
    logo: { '@type': 'ImageObject', url: `${BASIS}/static/merk/avatar.png` }, email: CONTACT, sameAs: [REPO],
    ownershipFundingInfo: `${over}#independent`, publishingPrinciples: `${over}#newsrooms`, correctionsPolicy: `${over}#corrections` };
}
