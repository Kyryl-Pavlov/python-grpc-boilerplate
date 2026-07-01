import json

from app_pb2 import EventItem, ListEventsData, PublishEventData

import app.services.aws_sqs_service as sqs
from app.grpc_api.auth import verify_access_token
from app.logging.logger import AppLogger
from app.models.event import Event

from ..errors import InternalError, ValidationError


def publish_event(flask_app, context, event_type, payload):
    user_id = verify_access_token(flask_app, context)

    if not event_type or not event_type.strip():
        raise ValidationError("Event type is required")

    try:
        payload_dict = json.loads(payload) if payload else {}
    except json.JSONDecodeError:
        raise ValidationError("Payload must be valid JSON") from None

    with flask_app.app_context():
        try:
            message_id = sqs.send_event(event_type.strip(), payload_dict)
        except Exception as e:
            flask_app.logger_adapter.log(
                "publish_event failed",
                level=AppLogger.Level.ERROR,
                data={"user_id": user_id},
                exc=e,
            )
            raise InternalError("Failed to publish event") from e

    return PublishEventData(message_id=message_id)


def list_events(flask_app, context):
    verify_access_token(flask_app, context)

    with flask_app.app_context():
        try:
            rows = Event.query.order_by(Event.created_at.desc()).limit(100).all()
        except Exception as e:
            flask_app.logger_adapter.log(
                "list_events failed", level=AppLogger.Level.ERROR, exc=e
            )
            raise InternalError("Failed to fetch events") from e

        items = []
        for r in rows:
            item = EventItem(
                id=str(r.id),
                sqs_message_id=r.sqs_message_id,
                type=r.type,
                payload=json.dumps(r.payload) if r.payload else "",
                status=r.status,
            )
            item.created_at.FromDatetime(r.created_at)
            if r.processed_at:
                item.processed_at.FromDatetime(r.processed_at)
            items.append(item)

        return ListEventsData(items=items)
