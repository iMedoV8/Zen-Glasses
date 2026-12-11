import asyncio
import json

import pytest

from zen_glasses.memory.store import utc_text

PATH = "/api/reminders"


def check(response, status, error=None):
    assert response.status_code == status
    assert response.headers["cache-control"] == "no-store"
    if error:
        assert response.json()["error"]["code"] == error


def test_remind_on_item_routes_work_without_recognition(reminder_brain):
    brain = reminder_brain
    brain.build(recognition=False)

    async def run():
        async with brain.app.router.lifespan_context(brain.app), brain.client() as client:
            for method, path in (
                ("GET", PATH),
                ("POST", PATH),
                ("PATCH", PATH + "/1"),
                ("DELETE", PATH + "/1"),
            ):
                check(await client.request(method, path), 401, "NOT_PAIRED")
            body = {"entity_id": brain.item.id, "text": "  Pack it 🔌  "}
            response = await client.post(PATH, json=body, headers=brain.auth)
            check(response, 201)
            row = response.json()
            assert row == {
                "id": row["id"],
                "entity_id": brain.item.id,
                "text": "Pack it 🔌",
                "repeat": False,
                "status": "pending",
                "created_at": utc_text(brain.wall),
                "delivered_at": None,
            }
            url = f"{PATH}/{row['id']}"
            check(await client.post(PATH, json={**body, "text": "Second"}, headers=brain.auth), 201)
            response = await client.get(PATH, headers=brain.auth)
            check(response, 200)
            assert [entry["text"] for entry in response.json()["reminders"]] == ["Pack it 🔌", "Second"]
            response = await client.patch(
                url, json={"repeat": True, "text": " Now ", "status": "dismissed"}, headers=brain.auth
            )
            check(response, 200)
            edited = {**row, "repeat": True, "text": "Now", "status": "dismissed"}
            assert response.json() == edited
            response = await client.get(PATH, params={"status": "dismissed"}, headers=brain.auth)
            check(response, 200)
            assert response.json() == {"reminders": [edited]}
            response = await client.delete(url, headers=brain.auth)
            check(response, 204)
            assert response.content == b""
            check(await client.delete(url, headers=brain.auth), 404, "ENTITY_NOT_FOUND")
            check(
                await client.patch(url, json={"text": "Missing"}, headers=brain.auth), 404, "ENTITY_NOT_FOUND"
            )

    asyncio.run(run())


def test_reminder_routes_bound_ids_and_accept_people(reminder_brain):
    brain = reminder_brain
    person = brain.store.add_entity("Example person", "person")
    large = 2**63 - 1
    brain.store._db.execute(
        "INSERT INTO entity (id, name, name_key, type) VALUES (?, 'Large', 'large', 'item')", (large,)
    )
    brain.build(recognition=False)

    async def run():
        async with brain.app.router.lifespan_context(brain.app), brain.client() as client:
            for value in (True, str(brain.item.id), 1.0, None, 0, -1, 2**63):
                response = await client.post(
                    PATH, json={"entity_id": value, "text": "Hi"}, headers=brain.auth
                )
                check(response, 422, "VALIDATION_ERROR")
            for value, code, error in (
                (person.id, 201, None),
                (999, 404, "ENTITY_NOT_FOUND"),
                (large, 201, None),
            ):
                response = await client.post(
                    PATH, json={"entity_id": value, "text": "Hi"}, headers=brain.auth
                )
                check(response, code, error)
                if value == person.id:
                    row = response.json()
                    assert row == {
                        "id": row["id"],
                        "entity_id": person.id,
                        "text": "Hi",
                        "repeat": False,
                        "status": "pending",
                        "created_at": utc_text(brain.wall),
                        "delivered_at": None,
                    }
            assert response.json()["entity_id"] == large

            for part in ("true", "1.0", "1e0", '"1"', "0", "-1", str(2**63), "1" * 100):
                url = f"{PATH}/{part}"
                check(
                    await client.patch(url, json={"text": "Hi"}, headers=brain.auth), 422, "VALIDATION_ERROR"
                )
                check(await client.delete(url, headers=brain.auth), 422, "VALIDATION_ERROR")
            check(await client.delete(f"{PATH}/{large}", headers=brain.auth), 404, "ENTITY_NOT_FOUND")

    asyncio.run(run())


@pytest.mark.parametrize(
    ("missing", "status", "message"),
    [
        (True, 404, "No item or person has that ID."),
        (False, 422, "Check the reminder fields."),
    ],
)
def test_remind_on_person_create_errors_are_generic(
    reminder_brain, monkeypatch, caplog, missing, status, message
):
    brain = reminder_brain
    person = brain.store.add_entity("Private person", "person")
    brain.build(recognition=False)

    def fail(*args):
        raise ValueError("Private reminder details")

    if not missing:
        monkeypatch.setattr(brain.store, "create_reminder", fail)

    async def run():
        async with brain.app.router.lifespan_context(brain.app), brain.client() as client:
            response = await client.post(
                PATH, json={"entity_id": 999 if missing else person.id, "text": "Hi"}, headers=brain.auth
            )
            check(response, status, "ENTITY_NOT_FOUND" if missing else "VALIDATION_ERROR")
            assert response.json()["error"]["message"] == message
            assert "Private" not in response.text

    asyncio.run(run())
    assert "Private" not in caplog.text


