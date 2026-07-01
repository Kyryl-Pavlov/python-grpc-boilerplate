import os
import signal
from concurrent import futures

import app_pb2
import app_pb2_grpc
import grpc
from grpc_health.v1 import health, health_pb2, health_pb2_grpc
from prometheus_client import start_http_server

from app import create_app
from app.grpc_api.interceptors.logging_interceptor import LoggingInterceptor
from app.grpc_api.interceptors.metrics_interceptor import MetricsInterceptor
from app.grpc_api.server import build_servicer

MAX_MESSAGE_LENGTH = 50 * 1024 * 1024  # 50 MB — gRPC-native equivalent of the old
# Flask MAX_CONTENT_LENGTH upload cap (see CLAUDE.md Security Measures table).


def main():
    flask_app = create_app(os.environ.get("FLASK_ENV", "production"))

    start_http_server(flask_app.config["METRICS_PORT"])

    server = grpc.server(
        futures.ThreadPoolExecutor(max_workers=flask_app.config["GRPC_MAX_WORKERS"]),
        interceptors=[
            LoggingInterceptor(flask_app),
            MetricsInterceptor(),
        ],
        options=[
            ("grpc.max_receive_message_length", MAX_MESSAGE_LENGTH),
            ("grpc.max_send_message_length", MAX_MESSAGE_LENGTH),
        ],
    )

    app_pb2_grpc.add_AppServiceServicer_to_server(build_servicer(flask_app), server)

    health_servicer = health.HealthServicer()
    health_pb2_grpc.add_HealthServicer_to_server(health_servicer, server)
    health_servicer.set("", health_pb2.HealthCheckResponse.SERVING)
    health_servicer.set("app.v1.AppService", health_pb2.HealthCheckResponse.SERVING)

    if flask_app.config.get("DEBUG"):
        from grpc_reflection.v1alpha import reflection

        service_names = (
            app_pb2.DESCRIPTOR.services_by_name["AppService"].full_name,
            health_pb2.DESCRIPTOR.services_by_name["Health"].full_name,
            reflection.SERVICE_NAME,
        )
        reflection.enable_server_reflection(service_names, server)

    port = flask_app.config["GRPC_PORT"]
    server.add_insecure_port(f"0.0.0.0:{port}")
    server.start()
    flask_app.logger_adapter.log(
        "grpc server started",
        data={"port": port, "metrics_port": flask_app.config["METRICS_PORT"]},
    )

    def handle_sigterm(*_):
        flask_app.logger_adapter.log("grpc server stopping")
        server.stop(grace=10)

    signal.signal(signal.SIGTERM, handle_sigterm)
    signal.signal(signal.SIGINT, handle_sigterm)

    server.wait_for_termination()


if __name__ == "__main__":
    main()
