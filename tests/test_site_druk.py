"""Als de database het te druk heeft (PLAN #37.19): even wachten en opnieuw, en anders een pagina die helpt."""
import json
import subprocess
from pathlib import Path

from factiz_site import i18n

WORTEL = Path(__file__).resolve().parent.parent


def _node(script: str):
    uit = subprocess.run(["node", "--input-type=module", "-e", script], cwd=WORTEL / "site", capture_output=True, text=True)
    assert uit.returncode == 0, uit.stderr
    return json.loads(uit.stdout)


NEP = """
const druk = () => Promise.reject(new Error('D1_ERROR: D1 DB is overloaded. Too many resources consumed'));
const stuk = () => Promise.reject(new Error('D1_ERROR: fts5: syntax error'));
"""


def test_a_busy_database_is_asked_again_as_one_batch_and_never_query_by_query():
    assert _node(NEP + """
import('./src/lib/bundel.js').then(async ({ gebundeld }) => {
  let batches = 0, los = 0;
  const o = () => ({ bind: o, all: () => { los++; return Promise.resolve({ results: [] }); }, first: () => { los++; return Promise.resolve(null); } });
  const db = { prepare: o, batch: (x) => (++batches < 3 ? druk() : Promise.resolve(x.map(() => ({ results: [{ n: 7 }] })))) };
  const s = { wachtrij: [] };
  const g = gebundeld(db, () => s, [1, 1, 1]);
  const r = await Promise.all([g.prepare('a').first(), g.prepare('b').all()]);
  console.log(JSON.stringify([batches, los, r[0], r[1].results]));
});""") == [3, 0, {"n": 7}, [{"n": 7}]]


def test_a_database_that_stays_busy_gives_the_error_to_every_query_and_stops():
    assert _node(NEP + """
import('./src/lib/bundel.js').then(async ({ gebundeld }) => {
  let batches = 0, los = 0;
  const o = () => ({ bind: o, all: () => { los++; return druk(); }, first: () => { los++; return druk(); } });
  const s = { wachtrij: [] };
  const g = gebundeld({ prepare: o, batch: () => { batches++; return druk(); } }, () => s, [1, 1]);
  const r = await Promise.allSettled([g.prepare('a').first(), g.prepare('b').all()]);
  console.log(JSON.stringify([batches, los, r.map((x) => x.status)]));
});""") == [3, 0, ["rejected", "rejected"]]


def test_a_query_that_is_wrong_still_fails_alone():
    assert _node(NEP + """
import('./src/lib/bundel.js').then(async ({ gebundeld }) => {
  let batches = 0;
  const o = (sql) => ({ bind: () => o(sql), all: () => (sql === 'fout' ? stuk() : Promise.resolve({ results: [1] })), first: () => stuk() });
  const s = { wachtrij: [] };
  const g = gebundeld({ prepare: o, batch: () => { batches++; return stuk(); } }, () => s, [1, 1]);
  const r = await Promise.allSettled([g.prepare('goed').all(), g.prepare('fout').all()]);
  console.log(JSON.stringify([batches, r.map((x) => x.status)]));
});""") == [1, ["fulfilled", "rejected"]]


def test_the_page_for_a_failure_has_its_text_in_every_language():
    for taal in i18n.TALEN:
        lijst = json.loads((WORTEL / "factiz_site" / "teksten" / f"{taal}.json").read_text(encoding="utf-8"))["teksten"]
        assert lijst["druk_titel"] and lijst["druk_tekst"], taal


def test_suggestions_give_way_first_when_the_database_is_busy():
    """PO 2026-12-15: "zodat we in het vervolg geen crashes meer krijgen bij het invoeren van zoekopdrachten" (PLAN #37.30).
    Suggesties komen bij elke toets: geen herkansing, en daarna tien seconden helemaal niet naar de database."""
    assert _node(NEP + """
import('./src/lib/bundel.js').then(async ({ gebundeld, wijkend, magWijken }) => {
  let keer = 0;
  const o = () => ({ bind: o, all: () => { keer++; return druk(); }, first: () => { keer++; return druk(); } });
  const s = { wachtrij: [] };
  const g = gebundeld({ prepare: o, batch: () => { keer++; return druk(); } }, () => s, [1, 1, 1]);
  const voor = magWijken();
  const [r] = await Promise.allSettled([wijkend(() => s, () => g.prepare('a').first())]);
  console.log(JSON.stringify([voor, keer, r.status, magWijken(), magWijken(Date.now() + 11000)]));
});""") == [False, 1, "rejected", True, False]


def test_one_visitor_cannot_keep_the_database_busy_and_no_address_is_used_as_key():
    """PLAN #37.34: een grens per bezoeker op zoeken en suggesties, nooit op het lezen van een pagina (ook niet voor robots)."""
    uit = _node("""
import('./src/lib/limiet.js').then(async ({ soortVan, adresdeel, teVaak }) => {
  const sleutels = [];
  const tel = { limit: async ({ key }) => { sleutels.push(key); return { success: sleutels.length < 3 }; } };
  const v = (methode, ip) => ({ method: methode, headers: new Headers(ip ? { 'cf-connecting-ip': ip } : {}) });
  const t = { LIMIET_ZOEK: tel, zout: 'x' };
  const uit = [];
  for (let i = 0; i < 3; i++) uit.push(await teVaak(t, v('POST', '203.0.113.7'), '/en/api/zoek'));
  uit.push(await teVaak(t, v('GET', '203.0.113.7'), '/fact-checks/'));
  uit.push(await teVaak({ LIMIET_ZOEK: { limit: () => Promise.reject(new Error('stuk')) } }, v('POST', '203.0.113.7'), '/en/api/zoek'));
  uit.push(await teVaak(null, v('POST', '203.0.113.7'), '/en/api/zoek'));
  console.log(JSON.stringify([uit, new Set(sleutels).size, sleutels[0].includes('203'),
    [soortVan('POST', '/nl/fact-checks/'), soortVan('POST', '/nl/api/suggesties'), soortVan('POST', '/nl/api/uit/0123'), soortVan('GET', '/nl/api/zoek')],
    adresdeel('2001:db8:0:1:aaaa::1') === adresdeel('2001:db8:0:1::2'), adresdeel('2001:db8:0:2::1') === adresdeel('2001:db8:0:1::2')]));
});""")
    assert uit == [[False, False, True, False, False, False], 1, False, ["zoek", "suggestie", None, None], True, False]


def test_typing_waits_for_a_pause_and_drops_the_older_question():
    bron = (WORTEL / "site/src/components/site/zoeken.jsx").read_text(encoding="utf-8")
    assert "const PAUZE_MS = 200;" in bron and "signal: afbreker.signal" in bron and "afbreker.abort()" in bron
