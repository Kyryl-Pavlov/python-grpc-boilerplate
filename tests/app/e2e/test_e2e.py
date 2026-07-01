"""
E2E smoke tests — run against a fully started stack (docker-compose.ci.yml).
Each test hits real Postgres, LocalStack S3/SQS, and Redis through Nginx's
grpc_pass routing. No mocks. Happy paths only — edge cases belong in
integration tests.

Run:
    docker compose -f docker-compose.ci.yml up -d --wait --build
    pytest tests/app/e2e/
    docker compose -f docker-compose.ci.yml down
"""

import app_pb2

from tests.app.e2e.conftest import auth_metadata


def test_health_check(stub):
    r = stub.GetHealth(app_pb2.GetHealthRequest())
    assert r.success is True
    assert r.data.status == "ok"
    assert r.data.HasField("timestamp")


def test_register_and_login(stub):
    r = stub.Register(
        app_pb2.RegisterRequest(email="smoke@ci-test.internal", password="Smoke1!")
    )
    assert r.success is True

    r2 = stub.Login(
        app_pb2.LoginRequest(email="smoke@ci-test.internal", password="Smoke1!")
    )
    assert r2.success is True
    assert r2.data.access_token
    assert r2.data.refresh_token


def test_authenticated_list_events(stub, access_token):
    r = stub.ListEvents(
        app_pb2.ListEventsRequest(), metadata=auth_metadata(access_token)
    )
    assert r.success is True


def test_publish_event(stub, access_token):
    r = stub.PublishEvent(
        app_pb2.PublishEventRequest(event_type="e2e.smoke", payload='{"source": "ci"}'),
        metadata=auth_metadata(access_token),
    )
    assert r.success is True
    assert r.data.message_id


def test_media_upload_and_get_url(stub, access_token):
    r = stub.UploadMedia(
        app_pb2.UploadMediaRequest(
            filename="e2e.png",
            file_data=b"e2e smoke content",
            content_type="image/png",
        ),
        metadata=auth_metadata(access_token),
    )
    assert r.success is True
    assert r.data.media_id
    assert r.data.url

    r2 = stub.GetMediaUrl(
        app_pb2.GetMediaUrlRequest(media_id=r.data.media_id),
        metadata=auth_metadata(access_token),
    )
    assert r2.success is True
    assert r2.data.url
