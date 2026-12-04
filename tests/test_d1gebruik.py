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
