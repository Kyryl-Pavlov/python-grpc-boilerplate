from unittest.mock import patch

import app_pb2

from tests.app.integration.conftest import auth_metadata


def test_publish_event_success(stub, access_token):
    with patch("app.services.aws_sqs_service.send_event", return_value="msg-123"):
        r = stub.PublishEvent(
            app_pb2.PublishEventRequest(
                event_type="user.created", payload='{"id": "1"}'
            ),
            metadata=auth_metadata(access_token),
        )
    assert r.success is True
    assert r.data.message_id == "msg-123"


def test_publish_event_no_auth(stub):
    r = stub.PublishEvent(app_pb2.PublishEventRequest(event_type="test", payload="{}"))
    assert r.success is False
    assert r.status == "Client.Auth.Missing"


def test_publish_event_expired_token(stub):
    expired = (
        "eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9"
        ".eyJzdWIiOiJ1c2VyMSIsInR5cGUiOiJhY2Nlc3MiLCJleHAiOjE2MDAwMDAwMDB9"
        ".signature"
    )
    r = stub.PublishEvent(
        app_pb2.PublishEventRequest(event_type="test", payload="{}"),
        metadata=auth_metadata(expired),
    )
    assert r.success is False
    assert r.status in ("Client.Auth.Expired", "Client.Auth.Invalid")


def test_list_events_success(stub, access_token):
    r = stub.ListEvents(
        app_pb2.ListEventsRequest(), metadata=auth_metadata(access_token)
    )
    assert r.success is True
