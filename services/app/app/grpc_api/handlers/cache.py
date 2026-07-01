from app_pb2 import CachePingData, CacheTestData

from app.grpc_api.auth import verify_access_token
from app.logging.logger import AppLogger

from ..errors import InternalError, ValidationError


def cache_ping(flask_app, context):
    with flask_app.app_context():
        cache = flask_app.cache
        return CachePingData(available=bool(cache and cache.ping()))


def cache_test(flask_app, context, key, value):
    verify_access_token(flask_app, context)

    if not key or not value:
        raise ValidationError("Key and value are required")

    with flask_app.app_context():
        cache = flask_app.cache
        if not cache:
            raise InternalError("Cache is not configured")

        try:
            cache.set(key, value, ttl=60)
            stored = cache.get(key)
            remaining_ttl = cache.ttl(key)
            cache.delete(key)
        except Exception as e:
            flask_app.logger_adapter.log(
                "cache_test failed", level=AppLogger.Level.ERROR, exc=e
            )
            raise InternalError("Cache operation failed") from e

        data = CacheTestData(matched=stored == value, key=key, ttl=remaining_ttl)
        if stored is not None:
            data.stored_value = str(stored)
        return data
