// Vragen die tegelijk gesteld worden (een factcheckpagina stelt er 12 in drie rondes) gaan samen in één batch naar D1: één
// keer heen en terug (~25 ms, stap 8) in plaats van één per vraag. Mislukt de batch (een zoekvraag die niet klopt, wat de
// code opvangt), dan gaat elke vraag apart, zodat alleen die ene faalt, zoals zonder batch. Alleen vragen van hetzelfde
// verzoek gaan samen (#34.2bq); buiten een verzoek gaat elke vraag apart. `rij()` geeft de rij van het lopende verzoek
// (`{ wachtrij: [] }`), of niets. Zonder imports van Cloudflare: de Worker gebruikt het (`gegevens-worker.js`), en de
// teller van de rondes (`scripts/rondes.ts`) meet er in Node mee wat de Worker doet.
//
// D1 weigert soms even een vraag als hij het druk heeft ("D1 DB is overloaded", PLAN #37.19): dan even wachten en dezelfde
// vraag opnieuw, hoogstens drie keer (we lezen alleen). Een geweigerde batch gaat dan als batch opnieuw en nooit los: los
// maakt het van één vraag twaalf, juist als de database het al te druk heeft.
const DRUK = /overloaded|too many requests queued|connection lost|object to be reset|reset because|operation exceeded timeout/i;
const WACHT = [300, 900, 2000];

// Suggesties wijken als eerste (PLAN #37.30): ze komen bij elke toets, en opnieuw proberen maakt een drukke database alleen
// drukker. Binnen `wijkend` krijgt een vraag geen herkansing, en nadat een vraag te druk was, gaan er tien seconden geen
// suggesties naar de database. Zoeken zelf en de pagina's houden hun herkansing.
const RUST_MS = 10_000;
let drukTot = 0;
export const magWijken = (nu = Date.now()) => nu < drukTot;
export async function wijkend(rij, fn) {
  const s = rij();
  if (s) s.wijkt = true;
  return fn();
}

export const isDruk = (fout) => DRUK.test(String(fout?.message ?? fout));

export async function metHerkansing(doe, wacht = WACHT) {
  for (let i = 0; ; i++) {
    try {
      return await doe();
    } catch (fout) {
      if (isDruk(fout)) drukTot = Date.now() + RUST_MS;
      if (i >= wacht.length || !isDruk(fout)) throw fout;
      // een beetje toeval erbij, zodat niet iedereen tegelijk terugkomt
      await new Promise((ok) => setTimeout(ok, wacht[i] * (0.75 + Math.random() / 2)));
    }
  }
}

export function gebundeld(db, rij, wacht = WACHT) {
  const stuur = async (s) => {
    const nu = s.wachtrij;
    s.wachtrij = [];
    const geduld = s.wijkt ? [] : wacht;
    if (nu.length === 1) return nu[0].los();
    let uit;
    try {
      uit = await metHerkansing(() => db.batch(nu.map((v) => v.opdracht)), geduld);
    } catch (f) {
      if (isDruk(f)) {
        for (const v of nu) v.fout(f);
        return;
      }
      for (const v of nu) v.los();
      return;
    }
    nu.forEach((v, i) => v.klaar(uit[i]));
  };
  const vraag = (opdracht, eerste) => new Promise((ok, fout) => {
    const s = rij();
    const los = () => metHerkansing(() => (eerste ? opdracht.first() : opdracht.all()), s?.wijkt ? [] : wacht).then(ok, fout);
    if (!s) return los();
    if (!s.wachtrij.length) setTimeout(() => stuur(s), 0);
    s.wachtrij.push({ opdracht, klaar: (r) => ok(eerste ? (r.results[0] ?? null) : r), los, fout });
  });
  const maak = (o) => ({ bind: (...w) => maak(o.bind(...w)), all: () => vraag(o, false), first: () => vraag(o, true) });
  return { prepare: (sql) => maak(db.prepare(sql)) };
}
