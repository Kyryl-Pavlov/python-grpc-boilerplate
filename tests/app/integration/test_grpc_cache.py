from unittest.mock import MagicMock

import app_pb2

from tests.app.integration.conftest import auth_metadata


def test_cache_ping_unavailable(stub):
    r = stub.CachePing(app_pb2.CachePingRequest())
    assert r.success is True
    assert r.data.available is False


def test_cache_ping_available(stub, app):
    mock = MagicMock()
    mock.ping.return_value = True
    app.cache = mock
    try:
        r = stub.CachePing(app_pb2.CachePingRequest())
        assert r.success is True
        assert r.data.available is True
    finally:
        app.cache = None


def test_cache_test_success(stub, access_token, app):
    mock = MagicMock()
    mock.get.return_value = "hello"
    mock.ttl.return_value = 59
    app.cache = mock
    try:
        r = stub.CacheTest(
            app_pb2.CacheTestRequest(key="test-key", value="hello"),
            metadata=auth_metadata(access_token),
        )
        assert r.success is True
        assert r.data.stored_value == "hello"
        mock.set.assert_called_once_with("test-key", "hello", ttl=60)
        mock.delete.assert_called_once_with("test-key")
    finally:
        app.cache = None


def test_cache_test_no_auth(stub):
    r = stub.CacheTest(app_pb2.CacheTestRequest(key="k", value="v"))
    assert r.success is False
    assert r.status == "Client.Auth.Missing"


def test_cache_test_not_configured(stub, access_token):
    r = stub.CacheTest(
        app_pb2.CacheTestRequest(key="k", value="v"),
        metadata=auth_metadata(access_token),
    )
    assert r.success is False
    assert r.status == "Server"
