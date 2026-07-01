# Architecture

## Overview

The service is a **pure gRPC API** — there is no HTTP REST layer. Flask is used as an internal dependency-injection container (database, config, loggers, cache) and is never exposed over a network socket. All external communication goes through the gRPC server on port 50051, behind Nginx on port 80.

```
Client
  │
  ▼
Nginx :80 (HTTP/2, h2c)
  │  grpc_pass app:50051
  ▼
gRPC Server (grpc_server.py)
  ├── LoggingInterceptor  ← logs every RPC method + duration
  ├── MetricsInterceptor  ← Prometheus counters + histograms
  └── AppServiceServicer  ← one method per RPC
        ├── @grpc_envelope decorator  ← normalises success/error response shape
        └── handlers/{auth,media,events,cache,health}.py
              ├── app.extensions.db  (SQLAlchemy → PostgreSQL)
              ├── app.services.aws_s3_service  (S3 / LocalStack)
              ├── app.services.aws_sqs_service (SQS / LocalStack)
              └── app.cache  (Redis, opt-in)
```

## Flask as an internal container

`create_app(config_name)` in [services/app/app/__init__.py](../../services/app/app/__init__.py) builds a Flask instance that is **never served over HTTP**. It exists to provide:

| Flask feature | How it's used here |
|---|---|
| `app.config` | Centralised env-var driven config |
| `db` (SQLAlchemy) | ORM + connection pooling |
| `migrate` (Flask-Migrate) | Alembic migration runner via `flask db` CLI |
| `jwt` (Flask-JWT-Extended) | `create_access_token` / `create_refresh_token` helpers |
| `app.logger_adapter` | Custom `AppLogger` attached as a Flask app attribute |
| `app.cache` | `CacheService` (Redis) attached as a Flask app attribute |
| `app.app_context()` | Each gRPC handler wraps its body in this context manager |

There is no gunicorn, no WSGI server, and no Flask routes.

## gRPC server bootstrap

[services/app/grpc_server.py](../../services/app/grpc_server.py) does the following at startup:

1. Calls `create_app('production')` (or the value of `FLASK_ENV`).
2. Starts `prometheus_client.start_http_server(METRICS_PORT)` — a stdlib HTTP/1.1 server in a background thread exposing `/metrics` for Prometheus.
3. Builds `grpc.server()` with a `ThreadPoolExecutor` and two interceptors.
4. Registers `AppServiceServicer` (all business RPCs) and `grpc.health.v1.Health`.
5. In `DEBUG` mode, enables gRPC server reflection (required by `grpcui` and `grpcurl`).
6. Binds `0.0.0.0:GRPC_PORT` and blocks on `server.wait_for_termination()`.
7. Handles `SIGTERM`/`SIGINT` for 10-second graceful shutdown.

## Response envelope

Every RPC returns the same four-field shape regardless of success or failure:

```protobuf
message SomeResponse {
  bool   success = 1;   // true → OK, false → business/transport error
  string message = 2;   // human-readable description
  string status  = 3;   // "OK" or a fault code like "Client.Auth.Expired"
  SomeData data  = 4;   // populated only on success
}
```

The [`grpc_envelope` decorator](../../services/app/app/grpc_api/envelope.py) in `app/grpc_api/envelope.py` enforces this contract:

- Handler returns a `*Data` proto → decorator wraps it as `success=True, status="OK"`.
- Handler raises `ServiceError` (or subclass) → decorator maps it to `success=False`, `status=e.status_code`, `message=e.message`.
- Handler raises any other exception → decorator logs at ERROR and returns `success=False, status="Server"`.

gRPC transport status is always `OK`. Clients only need to catch `RpcError` for genuine transport failures (network drop, deadline exceeded).

## Error vocabulary

Defined in [services/app/app/grpc_api/errors.py](../../services/app/app/grpc_api/errors.py):

| Class | `status` field |
|---|---|
| `ValidationError` | `Client` |
| `AuthMissingError` | `Client.Auth.Missing` |
| `AuthExpiredError` | `Client.Auth.Expired` |
| `AuthInvalidError` | `Client.Auth.Invalid` |
| `NotFoundError` | `Client.NotFound` |
| `AlreadyExistsError` | `Client.AlreadyExists` |
| `InternalError` | `Server` |

