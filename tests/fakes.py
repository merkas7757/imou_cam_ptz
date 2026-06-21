"""Shared fakes for the imou_cam_ptz unit tests (no network, no HA).

The integration's business logic lives in the bundled ``imouapi`` library
(``custom_components/imou_cam_ptz/imouapi/``). The aiohttp client session is
replaced with :class:`FakeSession`, which records outgoing requests and returns
canned :class:`FakeResponse` objects.
"""
import json


class FakeResponse:
    """A minimal stand-in for an aiohttp ClientResponse."""

    def __init__(self, status: int = 200, *, payload: dict | None = None, text: str | None = None) -> None:
        """Build a fake response.

        If ``text`` is given it is returned verbatim (use to simulate malformed
        responses); otherwise ``payload`` is serialized to JSON.
        """
        self.status = status
        self._text = text if text is not None else json.dumps(payload if payload is not None else {})

    async def text(self) -> str:
        """Return the response body (callable multiple times)."""
        return self._text


class FakeSession:
    """A stand-in for an aiohttp ClientSession that records calls.

    Pass either a single :class:`FakeResponse` or a list consumed in order (the
    last response is reused if the list is exhausted). Set ``raise_on_request``
    to make every ``request()`` call raise (simulates a transport error).
    """

    def __init__(self, responses=None, *, raise_on_request: BaseException | None = None) -> None:
        """Store the configured responses / error."""
        if responses is None:
            responses = FakeResponse()
        self._responses = responses if isinstance(responses, list) else [responses]
        self._raise = raise_on_request
        self.requests: list[dict] = []

    async def request(self, method: str, url: str, **kwargs):
        """Record the call and return the next canned response."""
        self.requests.append(
            {
                "method": method,
                "url": url,
                "json": kwargs.get("json"),
                "timeout": kwargs.get("timeout"),
            }
        )
        if self._raise is not None:
            raise self._raise
        if len(self._responses) > 1:
            return self._responses.pop(0)
        return self._responses[0]

    @property
    def last_request(self) -> dict:
        """Return the most recent recorded request."""
        return self.requests[-1]


def make_client(session=None, *, connected: bool = False, token: str = "tok"):
    """Build an ImouAPIClient wired to ``session``, optionally pre-connected.

    Pre-connecting (``connected=True``) sets the internal access token so that
    API calls skip the connection handshake — useful for testing request
    building and error mapping in isolation.
    """
    from imouapi.api import ImouAPIClient

    if session is None:
        session = FakeSession()
    client = ImouAPIClient("https://openapi.example.test/openapi", "app-id", "app-secret", session)
    if connected:
        client._access_token = token  # noqa: SLF001
        client._access_token_expire_time = 9999999999  # noqa: SLF001
        client._connected = True  # noqa: SLF001
    return client


def ok_response(data: dict | None = None) -> FakeResponse:
    """A successful API response wrapping ``data``."""
    return FakeResponse(
        payload={"result": {"code": "0", "msg": "", "data": data if data is not None else {}}}
    )


def error_response(code: str, msg: str = "error", *, data: dict | None = None) -> FakeResponse:
    """An API response with a non-zero result ``code``."""
    result = {"code": code, "msg": msg}
    if data is not None:
        result["data"] = data
    return FakeResponse(payload={"result": result})