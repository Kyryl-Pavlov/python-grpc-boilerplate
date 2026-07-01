from concurrent import futures
from unittest.mock import patch

import app_pb2
import app_pb2_grpc
import bcrypt as _bcrypt
import grpc
import pytest
from sqlalchemy.pool import StaticPool


@pytest.fixture(scope="session", autouse=True)
def fast_bcrypt():
    _real_gensalt = _bcrypt.gensalt
    with patch(
        "app.models.user.bcrypt.gensalt",
        side_effect=lambda rounds=12: _real_gensalt(rounds=4),
    ):
        yield


@pytest.fixture(scope="session")
def app(fast_bcrypt):
    from app import create_app
    from app.extensions import db as _db

    flask_app = create_app("testing")
    flask_app.config.update(
        {
            "SQLALCHEMY_DATABASE_URI": "sqlite:///:memory:",
            "SQLALCHEMY_ENGINE_OPTIONS": {
                "connect_args": {"check_same_thread": False},
                "poolclass": StaticPool,
            },
            "JWT_SECRET_KEY": "test-jwt-secret-key-minimum-32-bytes!!",
            "SECRET_KEY": "test-secret-key-minimum-32-bytes!!!!",
            "REDIS_URL": None,
        }
    )

    with flask_app.app_context():
        _db.create_all()
        yield flask_app
        _db.drop_all()


@pytest.fixture(autouse=True)
def clean_tables(app):
    from app.extensions import db

    yield
    with app.app_context():
        for table in reversed(db.metadata.sorted_tables):
            db.session.execute(table.delete())
        db.session.commit()


@pytest.fixture(scope="session")
def grpc_server(app):
    """In-process gRPC server bound to the same Flask app used by the rest of
    the suite — mirrors how grpc_server.py wires things in production, minus
    the metrics HTTP server (not needed for tests).
    """
    from app.grpc_api.interceptors.logging_interceptor import LoggingInterceptor
    from app.grpc_api.interceptors.metrics_interceptor import MetricsInterceptor
    from app.grpc_api.server import build_servicer

    server = grpc.server(
        futures.ThreadPoolExecutor(max_workers=10),
        interceptors=[LoggingInterceptor(app), MetricsInterceptor()],
    )
    app_pb2_grpc.add_AppServiceServicer_to_server(build_servicer(app), server)
    port = server.add_insecure_port("127.0.0.1:0")
    server.start()
    yield port
    server.stop(grace=None)


@pytest.fixture(scope="session")
def stub(grpc_server):
    channel = grpc.insecure_channel(f"127.0.0.1:{grpc_server}")
    grpc.channel_ready_future(channel).result(timeout=5)
    yield app_pb2_grpc.AppServiceStub(channel)
    channel.close()


def auth_metadata(access_token):
    return [("authorization", f"Bearer {access_token}")] if access_token else []


@pytest.fixture
def registered_user(stub):
    email, password = "user@example.com", "Pass123!"
    stub.Register(app_pb2.RegisterRequest(email=email, password=password))
    return {"email": email, "password": password}


@pytest.fixture
def access_token(stub, registered_user):
    r = stub.Login(
        app_pb2.LoginRequest(
            email=registered_user["email"], password=registered_user["password"]
        )
    )
    return r.data.access_token


@pytest.fixture
def refresh_token(stub, registered_user):
    r = stub.Login(
        app_pb2.LoginRequest(
            email=registered_user["email"], password=registered_user["password"]
        )
    )
    return r.data.refresh_token


@pytest.fixture
def mock_cache(app):
    from unittest.mock import MagicMock

    m = MagicMock()
    app.cache = m
    yield m
    app.cache = None
