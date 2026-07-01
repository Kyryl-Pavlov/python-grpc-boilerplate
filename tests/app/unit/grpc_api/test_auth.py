from datetime import UTC, datetime, timedelta
from unittest.mock import MagicMock

import jwt as pyjwt
import pytest

from app.grpc_api.auth import get_token_from_metadata, verify_access_token
from app.grpc_api.errors import AuthExpiredError, AuthInvalidError, AuthMissingError
from app.utils.auth import decode_jwt

SECRET = "test-secret-key-minimum-32-bytes!!!!"
ALGORITHM = "HS256"


def _flask_app(secret=SECRET):
    app = MagicMock()
    app.config = {"JWT_SECRET_KEY": secret, "JWT_ALGORITHM": ALGORITHM}
    return app


def _make_token(sub="user-1", token_type="access", expired=False, secret=SECRET):
    exp = datetime.now(UTC) + (timedelta(seconds=-1) if expired else timedelta(hours=1))
    payload = {"sub": sub, "type": token_type, "exp": exp}
    return pyjwt.encode(payload, secret, algorithm=ALGORITHM)


class FakeContext:
    def __init__(self, token=None):
        self._md = [("authorization", f"Bearer {token}")] if token else []

    def invocation_metadata(self):
        return self._md


def test_get_token_from_metadata_missing():
    assert get_token_from_metadata(FakeContext()) is None


def test_get_token_from_metadata_bearer_prefix():
    assert get_token_from_metadata(FakeContext(token="abc")) == "abc"


def test_verify_access_token_missing():
    with pytest.raises(AuthMissingError):
        verify_access_token(_flask_app(), FakeContext())


def test_verify_access_token_expired():
    token = _make_token(expired=True)
    with pytest.raises(AuthExpiredError):
        verify_access_token(_flask_app(), FakeContext(token=token))


def test_verify_access_token_invalid_signature():
    token = _make_token(secret="wrong-secret")
    with pytest.raises(AuthInvalidError):
        verify_access_token(_flask_app(), FakeContext(token=token))


def test_verify_access_token_wrong_type():
    token = _make_token(token_type="refresh")
    with pytest.raises(AuthInvalidError):
        verify_access_token(_flask_app(), FakeContext(token=token))


def test_verify_access_token_valid():
    token = _make_token(sub="user-42")
    user_id = verify_access_token(_flask_app(), FakeContext(token=token))
    assert user_id == "user-42"


def test_decode_jwt_refresh_type():
    token = _make_token(token_type="refresh")
    user_id = decode_jwt(_flask_app(), token, token_type="refresh")
    assert user_id == "user-1"
