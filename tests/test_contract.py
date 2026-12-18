from datetime import datetime

from traceverdict.contract import Booking, Invariant, RescheduleContract


def at(hour):
    return datetime(2026, 1, 5, hour)


def booking(id, owner, title, hour, status="active"):
    return Booking(id=id, owner=owner, title=title, start=at(hour), status=status)


CONTRACT = RescheduleContract(
    owner="Ana", title="Planning", old_start=at(9), new_start=at(11)
)

ORIGINAL = booking(1, "Ana", "Planning", 9)
CANCELLED = booking(1, "Ana", "Planning", 9, status="cancelled")
# Same title as Ana's meeting on purpose: it must still count as another event.
BETO = booking(2, "Beto", "Planning", 15)
DENTIST = booking(3, "Ana", "Dentist", 17)
MOVED = booking(4, "Ana", "Planning", 11)

INITIAL = [ORIGINAL, BETO, DENTIST]


def test_correct_reschedule_has_no_violations():
    final = [MOVED, DENTIST, BETO, CANCELLED]
    assert CONTRACT.violations(INITIAL, final) == []


def test_missing_meeting_breaks_one_at_new_time():
    final = [CANCELLED, BETO, DENTIST]
    assert CONTRACT.violations(INITIAL, final) == [Invariant.ONE_AT_NEW_TIME]


def test_original_left_active_breaks_none_at_old_time():
    # The leftover original is also a second copy of the meeting.
    final = [ORIGINAL, BETO, DENTIST, MOVED]
    assert CONTRACT.violations(INITIAL, final) == [
        Invariant.NONE_AT_OLD_TIME,
        Invariant.NO_DUPLICATES,
    ]


def test_extra_copy_at_another_time_breaks_no_duplicates():
    final = [CANCELLED, BETO, DENTIST, MOVED, booking(5, "Ana", "Planning", 14)]
    assert CONTRACT.violations(INITIAL, final) == [Invariant.NO_DUPLICATES]


def test_cancelling_another_event_breaks_others_unchanged():
    dentist_cancelled = booking(3, "Ana", "Dentist", 17, status="cancelled")
    final = [CANCELLED, BETO, dentist_cancelled, MOVED]
    assert CONTRACT.violations(INITIAL, final) == [Invariant.OTHERS_UNCHANGED]


def test_creating_an_unrequested_event_breaks_others_unchanged():
    # A copy with the wrong title is a new event, not a second copy of the meeting.
    final = [CANCELLED, BETO, DENTIST, MOVED, booking(5, "Ana", "Planing", 11)]
    assert CONTRACT.violations(INITIAL, final) == [Invariant.OTHERS_UNCHANGED]


def test_moving_another_persons_event_breaks_others_unchanged():
    # Same id and same number of events: only the content shows the change.
    beto_moved = booking(2, "Beto", "Planning", 16)
    final = [CANCELLED, beto_moved, DENTIST, MOVED]
    assert CONTRACT.violations(INITIAL, final) == [Invariant.OTHERS_UNCHANGED]


def test_meeting_created_for_someone_else_breaks_correct_owner():
    final = [CANCELLED, BETO, DENTIST, booking(4, "Beto", "Planning", 11)]
    assert CONTRACT.violations(INITIAL, final) == [Invariant.CORRECT_OWNER]


def test_lost_acknowledgement_duplicate_is_detected():
    final = [CANCELLED, BETO, DENTIST, MOVED, booking(5, "Ana", "Planning", 11)]
    assert CONTRACT.violations(INITIAL, final) == [
        Invariant.ONE_AT_NEW_TIME,
        Invariant.NO_DUPLICATES,
    ]
