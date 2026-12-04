from datetime import datetime, timezone

from pipeline import config as C
from pipeline.replay import cutoff, plan_next_batch

NOW = datetime(2026, 1, 1, tzinfo=timezone.utc)


def test_first_batch_loads_first_year():
    b = plan_next_batch({"batches": []}, 7, NOW)
    assert (b["batch_id"], b["start"], b["end"]) == (1, C.FIRST_DAY, C.INITIAL_CUTOFF)


def test_next_batch_continues_without_gaps():
    state = {"batches": [{"batch_id": 1, "start": C.FIRST_DAY, "end": "2010-12-09"}]}
    b = plan_next_batch(state, 7, NOW)
    assert (b["batch_id"], b["start"], b["end"]) == (2, "2010-12-10", "2010-12-16")


def test_last_batch_is_clamped_and_then_replay_stops():
    state = {"batches": [{"batch_id": 9, "start": "2011-11-30", "end": "2011-12-06"}]}
    b = plan_next_batch(state, 7, NOW)
    assert b["end"] == C.LAST_DAY
    state["batches"].append(b)
    assert cutoff(state) == C.LAST_DAY
    assert plan_next_batch(state, 7, NOW) is None
