import time

import grpc
from prometheus_client import Counter, Histogram

RPC_COUNT = Counter("grpc_requests_total", "Total gRPC requests", ["method", "status"])
RPC_LATENCY = Histogram(
    "grpc_request_duration_seconds", "gRPC request duration", ["method"]
)


class MetricsInterceptor(grpc.ServerInterceptor):
    def intercept_service(self, continuation, handler_call_details):
        handler = continuation(handler_call_details)
        if handler is None or handler.unary_unary is None:
            return handler

        method = handler_call_details.method
        inner = handler.unary_unary

        def wrapper(request, context):
            start = time.perf_counter()
            response = inner(request, context)
            RPC_LATENCY.labels(method=method).observe(time.perf_counter() - start)
            status = getattr(response, "status", "OK")
            RPC_COUNT.labels(method=method, status=status).inc()
            return response

        return grpc.unary_unary_rpc_method_handler(
            wrapper,
            request_deserializer=handler.request_deserializer,
            response_serializer=handler.response_serializer,
        )
