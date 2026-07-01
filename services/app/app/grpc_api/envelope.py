import functools

from app.logging.logger import AppLogger

from .errors import ServiceError


def grpc_envelope(response_cls, flask_app):
    """Wraps a servicer method so every RPC returns the same success/message/status/data
    shape — including on error. The handler underneath returns a populated *Data message
    (or None) on success, or raises a ServiceError; this decorator is the only place that
    knows how to fold either outcome into the concrete response_cls for this RPC.
    """

    def decorator(fn):
        @functools.wraps(fn)
        def wrapper(self, request, context):
            try:
                data = fn(self, request, context)
                return response_cls(success=True, message="", status="OK", data=data)
            except ServiceError as e:
                return response_cls(
                    success=False, message=e.message, status=e.status_code
                )
            except Exception as e:
                flask_app.logger_adapter.log(
                    "unhandled grpc error",
                    level=AppLogger.Level.ERROR,
                    data={"method": fn.__name__},
                    exc=e,
                )
                return response_cls(
                    success=False, message="Internal error", status="Server"
                )

        return wrapper

    return decorator
