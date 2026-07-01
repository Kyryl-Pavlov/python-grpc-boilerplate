from datetime import UTC, datetime

from app_pb2 import GetHealthData


def get_health(flask_app, context):
    data = GetHealthData(status="ok")
    data.timestamp.FromDatetime(datetime.now(UTC))
    return data
