"""Tests for imouapi.api.ImouAPIClient (no network — uses FakeSession)."""
import hashlib

import pytest

from imouapi.api import ImouAPIClient
from imouapi.exceptions import (
    APIError,
    ConnectionFailed,
    InvalidConfiguration,
    InvalidResponse,
    NotAuthorized,
)

from fakes import FakeResponse, FakeSession, error_response, make_client, ok_response

BASE_URL = "https://openapi.example.test/openapi"


# ---------------------------------------------------------------------------
# Simple getters / setters
# ---------------------------------------------------------------------------


def test_get_set_base_url():
    """base_url is readable and writable."""
    client = make_client()
    assert client.get_base_url() == BASE_URL
    client.set_base_url("https://other.example.test/openapi")
    assert client.get_base_url() == "https://other.example.test/openapi"


def test_get_set_timeout():
    """timeout is readable and writable."""
    client = make_client()
    assert client.get_timeout() == 10  # DEFAULT_TIMEOUT
    client.set_timeout(30)
    assert client.get_timeout() == 30


def test_get_set_session():
    """The aiohttp session is swappable."""
    client = make_client()
    first = client.get_session()
    second = FakeSession()
    client.set_session(second)
    assert client.get_session() is second
    assert first is not second


def test_is_connected_defaults_false():
    """A fresh client is not connected."""
    assert make_client().is_connected() is False


# ---------------------------------------------------------------------------
# Log redaction
# ---------------------------------------------------------------------------


def test_redact_log_message_redacts_sensitive_keys_double_quotes():
    """Sensitive keys are replaced with XXXXXXXXX in double-quoted JSON."""
    client = make_client()
    raw = '{"appId": "secret-app", "sign": "abc", "token": "tk", "accessToken": "at", "playToken": "pt", "thumbUrl": "u", "picUrl": "p", "deviceId": "keep"}'
    redacted = client._redact_log_message(raw)  # noqa: SLF001
    assert "secret-app" not in redacted
    assert "XXXXXXXXX" in redacted
    assert '"deviceId": "keep"' in redacted  # non-sensitive data preserved


def test_redact_log_message_redacts_single_quoted_values():
    """Redaction also works for single-quoted values."""
    client = make_client()
    raw = "{'token': 'secret-token', 'name': 'keep'}"
    redacted = client._redact_log_message(raw)  # noqa: SLF001
    assert "secret-token" not in redacted
    assert "XXXXXXXXX" in redacted
    assert "'name': 'keep'" in redacted


def test_redact_log_message_can_be_disabled():
    """Disabling redaction returns the input unchanged."""
    client = make_client()
    raw = '{"token": "secret"}'
    client.set_redact_log_messages(False)
    assert client._redact_log_message(raw) == raw  # noqa: SLF001


# ---------------------------------------------------------------------------
# async_connect
# ---------------------------------------------------------------------------


async def test_async_connect_success_stores_token_and_marks_connected():
    """A valid accessToken response connects the client."""
    session = FakeSession(
        ok_response({"accessToken": "abc-token", "expireTime": 1234567890})
    )
    client = make_client(session)
    assert await client.async_connect() is True
    assert client.is_connected() is True
    assert client._access_token == "abc-token"  # noqa: SLF001
    # the connect request went to the accessToken endpoint with an empty params dict
    assert session.last_request["url"] == f"{BASE_URL}/accessToken"
    assert session.last_request["json"]["params"] == {}


async def test_async_connect_short_circuits_when_already_connected():
    """connect() is a no-op (no HTTP call) when already connected."""
    session = FakeSession(ok_response({"accessToken": "x", "expireTime": 1}))
    client = make_client(session, connected=True)
    assert await client.async_connect() is True
    assert session.requests == []  # no request made


async def test_async_connect_missing_token_raises_invalid_response():
    """A response without accessToken/expireTime raises InvalidResponse."""
    session = FakeSession(ok_response({}))  # data present but no accessToken
    client = make_client(session)
    with pytest.raises(InvalidResponse):
        await client.async_connect()
    assert client.is_connected() is False


