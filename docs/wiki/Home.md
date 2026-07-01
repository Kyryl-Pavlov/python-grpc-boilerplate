# python-grpc-boilerplate

A production-ready Python gRPC service boilerplate with JWT authentication, PostgreSQL, S3 media uploads, SQS event publishing, Redis caching, and a full AWS infrastructure provisioned via Terraform.

## What's included

| Layer | Technology |
|---|---|
| API | gRPC (protobuf 3, `grpcio`) |
| Framework | Flask — used as an internal DI/ORM container only, serves no HTTP |
| Database | PostgreSQL 16 + SQLAlchemy + Alembic migrations |
| Auth | JWT (access token 15 min, refresh token 30 days), bcrypt password hashing |
| File storage | AWS S3 (LocalStack in dev) |
| Async events | AWS SQS + Lambda consumer |
| Caching | Redis (optional, opt-in via `REDIS_URL`) |
| Reverse proxy | Nginx with HTTP/2 gRPC pass-through |
| Observability | Prometheus metrics, Grafana dashboards, Loki logs, Sentry errors, CloudWatch |
| Infrastructure | Terraform — VPC, ECS Fargate, RDS, ElastiCache, S3, SQS, Lambda, ALB, WAF |
| CI/CD | GitHub Actions — lint, unit/integration/e2e tests, ECR build, ECS deploy |

## Quick start (local)

### Prerequisites

- Docker Desktop with Compose
- Python 3.14 + virtualenv (for running tests outside Docker)

### 1. Copy and fill the environment file

```bash
cp .env.local.example .env.local
# Edit .env.local — at minimum set SECRET_KEY, JWT_SECRET_KEY, and DB passwords
```

### 2. Start the full stack

```bash
docker compose up --build
```

Migrations run automatically on every `--build`. The startup order is:

```
postgres healthy → localstack healthy → migrate completes → app starts → nginx starts
```

### 3. Verify it's running

```bash
# gRPC health check via grpcurl
grpcurl -plaintext localhost:50051 grpc.health.v1.Health/Check

# Or open the gRPC UI in a browser
open http://localhost:8091
```

### 4. Install pre-commit hooks (one-time for contributors)

```bash
pip install -r requirements-dev.txt
pre-commit install
```

## Service ports (local)

| Port | Service |
|---|---|
| 80 | Nginx — single gRPC entry point |
| 50051 | app — gRPC server (direct) |
| 9091 | app — Prometheus `/metrics` (mapped from 9090 internally) |
| 5678 | app — debugpy (attach from VSCode) |
| 5432 | postgres |
| 4566 | localstack (S3, SQS, CloudWatch Logs) |
| 5050 | pgadmin |
| 8080 | s3-console |
| 8091 | grpcui |
| 3100 | loki |
| 9090 | prometheus |
| 3000 | grafana (admin / admin) |
| 9100 | node-exporter |
| 8081 | cadvisor (non-functional on Docker Desktop for Windows) |

## Wiki pages

- [Architecture](Architecture.md) — components, request flow, layer boundaries
- [gRPC API Reference](gRPC-API-Reference.md) — all 10 RPCs with request/response shapes
- [Local Development](Local-Development.md) — setup, debugging, helper scripts
- [Testing](Testing.md) — unit / integration / e2e, fixtures, coverage
- [Observability](Observability.md) — logging, metrics, Grafana, Loki, Sentry
- [CI/CD and Deployment](CI-CD-and-Deployment.md) — GitHub Actions workflows, deploy order
- [Terraform Infrastructure](Terraform-Infrastructure.md) — AWS modules, state, bootstrapping
- [Security](Security.md) — hardened controls and intentional gaps

## Repository layout

```
.
├── services/app/          # gRPC service (the only microservice today)
│   ├── app/               # Python package: models, grpc_api, logging, services
│   ├── protos/app.proto   # Protobuf schema — source of truth
│   ├── grpc_server.py     # Entrypoint
│   └── Dockerfile / Dockerfile.dev
├── lambda/                # SQS event consumer (Lambda or long-polling container)
├── nginx/                 # nginx.conf
├── terraform/             # All AWS infrastructure
├── tests/                 # unit / integration / e2e
├── grafana/               # Dashboards and datasource provisioning
├── localstack-init/       # S3 bucket creation on LocalStack startup
├── docker-compose.yml     # Full local stack
├── docker-compose.ci.yml  # CI-only stack (no GUI services)
└── pyproject.toml         # pytest + ruff config
```
