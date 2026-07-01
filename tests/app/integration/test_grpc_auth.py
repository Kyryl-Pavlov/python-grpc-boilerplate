import app_pb2


def test_register_success(stub):
    r = stub.Register(
        app_pb2.RegisterRequest(email="new@example.com", password="Pass123!")
    )
    assert r.success is True
    assert r.data.user_id


def test_register_duplicate_email(stub):
    stub.Register(app_pb2.RegisterRequest(email="dup@example.com", password="Pass123!"))
    r = stub.Register(
        app_pb2.RegisterRequest(email="dup@example.com", password="Pass123!")
    )
    assert r.success is False
    assert r.status == "Client.AlreadyExists"
    assert "already registered" in r.message.lower()


def test_login_success(stub):
    stub.Register(
        app_pb2.RegisterRequest(email="login@example.com", password="Pass123!")
    )
    r = stub.Login(app_pb2.LoginRequest(email="login@example.com", password="Pass123!"))
    assert r.success is True
    assert r.data.access_token
    assert r.data.refresh_token


def test_login_invalid_credentials(stub):
    r = stub.Login(app_pb2.LoginRequest(email="nobody@example.com", password="wrong"))
    assert r.success is False
    assert r.status == "Client.Auth.Invalid"


def test_refresh_token_success(stub):
    stub.Register(app_pb2.RegisterRequest(email="ref@example.com", password="Pass123!"))
    login = stub.Login(
        app_pb2.LoginRequest(email="ref@example.com", password="Pass123!")
    )

    r = stub.RefreshToken(
        app_pb2.RefreshTokenRequest(refresh_token=login.data.refresh_token)
    )
    assert r.success is True
    assert r.data.access_token


def test_refresh_token_wrong_type(stub, access_token):
    r = stub.RefreshToken(app_pb2.RefreshTokenRequest(refresh_token=access_token))
    assert r.success is False
    assert r.status == "Client.Auth.Invalid"