async def test_async_disconnect_clears_state():
    """disconnect() clears the token and connected flag."""
    client = make_client(connected=True)
    assert await client.async_disconnect() is True
    assert client.is_connected() is False
    assert client._access_token is None  # noqa: SLF001


# ---------------------------------------------------------------------------
# _async_call_api: success path and request building
# ---------------------------------------------------------------------------


async def test_successful_call_returns_data_and_builds_signed_body():
    """A code '0' response returns result.data; the body is signed correctly."""
    session = FakeSession(ok_response({"devices": [{"deviceId": "D1"}]}))
    client = make_client(session, connected=True)

    data = await client.async_api_deviceOnline("D1")

    assert data == {"devices": [{"deviceId": "D1"}]}
    body = session.last_request["json"]
    assert session.last_request["url"] == f"{BASE_URL}/deviceOnline"
    # system block carries the signature pieces
    system = body["system"]
    assert system["appId"] == "app-id"
    assert "sign" in system and "time" in system and "nonce" in system
    # the signature is md5 of the documented formula
    expected_sign = hashlib.md5(
        f"time:{system['time']},nonce:{system['nonce']},appSecret:app-secret".encode("utf-8")
    ).hexdigest()
    assert system["sign"] == expected_sign
    # the access token is injected into params when connected
    assert body["params"]["token"] == "tok"
    assert body["params"]["deviceId"] == "D1"


async def test_successful_call_without_token_when_not_connected_connects_first():
    """When not connected, a connect request precedes the real call."""
    # first response: accessToken (for the implicit connect), second: the data
    session = FakeSession(
        [
            ok_response({"accessToken": "tok2", "expireTime": 1}),
            ok_response({"value": 42}),
        ]
    )
    client = make_client(session)  # not connected

    data = await client.async_api_deviceOnline("D1")

    assert data == {"value": 42}
    assert client.is_connected() is True
    # two requests: connect, then the deviceOnline call
    assert [r["url"] for r in session.requests] == [
        f"{BASE_URL}/accessToken",
        f"{BASE_URL}/deviceOnline",
    ]


# ---------------------------------------------------------------------------
# _async_call_api: error mapping
# ---------------------------------------------------------------------------


async def test_op1008_maps_to_invalid_configuration():
    """Result code OP1008 -> InvalidConfiguration."""
    session = FakeSession(error_response("OP1008", "bad creds"))
    client = make_client(session, connected=True)
    with pytest.raises(InvalidConfiguration):
        await client.async_api_deviceOnline("D1")


async def test_sn1001_maps_to_invalid_configuration():
    """Result code SN1001 -> InvalidConfiguration."""
    session = FakeSession(error_response("SN1001", "bad creds"))
    client = make_client(session, connected=True)
    with pytest.raises(InvalidConfiguration):
        await client.async_api_deviceOnline("D1")


async def test_op1009_maps_to_not_authorized():
    """Result code OP1009 -> NotAuthorized."""
    session = FakeSession(error_response("OP1009", "no access"))
    client = make_client(session, connected=True)
    with pytest.raises(NotAuthorized):
        await client.async_api_deviceOnline("D1")


async def test_other_nonzero_code_maps_to_api_error():
    """Any other non-zero code -> APIError."""
    session = FakeSession(error_response("XYZ999", "weird"))
    client = make_client(session, connected=True)
    with pytest.raises(APIError):
        await client.async_api_deviceOnline("D1")


async def test_tk1002_triggers_reconnect_and_retry():
    """An expired-token (TK1002) response triggers reconnect then a successful retry."""
    # 1) first call returns TK1002, 2) reconnect's accessToken call, 3) retried call returns data
    session = FakeSession(
        [
            error_response("TK1002", "token expired"),
            ok_response({"accessToken": "new-token", "expireTime": 1}),
            ok_response({"recovered": True}),
        ]
    )
    client = make_client(session, connected=True)

    data = await client.async_api_deviceOnline("D1")

    assert data == {"recovered": True}
    assert client._access_token == "new-token"  # noqa: SLF001
    # accessToken (reconnect) + deviceOnline (retry) after the initial failed deviceOnline
    urls = [r["url"] for r in session.requests]
    assert urls == [
        f"{BASE_URL}/deviceOnline",
        f"{BASE_URL}/accessToken",
        f"{BASE_URL}/deviceOnline",
    ]


