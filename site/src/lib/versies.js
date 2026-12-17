// Wat er aan Factiz veranderde, voor Over Factiz (PLAN #34.2db, SPECS E9.S38, PO 2026-12-17: "Wat denk ik wel belangrijk is, is
// versie management"): alleen wat een bezoeker merkt, de nieuwste eerst, met de dag waarop het live ging. De tekst staat in de
// woordenlijsten (`versie_<dag>`). Elke uitrol die een bezoeker merkt, krijgt hier een regel.
export const VERSIES = ['2026-12-17', '2026-12-15', '2026-12-09', '2026-12-03', '2026-11-24', '2026-11-19', '2026-11-16'];
export const versiesleutel = (dag) => `versie_${dag.replaceAll('-', '')}`;

export const REPO = 'https://github.com/factiz-org/factiz';
export const WIJZIGINGEN = `${REPO}/commits/main/`;
