import json
import time
from collections.abc import Callable
from datetime import UTC, datetime
from typing import Any

import httpx

from tests.conftest import client_for
from tests.test_webhook_signatures import (
    LOGTO_SECRET,
    STRIPE_SECRET,
    SVIX_SECRET,
    logto_sig,
    stripe_header,
    svix_sig,
)


def stripe_body(event_id: str) -> bytes:
    return json.dumps({"id": event_id, "object": "event", "type": "ping"}).encode()


async def post(client: httpx.AsyncClient, path: str, body: bytes, headers: dict[str, str]) -> httpx.Response:
    return await client.post(path, content=body, headers={"content-type": "application/json", **headers})


def svix_headers(msg_id: str, body: bytes, ts: int | None = None) -> dict[str, str]:
    ts = int(time.time()) if ts is None else ts
    return {
        "svix-id": msg_id,
        "svix-timestamp": str(ts),
        "svix-signature": svix_sig(SVIX_SECRET, msg_id, ts, body),
    }


async def test_routes_do_not_exist_without_a_secret(client: httpx.AsyncClient) -> None:
    assert (await post(client, "/webhooks/clerk", b"{}", {})).status_code == 404
    assert (await post(client, "/webhooks/logto", b"{}", {})).status_code == 404
    assert (await post(client, "/webhooks/stripe", b"{}", {})).status_code == 404


async def test_clerk_accepts_then_rejects_a_replay(app_factory: Callable[..., Any]) -> None:
    app = app_factory(webhook_clerk_secret=SVIX_SECRET)
    body = b'{"type":"user.created","data":{"id":"user_1"}}'
    async with client_for(app) as c:
        h = svix_headers("msg_replay_1", body)
        ok = await post(c, "/webhooks/clerk", body, h)
        assert ok.status_code == 200
        assert ok.json() == {"data": {"status": "accepted"}}
        replay = await post(c, "/webhooks/clerk", body, h)
        assert replay.status_code == 200  # acknowledged, not processed again
        assert replay.json() == {"data": {"status": "duplicate"}}


async def test_clerk_refusals(app_factory: Callable[..., Any]) -> None:
    app = app_factory(webhook_clerk_secret=SVIX_SECRET)
    body = b'{"type":"user.created"}'
    async with client_for(app) as c:
        assert (await post(c, "/webhooks/clerk", body, {})).status_code == 400
        h = svix_headers("msg_refuse_1", body)
        assert (await post(c, "/webhooks/clerk", body + b" ", h)).status_code == 401  # tampered
        stale = svix_headers("msg_refuse_2", body, int(time.time()) - 1000)
        assert (await post(c, "/webhooks/clerk", body, stale)).status_code == 401
        future = svix_headers("msg_refuse_3", body, int(time.time()) + 1000)
        assert (await post(c, "/webhooks/clerk", body, future)).status_code == 401
        # a refused request claimed nothing: the same id still works once it is signed correctly
        assert (await post(c, "/webhooks/clerk", body, h)).status_code == 200


async def test_stripe_accepts_then_rejects_a_replay(app_factory: Callable[..., Any]) -> None:
    app = app_factory(webhook_stripe_secret=STRIPE_SECRET)
    body = stripe_body("evt_replay_1")
    async with client_for(app) as c:
        h = {"Stripe-Signature": stripe_header(STRIPE_SECRET, int(time.time()), body)}
        assert (await post(c, "/webhooks/stripe", body, h)).status_code == 200
        dup = await post(c, "/webhooks/stripe", body, h)
        assert (dup.status_code, dup.json()["data"]["status"]) == (200, "duplicate")
        assert (await post(c, "/webhooks/stripe", body, {})).status_code == 400
        bad = {"Stripe-Signature": stripe_header("whsec_wrong", int(time.time()), body)}
        assert (await post(c, "/webhooks/stripe", body, bad)).status_code == 401


async def test_stripe_event_without_an_id_is_400_after_verification(app_factory: Callable[..., Any]) -> None:
    app = app_factory(webhook_stripe_secret=STRIPE_SECRET)
    body = b'{"object":"event"}'
    async with client_for(app) as c:
        h = {"Stripe-Signature": stripe_header(STRIPE_SECRET, int(time.time()), body)}
        assert (await post(c, "/webhooks/stripe", body, h)).status_code == 400


