from datetime import date

from invoice_stamp.date_utils import compute_due_monday


def test_compute_due_monday_inclusive_monday():
    # 2024-01-01 +14 => 2024-01-15 (Monday), should stay same day
    assert compute_due_monday(date(2024, 1, 1)).isoformat() == "2024-01-15"


def test_compute_due_monday_roll_forward():
    # 2024-01-02 +14 => 2024-01-16 (Tuesday), should move to 2024-01-22
    assert compute_due_monday(date(2024, 1, 2)).isoformat() == "2024-01-22"
