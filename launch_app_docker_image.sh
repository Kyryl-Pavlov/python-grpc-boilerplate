#!/bin/bash
# Builds and launches a single service container (no infrastructure).
# Usage: ./launch_app_docker_image.sh [service]   (default: app)
set -e

SERVICE="${1:-app}"
IMAGE_NAME="python-grpc-boilerplate-${SERVICE}"
PORT=50051

echo "Building Docker image for service: $SERVICE..."
docker build -f "services/${SERVICE}/Dockerfile" -t "$IMAGE_NAME" .

echo "Starting container..."
docker run --rm -d -p $PORT:$PORT --name "$IMAGE_NAME" "$IMAGE_NAME"

echo "Waiting for server to start..."
sleep 2

echo "Testing gRPC health check (grpc.health.v1)..."
docker exec "$IMAGE_NAME" python scripts/grpc_health_check.py && echo "Healthy" || echo "Unhealthy"

echo "Done. gRPC server is running at localhost:$PORT"
echo ""
echo "To stop: docker stop $IMAGE_NAME"