async def test_the_same_id_from_two_providers_is_two_events(app_factory: Callable[..., Any]) -> None:
    app = app_factory(webhook_clerk_secret=SVIX_SECRET, webhook_stripe_secret=STRIPE_SECRET)
    body = stripe_body("shared_id_1")
    async with client_for(app) as c:
        sh = {"Stripe-Signature": stripe_header(STRIPE_SECRET, int(time.time()), body)}
        assert (await post(c, "/webhooks/stripe", body, sh)).status_code == 200
        assert (await post(c, "/webhooks/clerk", body, svix_headers("shared_id_1", body))).status_code == 200


def logto_body(delivery_id: object, age: int = 0, **extra: object) -> bytes:
    at = datetime.fromtimestamp(time.time() - age, UTC).isoformat(timespec="milliseconds")
    event: dict[str, object] = {
        "event": "Organization.Membership.Updated",
        "createdAt": at.replace("+00:00", "Z"),
        "organizationId": "org_1",
        "addedUserIds": ["user_1"],
        "hookId": "hook_1",
    }
    if delivery_id is not None:
        event["deliveryId"] = delivery_id
    return json.dumps(event | extra).encode()


def logto_headers(body: bytes, secret: str = LOGTO_SECRET) -> dict[str, str]:
    return {"logto-signature-sha-256": logto_sig(secret, body)}


async def test_logto_accepts_then_rejects_a_replay(app_factory: Callable[..., Any]) -> None:
    app = app_factory(webhook_logto_secret=LOGTO_SECRET)
    body = logto_body("delivery_replay_1")
    async with client_for(app) as c:
        ok = await post(c, "/webhooks/logto", body, logto_headers(body))
        assert (ok.status_code, ok.json()) == (200, {"data": {"status": "accepted"}})
        again = await post(c, "/webhooks/logto", body, logto_headers(body))
        assert (again.status_code, again.json()) == (200, {"data": {"status": "duplicate"}})


async def test_logto_refusals(app_factory: Callable[..., Any]) -> None:
    app = app_factory(webhook_logto_secret=LOGTO_SECRET)
    body = logto_body("delivery_refuse_1")
    async with client_for(app) as c:
        assert (await post(c, "/webhooks/logto", body, {})).status_code == 400
        assert (await post(c, "/webhooks/logto", body + b" ", logto_headers(body))).status_code == 401
        wrong = logto_headers(body, "another-signing-key-0123456789ab")
        assert (await post(c, "/webhooks/logto", body, wrong)).status_code == 401
        # refused requests claimed nothing
        assert (await post(c, "/webhooks/logto", body, logto_headers(body))).status_code == 200


async def test_a_logto_retry_within_a_day_is_accepted_and_an_older_event_is_not(
    app_factory: Callable[..., Any],
) -> None:
    app = app_factory(webhook_logto_secret=LOGTO_SECRET)
    async with client_for(app) as c:
        for name, age, status in (("retry", 23 * 3600, 200), ("old", 26 * 3600, 401), ("future", -3600, 401)):
            body = logto_body(f"delivery_age_{name}", age)
            r = await post(c, "/webhooks/logto", body, logto_headers(body))
            assert r.status_code == status, name


async def test_a_signed_logto_event_that_cannot_be_deduplicated_is_400(
    app_factory: Callable[..., Any],
) -> None:
    app = app_factory(webhook_logto_secret=LOGTO_SECRET)
    bodies = [
        logto_body(None),
        logto_body(""),
        logto_body(7),
        logto_body("x" * 256),
        logto_body("nul\x00id"),
        logto_body("no_time", createdAt=None),
        logto_body("bad_time", createdAt="yesterday"),
        logto_body("naive_time", createdAt="2026-12-26T10:00:00"),
        b"[]",
        b"not json",
        b"\xff\xfe",
    ]
    async with client_for(app) as c:
        for body in bodies:
            r = await post(c, "/webhooks/logto", body, logto_headers(body))
            assert r.status_code == 400, body
            assert r.json()["error"]["code"] == "webhook_event_invalid"
