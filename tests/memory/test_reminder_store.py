from datetime import UTC, datetime, timedelta

import pytest

from zen_glasses.memory.store import MemoryStore, utc_text

START = datetime(2026, 11, 29, 8, 12, tzinfo=UTC)


def test_remind_on_item_store_lifecycle(tmp_path):
    with MemoryStore(tmp_path, clock=lambda: START) as store:
        item = store.add_entity("Charger", "item")
        first = store.create_reminder(item.id, "  Pack it  ")
        second = store.create_reminder(item.id, "Check it", repeat=True)
        assert (first.text, first.repeat, first.status, first.created_at, first.delivered_at) == (
            "Pack it",
            False,
            "pending",
            utc_text(START),
            None,
        )
        assert store.list_reminders("pending") == [first, second]
        edited = store.patch_reminder(first.id, text="Bring it", status="dismissed")
        assert edited.revision == first.revision + 1
        assert store.list_reminders() == [edited, second]
        assert store.list_reminders("dismissed") == [edited]
        assert not store.save_delivery(first.id, first.revision, utc_text(START))
        assert store.delete_reminder(first.id)
        assert not store.delete_reminder(first.id)
        assert store.patch_reminder(first.id, repeat=True) is None
        assert store.list_reminders() == [second]


def test_remind_fire_store_repeat_reset_and_status_precedence(tmp_path):
    with MemoryStore(tmp_path, clock=lambda: START) as store:
        item = store.add_entity("Charger", "item")
        original = store.create_reminder(item.id, "Pack it")
        first = utc_text(START)
        later = utc_text(START + timedelta(minutes=6))
        assert store.save_delivery(original.id, original.revision, first)
        (delivered,) = store.list_reminders("delivered")
        assert delivered.revision == original.revision
        assert delivered.delivered_at == first
        repeating = store.patch_reminder(delivered.id, repeat=True)
        assert (repeating.status, repeating.delivered_at) == ("pending", first)
        assert store.save_delivery(repeating.id, repeating.revision, first)
        assert store.save_delivery(repeating.id, repeating.revision, later)
        once = store.patch_reminder(repeating.id, repeat=False)
        assert (once.status, once.delivered_at) == ("delivered", later)
        explicit = store.patch_reminder(once.id, repeat=True, status="cancelled")
        assert (explicit.status, explicit.delivered_at) == ("cancelled", later)
        pending = store.patch_reminder(explicit.id, status="pending")
        assert pending.delivered_at is None
        assert store.save_delivery(pending.id, pending.revision, first)
        reset = store.patch_reminder(pending.id, status="pending")
        assert reset.delivered_at is None
        assert not store.save_delivery(pending.id, pending.revision, first)
        assert store.save_delivery(reset.id, reset.revision, later)
        dismissed = store.patch_reminder(reset.id, repeat=False, status="dismissed")
        assert (dismissed.status, dismissed.delivered_at) == ("dismissed", later)


def test_remind_on_person_store_accepts_person_and_rejects_missing_entity(tmp_path):
    with MemoryStore(tmp_path) as store:
        assert store.create_reminder(1, "Pack it") is None
        person = store.add_entity("Example", "person")
        reminder = store.create_reminder(person.id, "Pack it")
        assert reminder.entity_id == person.id
        assert store.list_reminders() == [reminder]


def test_remind_on_person_store_persists_valid_text_and_still_checks_limits(tmp_path):
    with MemoryStore(tmp_path, clock=lambda: START) as store:
        person = store.add_entity("Example", "person")
        reminder = store.create_reminder(person.id, "  " + "a" * 280 + "  ", repeat=True)
        for text in (" ", "a" * 281, "Private\ntext"):
            with pytest.raises(ValueError):
                store.create_reminder(person.id, text)
    with MemoryStore(tmp_path, clock=lambda: START) as reopened:
        assert reopened.list_reminders("pending") == [reminder]
        assert reminder.text == "a" * 280 and reminder.repeat
