"""Liveness probe for the gRPC server, calling the standard grpc.health.v1 service.
Used as the Docker HEALTHCHECK (services/app/Dockerfile), the docker-compose.ci.yml
healthcheck, and the ECS container health check (terraform/modules/ecs).
Exits 0 if SERVING, 1 otherwise.
"""

import os
import sys

import grpc
from grpc_health.v1 import health_pb2, health_pb2_grpc


def main() -> int:
    port = os.environ.get("GRPC_PORT", "50051")
    try:
        with grpc.insecure_channel(f"localhost:{port}") as channel:
            stub = health_pb2_grpc.HealthStub(channel)
            response = stub.Check(health_pb2.HealthCheckRequest(), timeout=5)
            return 0 if response.status == health_pb2.HealthCheckResponse.SERVING else 1
    except grpc.RpcError:
        return 1


if __name__ == "__main__":
    sys.exit(main())
