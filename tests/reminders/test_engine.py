from zen_glasses.reminders.records import ReminderRecord

STAMP = "2026-11-29T08:12:00.000000Z"


def pending(reminder_id, entity_id=1, *, repeat=False, delivered_at=None):
    return ReminderRecord(reminder_id, entity_id, "Pack it", "pending", repeat, STAMP, delivered_at, 1)


def test_remind_fire_exactly_one_second_and_waits_for_confirmation():
    from zen_glasses.reminders.engine import ReminderEngine

    engine = ReminderEngine(0)
    reminder = pending(1)
    engine.load([reminder])
    assert engine.picture(0, []) == []
    assert engine.picture(0.999, [(1, 0)]) == []
    assert engine.picture(1, []) == []
    assert engine.picture(1, [(1, 0)]) == [reminder]


def test_remind_right_lookalike_uses_only_confirmed_ids_and_earliest_duplicate():
    from zen_glasses.reminders.engine import ReminderEngine

    engine = ReminderEngine(0)
    first, second = pending(1), pending(2, 2)
    engine.load([first, second])
    assert engine.picture(2, []) == []
    assert engine.picture(2, [(2, 0)]) == [second]
    assert engine.picture(3, [(1, 2.9), (1, 1.5)]) == [first]


def test_remind_on_item_created_in_view_and_sent_in_creation_order_once():
    from zen_glasses.reminders.engine import ReminderEngine

    engine = ReminderEngine(0)
    assert engine.picture(2, [(1, 0)]) == []
    first, second = pending(1), pending(2)
    engine.changed(second)
    engine.changed(first)
    assert engine.picture(3, [(1, 0)]) == [first, second]
    assert engine.begin(first)
    assert not engine.begin(first)
    assert engine.picture(4, [(1, 0)]) == [second]
    engine.finish(first, STAMP)
    assert not engine.begin(first)
    assert engine.begin(second)
    engine.finish(second, None)
    assert engine.picture(5, [(1, 0)]) == [second]
    engine.removed(second.id)
    assert engine.picture(6, [(1, 0)]) == []


def test_remind_fire_repeat_needs_300_seconds_from_every_confirmation():
    from zen_glasses.reminders.engine import ReminderEngine

    engine = ReminderEngine(0)
    engine.load([pending(1, repeat=True)])
    (first,) = engine.picture(1, [(1, 0)])
    assert engine.begin(first)
    engine.finish(first, STAMP)
    # These pictures count even when nothing is sent.
    assert engine.picture(300.75, [(1, 299)]) == []
    assert engine.picture(600.5, [(1, 599)]) == []
    assert engine.picture(900.5, [(1, 899)]) == [pending(1, repeat=True, delivered_at=STAMP)]


def test_remind_fire_repeat_stays_ready_after_a_short_return_and_miss():
    from zen_glasses.reminders.engine import ReminderEngine

    engine = ReminderEngine(0)
    reminder = pending(1, repeat=True, delivered_at=STAMP)
    engine.load([reminder])
    assert engine.picture(300, [(1, 299.75)]) == []
    assert engine.picture(300.25, []) == []
    assert engine.picture(301, [(1, 300.5)]) == []
    assert engine.picture(301.5, [(1, 300.5)]) == [reminder]
    assert engine.begin(reminder)
    engine.finish(reminder, STAMP)
    assert engine.picture(302.5, [(1, 300.5)]) == []


def test_remind_fire_repeat_readiness_is_per_reminder_and_survives_a_text_edit():
    from dataclasses import replace

    from zen_glasses.reminders.engine import ReminderEngine

    engine = ReminderEngine(0)
    old = pending(1, repeat=True, delivered_at=STAMP)
    engine.load([old])
    assert engine.picture(300, [(1, 299.5)]) == []
    edited = replace(old, text="New text", revision=2)
    new = pending(2, repeat=True)
    engine.changed(edited)
    engine.changed(new)
    assert engine.picture(301, [(1, 299.5)]) == [edited, new]
    assert engine.begin(new)
    engine.finish(new, STAMP)
    assert engine.picture(302, [(1, 299.5)]) == [edited]
    reset = replace(edited, revision=3, delivered_at=None)
    engine.changed(reset)
    assert engine.picture(303, [(1, 299.5)]) == [reset]


def test_reliable_demo_twice_repeat_after_restart_and_turning_it_on():
    from dataclasses import replace

    from zen_glasses.reminders.engine import ReminderEngine

    engine = ReminderEngine(100)
    fired, never = pending(1, repeat=True, delivered_at=STAMP), pending(2, repeat=True)
    engine.load([fired, never])
    assert engine.picture(101, [(2, 100)]) == []
    assert engine.picture(102, [(1, 101)]) == [never]
    # No headset for the next five minutes.
    assert engine.picture(402, [(1, 401)]) == [fired, never]

    start_after_restart = ReminderEngine(100)
    start_after_restart.load([fired, never])
    assert start_after_restart.picture(400, [(1, 399)]) == [fired, never]

    engine = ReminderEngine(0)
    assert engine.picture(200, [(1, 199)]) == []
    engine.changed(replace(fired, status="delivered", repeat=False))
    engine.changed(replace(fired, revision=2))
    assert engine.picture(500, [(1, 499)]) == [replace(fired, revision=2)]


def test_forget_delete_all_engine_drops_only_selected_reminder_state():
    from zen_glasses.reminders.engine import ReminderEngine

    engine = ReminderEngine(0)
    first = pending(1, repeat=True, delivered_at=STAMP)
    second = pending(2, 2, repeat=True, delivered_at=STAMP)
    engine.load([first, second])
    assert engine.picture(300, [(1, 299), (2, 299)]) == [first, second]
    assert engine.begin(first)
    engine.forget(1, (first.id,))
    assert engine._last_confirmed == {2: 300}
    assert engine._ready_again == {second.id}
    assert engine._sending == set()
    engine.finish(first, STAMP)
    assert not engine.begin(first)
    assert engine.picture(301, [(2, 299)]) == [second]
    engine.forget(None, (second.id,))
    assert engine._last_confirmed == {}
    assert engine.picture(302, []) == []


def test_remind_on_person_saved_reminders_follow_creation_order_with_items(tmp_path):
    from zen_glasses.memory.store import MemoryStore
    from zen_glasses.reminders.engine import ReminderEngine

    with MemoryStore(tmp_path) as store:
        item = store.add_entity("Torch", "item")
        person = store.add_entity("Fern", "person")
        first = store.create_reminder(person.id, "Ask about the notes")
        second = store.create_reminder(item.id, "Pick it up")
        engine = ReminderEngine(0)
        engine.load(store.list_reminders("pending"))

        assert engine.picture(0.99, [(item.id, 0), (person.id, 0)]) == []
        assert engine.picture(1, [(item.id, 0), (person.id, 0)]) == [first, second]
        assert engine.begin(first)
        engine.finish(first, STAMP)
        assert engine.picture(2, [(item.id, 0), (person.id, 0)]) == [second]
