"""Tests for imouapi.exceptions."""
from imouapi.exceptions import (
    APIError,
    ConnectionFailed,
    DeviceOffline,
    ImouException,
    InvalidConfiguration,
    InvalidResponse,
    NotAuthorized,
    NotConnected,
)


def test_imou_exception_is_an_exception_and_stores_message():
    """The base class is an Exception and keeps its message."""
    err = ImouException("boom")
    assert isinstance(err, Exception)
    assert err.message == "boom"
    assert str(err) == "boom"


def test_base_get_title_is_generic_error():
    """The base exception maps to the generic error translation key."""
    assert ImouException().get_title() == "generic_error"


def test_subclass_get_title_mapping():
    """Each subclass returns its translation key."""
    expected = {
        NotConnected: "not_connected",
        ConnectionFailed: "connection_failed",
        InvalidConfiguration: "invalid_configuration",
        NotAuthorized: "not_authorized",
        APIError: "api_error",
        InvalidResponse: "invalid_reponse",  # note: matches the (mis-spelled) key in en.json
        DeviceOffline: "device_offline",
    }
    for cls, title in expected.items():
        assert cls().get_title() == title


def test_subclasses_inherit_from_imou_exception():
    """All custom exceptions are ImouExceptions (so callers can catch the base)."""
    for cls in (
        NotConnected,
        ConnectionFailed,
        InvalidConfiguration,
        NotAuthorized,
        APIError,
        InvalidResponse,
        DeviceOffline,
    ):
        assert issubclass(cls, ImouException)


def test_to_string_contains_class_name_and_message():
    """to_string() surfaces the class name and the message."""
    err = APIError("something broke")
    rendered = err.to_string()
    assert "APIError" in rendered
    assert "something broke" in rendered