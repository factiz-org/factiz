from datetime import date

from factiz_site.d1gebruik import beoordeel, periode_begin, ruimte_voor_uitrol

DBS = [{"naam": "factiz-2027-01-20", "grootte": 1_480_000_000}, {"naam": "factiz-2027-01-27", "grootte": 1_480_000_000},
       {"naam": "factiz-tellingen", "grootte": 135_168}, {"naam": "ideelab-crm", "grootte": 110_592}]


def test_billing_period_runs_from_the_fourteenth():
    assert periode_begin(date(2026, 12, 4)) == date(2026, 11, 14)
    assert periode_begin(date(2026, 12, 14)) == date(2026, 12, 14)
    assert periode_begin(date(2027, 1, 3)) == date(2026, 12, 14)


def test_live_and_previous_within_limits_is_quiet():
    log = [{"dag": "2027-01-28", "geschreven_24h": 1000, "gelezen_24h": 100_000_000}]
    uit = beoordeel(DBS, log, date(2027, 1, 28))
    assert uit["goed"], uit["problemen"]


def test_a_fourth_factiz_copy_and_storage_near_the_limit_are_flagged():
    meer = DBS + [{"naam": "factiz-2027-01-13", "grootte": 1_480_000_000}]
    uit = beoordeel(meer, [], date(2027, 1, 28))
    assert any("Factiz-databases" in p for p in uit["problemen"])
    assert any("opslag" in p for p in uit["problemen"])


def test_reads_projected_past_the_included_amount_are_flagged_early():
    log = [{"dag": "2027-01-15", "geschreven_24h": 0, "gelezen_24h": 900_000_000}]
    uit = beoordeel(DBS, log, date(2027, 1, 15))
    assert any("gelezen rijen verwacht" in p for p in uit["problemen"])


def test_a_full_import_needs_room_for_a_third_copy_under_five_gigabytes():
    drie = DBS + [{"naam": "factiz-2027-01-13", "grootte": 1_480_000_000}]
    assert any("opslag" in r for r in ruimte_voor_uitrol(drie, 1_480_000_000, vol=True))
    assert any("Factiz-databases" in r for r in ruimte_voor_uitrol(drie, 1_480_000_000, vol=True))


def test_live_and_previous_leave_room_only_after_the_oldest_is_gone():
    assert ruimte_voor_uitrol(DBS, 1_480_000_000, vol=True)           # live, vorige en tellingen: eerst de oudste weg
    assert ruimte_voor_uitrol(DBS[1:], 1_480_000_000, vol=True) == []


def test_updating_in_place_adds_no_copy():
    drie = DBS + [{"naam": "factiz-2027-01-13", "grootte": 1_480_000_000}]
    assert ruimte_voor_uitrol(drie, 1_480_000_000, vol=False) == []


def test_worker_computing_time_is_projected_from_whole_days_and_warns_above_what_is_included():
    """De factuur van 2026-12-14: $10,08 voor 503 miljoen ms rekentijd (PO: "voor de volgende maand moeten we daarop
    letten"). Doorgetrokken op de hele dagen, vandaag telt mee in de som maar niet in de prognose."""
    from datetime import date

    from factiz_site import d1gebruik as d

    per_dag = {"2026-12-14": {"rekentijd_ms": 11_000_000, "verzoeken": 150_000},
               "2026-12-15": {"rekentijd_ms": 11_000_000, "verzoeken": 150_000},
               "2026-12-16": {"rekentijd_ms": 1_000_000, "verzoeken": 10_000},
               "2026-12-10": {"rekentijd_ms": 99_000_000, "verzoeken": 1}}      # vorige periode: telt niet
    uit = d.beoordeel_workers(per_dag, date(2026, 12, 16))
    assert uit["rekentijd_ms"] == 23_000_000 and uit["workers_dagen"] == 2
    assert uit["rekentijd_ms_prognose"] == 11_000_000 * 31
    assert uit["workers_kosten_boven"] == round((341_000_000 - 30_000_000) * 0.02 / 1e6, 2)
    assert any("rekentijd" in p for p in uit["workers_problemen"])
    assert not any("verzoeken" in p for p in uit["workers_problemen"])


def test_without_a_whole_day_there_is_no_projection_yet():
    from datetime import date

    from factiz_site import d1gebruik as d

    uit = d.beoordeel_workers({"2026-12-14": {"rekentijd_ms": 5_000_000, "verzoeken": 10}}, date(2026, 12, 14))
    assert uit["rekentijd_ms_prognose"] is None and uit["workers_problemen"] == []
    totaal = d.beoordeel([{"naam": "factiz-a", "grootte": 1}], [], date(2026, 12, 14),
                         {"2026-12-14": {"rekentijd_ms": 5_000_000, "verzoeken": 10}})
    assert totaal["goed"] and totaal["rekentijd_ms"] == 5_000_000
