import uuid
from io import BytesIO

from app_pb2 import GetMediaUrlData, UploadMediaData

import app.services.aws_s3_service as s3
from app.extensions import db
from app.grpc_api.auth import verify_access_token
from app.logging.logger import AppLogger
from app.models.media import Media

from ..errors import InternalError, NotFoundError, ValidationError

ALLOWED_EXTENSIONS = {"jpg", "jpeg", "png", "gif", "webp", "pdf", "mp4", "mov"}


def allowed_file(filename: str) -> bool:
    return "." in filename and filename.rsplit(".", 1)[1].lower() in ALLOWED_EXTENSIONS


def upload_media(flask_app, context, filename, file_data, content_type):
    user_id = verify_access_token(flask_app, context)

    if not filename:
        raise ValidationError("Filename is required")

    if not allowed_file(filename):
        allowed = ", ".join(sorted(ALLOWED_EXTENSIONS))
        raise ValidationError(f"File type not allowed. Permitted: {allowed}")

    with flask_app.app_context():
        try:
            s3_key = s3.upload_file(BytesIO(file_data), user_id, filename)
        except Exception as e:
            flask_app.logger_adapter.log(
                "upload_media failed",
                level=AppLogger.Level.ERROR,
                data={"user_id": user_id},
                exc=e,
            )
            raise InternalError("File upload failed") from e

        try:
            record = Media(user_id=uuid.UUID(user_id), content_key=s3_key)
            db.session.add(record)
            db.session.commit()
        except Exception:
            db.session.rollback()
            raise InternalError("Failed to save file record") from None

        try:
            signed_url = s3.get_presigned_url(s3_key)
        except Exception:
            raise InternalError("Failed to generate URL") from None

        return UploadMediaData(media_id=str(record.id), url=signed_url, expires_in=3600)


def get_media_url(flask_app, context, media_id):
    user_id = verify_access_token(flask_app, context)

    with flask_app.app_context():
        try:
            record = db.session.get(Media, uuid.UUID(media_id))
        except ValueError:
            raise ValidationError("Invalid media ID") from None

        if not record or str(record.user_id) != user_id:
            raise NotFoundError()

        try:
            return GetMediaUrlData(
                media_id=str(record.id),
                url=s3.get_presigned_url(record.content_key),
                expires_in=3600,
            )
        except Exception:
            raise InternalError("Failed to generate URL") from None
