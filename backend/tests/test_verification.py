"""Tests for the human verification log (data/verified.csv)."""

import pytest

from app.services.verification import apply_statuses, load_statuses, record_check


def test_record_and_load_latest_wins(tmp_path):
    log = tmp_path / "verified.csv"
    record_check("crpc-497", "needs_review", "Waqas", "heading cut off", path=log)
    record_check("crpc-497", "verified", "Waqas", "fixed, matches PDF p.312", path=log)
    record_check("ppc-302", "verified", "Ali", path=log)
    statuses = load_statuses(log)
    assert statuses["crpc-497"]["status"] == "verified"  # the later check wins
    assert statuses["ppc-302"]["checked_by"] == "Ali"


def test_rejects_bad_input(tmp_path):
    log = tmp_path / "verified.csv"
    with pytest.raises(ValueError):
        record_check("crpc-497", "looks fine", "Waqas", path=log)
    with pytest.raises(ValueError):
        record_check("crpc-497", "verified", "  ", path=log)
    assert not log.exists()


def test_apply_statuses_only_touches_checked_items(tmp_path):
    log = tmp_path / "verified.csv"
    record_check("crpc-497", "verified", "Waqas", path=log)
    items = [{"id": "crpc-496", "status": "unverified"}, {"id": "crpc-497", "status": "unverified"}]
    assert apply_statuses(items, load_statuses(log)) == 1
    assert items[0]["status"] == "unverified"
    assert items[1]["status"] == "verified" and items[1]["checked_by"] == "Waqas"


def test_missing_log_means_nothing_checked(tmp_path):
    assert load_statuses(tmp_path / "nope.csv") == {}