async def test_non_200_status_raises_api_error():
    """A non-200 HTTP status raises APIError."""
    session = FakeSession(FakeResponse(status=500, payload={"result": {"code": "0", "msg": ""}}))
    client = make_client(session, connected=True)
    with pytest.raises(APIError):
        await client.async_api_deviceOnline("D1")


async def test_malformed_json_raises_invalid_response():
    """A response body that isn't JSON raises InvalidResponse."""
    session = FakeSession(FakeResponse(status=200, text="not json{"))
    client = make_client(session, connected=True)
    with pytest.raises(InvalidResponse):
        await client.async_api_deviceOnline("D1")


async def test_missing_result_block_raises_invalid_response():
    """A response without a result block raises InvalidResponse."""
    session = FakeSession(FakeResponse(payload={"unrelated": True}))
    client = make_client(session, connected=True)
    with pytest.raises(InvalidResponse):
        await client.async_api_deviceOnline("D1")


async def test_transport_error_raises_connection_failed():
    """A transport-level exception from the session raises ConnectionFailed."""
    session = FakeSession(raise_on_request=OSError("network down"))
    client = make_client(session, connected=True)
    with pytest.raises(ConnectionFailed):
        await client.async_api_deviceOnline("D1")


# ---------------------------------------------------------------------------
# PTZ / profile input validation (pure, before any HTTP call)
# ---------------------------------------------------------------------------


async def test_control_location_ptz_valid_builds_payload():
    """In-range h/v/z builds a correct payload and succeeds."""
    session = FakeSession(ok_response({"ok": True}))
    client = make_client(session, connected=True)
    await client.async_api_controlLocationPTZ("D1", 0.5, -0.5, 0.25)
    params = session.last_request["json"]["params"]
    assert params["deviceId"] == "D1"
    assert params["channelId"] == "0"
    assert params["h"] == 0.5
    assert params["v"] == -0.5
    assert params["z"] == 0.25


async def test_control_location_ptz_out_of_range_raises():
    """h or v outside [-1, 1] raises APIError without hitting the network."""
    client = make_client(connected=True)
    with pytest.raises(APIError):
        await client.async_api_controlLocationPTZ("D1", 2.0, 0.0, 0.0)
    with pytest.raises(APIError):
        await client.async_api_controlLocationPTZ("D1", 0.0, -2.0, 0.0)
    with pytest.raises(APIError):
        await client.async_api_controlLocationPTZ("D1", 0.0, 0.0, 1.5)


async def test_control_location_ptz_non_float_raises():
    """Non-numeric h/v/z raises APIError."""
    client = make_client(connected=True)
    with pytest.raises(APIError):
        await client.async_api_controlLocationPTZ("D1", "abc", 0.0, 0.0)


async def test_control_move_ptz_invalid_operation_raises():
    """An unknown PTZ operation raises APIError."""
    client = make_client(connected=True)
    with pytest.raises(APIError):
        await client.async_api_controlMovePTZ("D1", "diagonal", 1)


async def test_control_move_ptz_uppercases_and_maps_operation():
    """A lowercase valid operation is uppercased and mapped to its numeric code."""
    session = FakeSession(ok_response({"ok": True}))
    client = make_client(session, connected=True)
    await client.async_api_controlMovePTZ("D1", "up", 2)
    params = session.last_request["json"]["params"]
    assert params["operation"] == "0"  # PTZ_OPERATIONS["UP"] == 0, stringified
    assert params["duration"] == "2"


async def test_bind_device_live_invalid_profile_raises():
    """A profile other than HD/SD raises APIError."""
    client = make_client(connected=True)
    with pytest.raises(APIError):
        await client.async_api_bindDeviceLive("D1", "4K")


async def test_bind_device_live_sets_stream_id_for_hd_and_sd():
    """HD maps to streamId 0, SD to streamId 1."""
    for profile, expected in (("HD", 0), ("SD", 1)):
        session = FakeSession(ok_response({"ok": True}))
        client = make_client(session, connected=True)
        await client.async_api_bindDeviceLive("D1", profile.lower())  # case-insensitive
        assert session.last_request["json"]["params"]["streamId"] == expected