## Authentication flow

```
Client sends gRPC metadata:  authorization: Bearer <access_token>
                                    │
            verify_access_token(flask_app, context)   [app/grpc_api/auth.py]
                                    │
                       decode_jwt(flask_app, token)   [app/utils/auth.py]
                                    │
                        raises AuthMissingError / AuthExpiredError / AuthInvalidError
                        or returns user_id (string UUID)
```

JWT tokens use HS256, pinned in config. Access tokens expire in 15 minutes; refresh tokens in 30 days. There is no blacklist — logout is stateless by design.

## Data models

Defined in [services/app/app/models/](../../services/app/app/models/):

| Model | Table | Key fields |
|---|---|---|
| `User` | `users` | `id` (UUID PK), `email` (unique), `password_hash`, `created_at` |
| `Media` | `media` | `id` (UUID PK), `user_id` (FK→users, CASCADE), `content_key` (S3 key), `created_at` |
| `Event` | `events` | `id` (UUID PK), `sqs_message_id` (unique), `type`, `payload` (JSON), `status`, `created_at`, `processed_at` |

`content_key` is an S3 object key (`media/<user_uuid>/<filename>`), never a URL. Presigned URLs are generated on demand by the S3 service and never persisted.

## S3 dual-endpoint pattern

The S3 service ([services/app/app/services/aws_s3_service.py](../../services/app/app/services/aws_s3_service.py)) maintains two boto3 client modes:

| Mode | Env var | Used for |
|---|---|---|
| Internal | `AWS_S3_ENDPOINT_URL` (e.g. `http://localstack:4566`) | File upload — resolvable inside Docker |
| Public | `AWS_S3_PUBLIC_ENDPOINT_URL` (e.g. `http://localhost:4566`) | Presigned URL generation — must be browser-accessible |

In production both env vars are unset, so boto3 routes to real AWS.

## Layer boundaries

| Layer | Location | Rule |
|---|---|---|
| Models | `app/models/` | SQLAlchemy schema only — no business logic |
| Services | `app/services/` | External integrations (S3, SQS). No Flask request context assumptions |
| gRPC servicer | `app/grpc_api/server.py` | One method per RPC, each decorated with `@grpc_envelope` |
| gRPC handlers | `app/grpc_api/handlers/` | Business logic. Raise `ServiceError` on error |
| Envelope/errors | `app/grpc_api/envelope.py`, `errors.py` | Response normalisation and error vocabulary |
| Proto schema | `protos/app.proto` | Service + message definitions only |
| Utils | `app/utils/` | Cross-cutting helpers (`decode_jwt`) |
| Extensions | `app/extensions.py` | Module-level singletons: `db`, `migrate`, `jwt` |
| Config | `app/config.py` | All config via `os.getenv()` at class definition time |
| Logging | `app/logging/` | `AppLogger` + backends; no request context assumptions |

## Concurrency model

`grpc.server()` uses a `ThreadPoolExecutor(max_workers=GRPC_MAX_WORKERS)` (default 10). Each RPC runs in a thread-pool thread. Each handler wraps its body in `with flask_app.app_context():` — Flask's contextvars-backed proxy ensures `db.session` and `current_app` are correctly scoped per thread.

## SQS event flow

```
PublishEvent RPC → aws_sqs_service.send_message()
                           │
                      SQS queue
                           │
               Lambda worker (lambda/handler.py)
                           │
               Parses event, writes to Event table (processed_at set)
```

The Lambda handler supports two runtimes from the same file: `handler(event, context)` for real Lambda, and `poll()` for local long-polling mode (used by the `worker` Docker Compose service).

## Nginx routing

Nginx terminates the client HTTP/2 connection and proxies to `app:50051` via `grpc_pass`. It also exposes:

- `/metrics` → `app:9090` (proxied for Prometheus scraping)
- (Future microservices) → additional `upstream` blocks + `location` blocks

All gRPC traffic from external clients goes through port 80. Internal service-to-service calls can hit `app:50051` directly within the Docker network.
