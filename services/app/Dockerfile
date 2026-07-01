# --- Stage 1: generate gRPC stubs from the .proto source -------------------
FROM python:3.14-slim AS protoc-builder

WORKDIR /build

RUN pip install --no-cache-dir grpcio-tools>=1.81.0

COPY services/app/protos/ protos/

RUN mkdir -p generated && touch generated/__init__.py && \
    python -m grpc_tools.protoc \
        -I protos \
        --python_out=generated \
        --grpc_python_out=generated \
        protos/app.proto

# --- Stage 2: runtime image --------------------------------------------------
FROM python:3.14-slim

WORKDIR /app

COPY requirements.txt .

RUN apt-get update && apt-get install -y --no-install-recommends curl && rm -rf /var/lib/apt/lists/*

RUN pip install --no-cache-dir -r requirements.txt

COPY services/app/app/ app/
COPY services/app/migrations/ migrations/
COPY services/app/scripts/ scripts/
COPY services/app/grpc_server.py .
COPY --from=protoc-builder /build/generated/ app/grpc_api/generated/

ENV PYTHONPATH=/app/app/grpc_api/generated

RUN addgroup --system app && adduser --system --ingroup app app
ENV HOME=/tmp
USER app

EXPOSE 50051 9090

HEALTHCHECK --interval=30s --timeout=5s --retries=3 --start-period=10s \
    CMD python scripts/grpc_health_check.py

CMD ["python", "grpc_server.py"]
