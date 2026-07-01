import time

import grpc

from app.logging.logger import AppLogger


class LoggingInterceptor(grpc.ServerInterceptor):
    """Records method/duration for every RPC, mirroring the old Flask
    before_request/after_request hooks. Business failures return
    success=False instead of a non-OK grpc status (see grpc_api/envelope.py),
    so the level is derived from the response's own success/status fields
    rather than the transport status code. Unexpected exceptions are already
    logged at ERROR with a full traceback at the point they're caught inside
    the envelope decorator — this interceptor only adds the summary line, so
    failures are logged at WARN here, not ERROR again.
    """

    def __init__(self, flask_app):
        self.flask_app = flask_app

    def intercept_service(self, continuation, handler_call_details):
        handler = continuation(handler_call_details)
        if handler is None or handler.unary_unary is None:
            return handler

        method = handler_call_details.method
        inner = handler.unary_unary

        def wrapper(request, context):
            start = time.perf_counter()
            response = inner(request, context)
            duration_ms = round((time.perf_counter() - start) * 1000, 2)

            success = getattr(response, "success", True)
            status = getattr(response, "status", "OK")
            level = AppLogger.Level.INFO if success else AppLogger.Level.WARN
            self.flask_app.logger_adapter.log(
                "rpc",
                level=level,
                data={"method": method, "status": status, "duration_ms": duration_ms},
            )
            return response

        return grpc.unary_unary_rpc_method_handler(
            wrapper,
            request_deserializer=handler.request_deserializer,
            response_serializer=handler.response_serializer,
        )