@pytest.mark.parametrize("method", ["POST", "PATCH"])
def test_remind_on_item_invalid_text_null_or_extra_fields_returns_generic_error(
    reminder_brain, caplog, method
):
    brain = reminder_brain
    row = brain.store.create_reminder(brain.item.id, "Private reminder")
    brain.build(recognition=False)
    bad_text = [None, 1, " ", "\tPrivate reminder", "Private reminder\x7f", "\ud800", "é" * 281]

    async def run():
        async with brain.app.router.lifespan_context(brain.app), brain.client() as client:
            if method == "POST":
                url = PATH
                valid = {"entity_id": brain.item.id, "text": "Example"}
                invalid = [{"repeat": True}, {"repeat": "false"}, {"repeat": 1}, {"status": "pending"}]
                # The first body omits both required fields.
                check(
                    await client.post(url, json=invalid.pop(0), headers=brain.auth), 422, "VALIDATION_ERROR"
                )
            else:
                url = f"{PATH}/{row.id}"
                valid = {}
                invalid = [{}, {"status": None}, {"status": "delivered"}, {"entity_id": brain.item.id}]
            for body in [
                *invalid,
                {"repeat": None},
                {"extra": "Private reminder"},
                *({"text": value} for value in bad_text),
            ]:
                response = await client.request(
                    method,
                    url,
                    content=json.dumps({**valid, **body}),
                    headers={**brain.auth, "Content-Type": "application/json"},
                )
                check(response, 422, "VALIDATION_ERROR")
                assert "Private" not in response.text
            response = await client.request(
                method, url, json={**valid, "text": " " + "é" * 280 + " "}, headers=brain.auth
            )
            check(response, 201 if method == "POST" else 200)
            assert response.json()["text"] == "é" * 280
            check(await client.get(PATH + "?status=waiting", headers=brain.auth), 422, "VALIDATION_ERROR")

    asyncio.run(run())
    assert "Private" not in caplog.text


def test_reliable_demo_twice_reminder_routes_return_503_in_fake_mode(reminder_brain):
    brain = reminder_brain
    brain.build(mode="fake")

    async def run():
        async with brain.app.router.lifespan_context(brain.app), brain.client() as client:
            for method, path, body in (
                ("GET", PATH, None),
                ("POST", PATH, {"entity_id": 1, "text": "Example"}),
                ("PATCH", PATH + "/1", {"status": "pending"}),
                ("DELETE", PATH + "/1", None),
            ):
                check(
                    await client.request(method, path, json=body, headers=brain.auth), 503, "MODEL_NOT_READY"
                )

    asyncio.run(run())


def test_remind_fire_http_changes_apply_on_the_next_confirmed_picture(reminder_brain):
    brain = reminder_brain
    brain.build()

    async def run():
        async with (
            brain.app.router.lifespan_context(brain.app),
            brain.client() as client,
            brain.socket() as headset,
        ):
            brain.now = 1
            headset.frame(1)
            assert (await headset.receive())["type"] == "detections"
            response = await client.post(
                PATH, json={"entity_id": brain.item.id, "text": "Before"}, headers=brain.auth
            )
            check(response, 201)
            reminder_id = response.json()["id"]
            url = f"{PATH}/{reminder_id}"
            check(await client.patch(url, json={"text": "After"}, headers=brain.auth), 200)
            brain.now = 2
            headset.frame(2)
            assert (await headset.receive())["frame_id"] == 2
            message = await headset.receive()
            assert (message["reminder_id"], message["text"]) == (reminder_id, "After")
            response = await client.patch(url, json={"text": "Keep delivered"}, headers=brain.auth)
            assert response.json()["status"] == "delivered"

    asyncio.run(run())


def test_reliable_demo_twice_reminders_load_even_if_fingerprints_cannot_restore(
    reminder_brain, monkeypatch, caplog
):
    from zen_glasses.api import app

    brain = reminder_brain
    reminder = brain.store.create_reminder(brain.item.id, "Private reminder")
    brain.pipeline.models = {"trained": object()}

    def fail(*args):
        raise OSError("Private item")

    monkeypatch.setattr(app, "restore_items", fail)
    brain.build()

    async def run():
        async with brain.app.router.lifespan_context(brain.app), brain.client() as client:
            response = await client.get(PATH, headers=brain.auth)
            check(response, 200)
            assert response.json()["reminders"][0]["id"] == reminder.id
            assert brain.app.state.reminders.engine.picture(1, [(brain.item.id, 0)]) == [reminder]

    asyncio.run(run())
    assert "OSError" in caplog.text
    assert "Private" not in caplog.text
