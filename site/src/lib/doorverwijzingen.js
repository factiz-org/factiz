// Hoeveel lezers Factiz naar een redactie stuurt (PLAN #36.5c; PO 2026-12-09: "in kaart brengen hoeveel mensen wij
// doorsturen naar redacties en deze cijfers publiceren op de site"). De knop naar het artikel blijft een gewone link naar
// de redactie; de browser meldt de klik met `ping` (`[taal]/api/uit/[nummer].js`). Per dag, redactie en sitetaal één
// getal, in dezelfde database als de andere tellingen: geen IP, cookie, user-agent, tijdstip of pagina (B78).

export const SCHEMA = 'CREATE TABLE IF NOT EXISTS doorverwijzing (dag TEXT NOT NULL, redactie TEXT NOT NULL, '
  + 'taal TEXT NOT NULL, n INTEGER NOT NULL, PRIMARY KEY (dag, redactie, taal)) WITHOUT ROWID';
export const ERBIJ = 'INSERT INTO doorverwijzing (dag, redactie, taal, n) VALUES (?, ?, ?, 1) '
  + 'ON CONFLICT (dag, redactie, taal) DO UPDATE SET n = n + 1';

// De redactie bij een klik: alleen als het adres waar de browser heen ging (`Ping-To`) het artikel van een check op die
// pagina is, en nooit een eigen check van Factiz of een robot. Anders niets.
export function redactieVoorPing(rijen, pingTo, robot = false) {
  const naar = (pingTo ?? '').trim();
  if (robot || !/^https?:\/\//.test(naar) || naar.startsWith('https://factiz.org/')) return null;
  const rij = rijen.find((r) => (r.url ?? '').trim() === naar);
  return rij ? rij.redactie : null;
}

// Waar het heen gaat, zet de omgeving (`gegevens-worker.js`, `gegevens-node.js`); zonder niets.
let doorverwijzer = () => {};

export function zetDoorverwijzer(nieuw) {
  doorverwijzer = nieuw;
}

// Telt één klik; nooit wachten, nooit een antwoord breken.
export function telDoorverwijzing(taal, redactie) {
  try {
    if (redactie) doorverwijzer(new Date().toISOString().slice(0, 10), redactie, taal);
  } catch { /* een teller breekt nooit een pagina */ }
}
