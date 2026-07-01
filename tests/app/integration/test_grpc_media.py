import uuid
from unittest.mock import patch

import app_pb2

from tests.app.integration.conftest import auth_metadata

_SAMPLE_BYTES = b"fake image bytes"


def test_upload_media_success(stub, access_token):
    with (
        patch(
            "app.services.aws_s3_service.upload_file",
            return_value="media/user/test.jpg",
        ),
        patch(
            "app.services.aws_s3_service.get_presigned_url",
            return_value="https://s3.example.com/test.jpg",
        ),
    ):
        r = stub.UploadMedia(
            app_pb2.UploadMediaRequest(
                filename="test.jpg",
                file_data=_SAMPLE_BYTES,
                content_type="image/jpeg",
            ),
            metadata=auth_metadata(access_token),
        )
    assert r.success is True
    assert r.data.media_id
    assert r.data.url == "https://s3.example.com/test.jpg"


def test_upload_media_disallowed_extension(stub, access_token):
    r = stub.UploadMedia(
        app_pb2.UploadMediaRequest(
            filename="malware.exe",
            file_data=_SAMPLE_BYTES,
            content_type="application/octet-stream",
        ),
        metadata=auth_metadata(access_token),
    )
    assert r.success is False


def test_upload_media_no_auth(stub):
    r = stub.UploadMedia(
        app_pb2.UploadMediaRequest(
            filename="test.jpg", file_data=_SAMPLE_BYTES, content_type="image/jpeg"
        )
    )
    assert r.success is False
    assert r.status == "Client.Auth.Missing"


def test_get_media_url_not_found(stub, access_token):
    r = stub.GetMediaUrl(
        app_pb2.GetMediaUrlRequest(media_id=str(uuid.uuid4())),
        metadata=auth_metadata(access_token),
    )
    assert r.success is False
    assert r.status == "Client.NotFound"
