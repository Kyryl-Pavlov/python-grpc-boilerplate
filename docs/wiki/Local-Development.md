# Local Development

## Prerequisites

| Tool | Version | Purpose |
|---|---|---|
| Docker Desktop | Latest | Runs the full stack |
| Python | 3.14 | Running tests / pre-commit hooks outside Docker |
| `grpcurl` | Any | CLI gRPC client (optional) |
| VSCode | Any | Recommended editor; debug configs included |

## First-time setup

### 1. Clone and configure environment

```bash
git clone <repo>
cd python-grpc-boilerplate
cp .env.local.example .env.local
```

Edit `.env.local`. Required values:

```env
SECRET_KEY=<random string>
JWT_SECRET_KEY=<random string>
POSTGRES_USER=postgres
POSTGRES_PASSWORD=<password>
DATABASE_URL=postgresql://postgres:<password>@postgres:5432/app
```

All other env vars (S3, SQS, Redis, Loki, etc.) have sensible defaults for local development.

### 2. Start the stack

```bash
docker compose up --build
```

This builds all images, runs DB migrations automatically, and starts all services. On subsequent starts without code changes:

```bash
docker compose up
```

To rebuild only the app container:

```bash
docker compose up --build app
```

### 3. Install dev tools (for running tests and pre-commit locally)

```bash
python -m venv .venv
source .venv/bin/activate  # Windows: .venv\Scripts\activate
pip install -r requirements-dev.txt
pip install -r requirements-test.txt
pre-commit install
```

## Running the stack

### Start / stop

```bash
docker compose up -d          # Start all services in background
docker compose down           # Stop and remove containers
docker compose down -v        # Also remove volumes (clears DB data)
```

### Tail logs

```bash
docker compose logs -f app       # App logs only
docker compose logs -f           # All services
```

### Rebuild a single service

```bash
docker compose up --build app
docker compose up --build nginx
```

## Database migrations

Migrations run automatically on every `docker compose up --build`. To run manually:

```bash
# Inside the running container
docker compose exec app flask db migrate -m "add_new_column"
docker compose exec app flask db upgrade

# Or use the helper script (runs outside Docker, requires virtualenv)
bash migrate.sh          # defaults to services/app/migrations
bash migrate.sh payments # for a future payments service
```

`migrate.sh` prompts for a migration message, generates the file, and optionally applies it immediately.

## Debugging

Two VSCode debug configurations are defined in [.vscode/launch.json](../../.vscode/launch.json).

### Option 1 — Attach to running Docker container

The `app` service uses `Dockerfile.dev`, which starts the gRPC server under `debugpy` on port 5678. The debugger is always available while the stack is running.

```bash
docker compose up --build
```

Then launch **"Docker: Attach to Flask"** from the VSCode Run panel (F5). Source changes are picked up immediately via the volume mount — no rebuild needed.

### Option 2 — Run on the host (faster iteration)

Launch **"Local: Flask Debug"** from VSCode. The `preLaunchTask` automatically starts `postgres`, `localstack`, and `migrate` via Docker Compose. The launch config overrides `DATABASE_URL` and S3 endpoint vars to use `localhost`.

When done, `postDebugTask` stops the infrastructure services.

## Helper scripts

### `migrate.sh`

Interactive migration helper. Runs outside Docker in the active virtualenv.

```bash
bash migrate.sh              # uses services/app/migrations
bash migrate.sh payments     # uses services/payments/migrations
```

### `launch_app_docker_image.sh`

Builds and starts a single service container standalone (no database, no LocalStack). Use this only to verify the image builds and the process starts cleanly.

```bash
bash launch_app_docker_image.sh          # builds services/app/Dockerfile
bash launch_app_docker_image.sh payments

# To stop:
docker stop python-grpc-boilerplate-app
```

### `gen_proto.sh`

Regenerates Python stubs from `services/app/protos/app.proto`. Run this after editing the proto.

```bash
./gen_proto.sh
```

Stubs land in `services/app/app/grpc_api/generated/` (gitignored).

## Configuration reference

All configuration lives in [services/app/app/config.py](../../services/app/app/config.py) and is driven entirely by environment variables loaded from `.env.local`.

| Variable | Default | Description |
|---|---|---|
| `SECRET_KEY` | **required** | Flask secret key — startup fails if unset |
| `JWT_SECRET_KEY` | falls back to `SECRET_KEY` | JWT signing key |
| `DATABASE_URL` | `sqlite:///dev.db` | PostgreSQL connection string |
| `GRPC_PORT` | `50051` | gRPC listen port |
| `GRPC_MAX_WORKERS` | `10` | Thread pool size |
| `METRICS_PORT` | `9090` | Prometheus metrics HTTP port |
| `AWS_S3_BUCKET` | `media-bucket` | S3 bucket name |
| `AWS_S3_ENDPOINT_URL` | `None` | LocalStack S3 URL (internal Docker hostname) |
| `AWS_S3_PUBLIC_ENDPOINT_URL` | `None` | LocalStack S3 URL (browser-accessible) |
| `PRESIGNED_URL_EXPIRY` | `86400` | Presigned URL TTL in seconds |
| `AWS_SQS_ENDPOINT_URL` | `None` | LocalStack SQS URL |
| `SQS_QUEUE_URL` | `None` | Full SQS queue URL |
| `REDIS_URL` | `None` | Redis connection string; disables caching if unset |
| `SENTRY_DSN` | `None` | Sentry DSN; Sentry disabled if unset |
| `CLOUDWATCH_LOG_GROUP` | `None` | CloudWatch log group; CW logging disabled if unset |
| `CLOUDWATCH_ENDPOINT_URL` | `None` | LocalStack CloudWatch URL |
| `LOKI_URL` | `None` | Loki push URL; Loki logging disabled if unset |

## Local service endpoints

| Service | URL |
|---|---|
| gRPC server | `localhost:50051` |
| gRPC via Nginx | `localhost:80` |
| grpcui | [http://localhost:8091](http://localhost:8091) |
| Grafana | [http://localhost:3000](http://localhost:3000) (admin/admin) |
| Prometheus | [http://localhost:9090](http://localhost:9090) |
| pgadmin | [http://localhost:5050](http://localhost:5050) |
| S3 console | [http://localhost:8080](http://localhost:8080) |
| LocalStack | `http://localhost:4566` |
| App metrics | [http://localhost:9091/metrics](http://localhost:9091/metrics) |

## Calling the API locally

### Using grpcui

Open [http://localhost:8091](http://localhost:8091) in a browser. All RPCs are listed and can be called interactively.

### Using grpcurl

```bash
# Health check
grpcurl -plaintext localhost:50051 app.v1.AppService/GetHealth

# Register
grpcurl -plaintext \
  -d '{"email":"dev@example.com","password":"password123"}' \
  localhost:50051 app.v1.AppService/Register

# Login
TOKEN=$(grpcurl -plaintext \
  -d '{"email":"dev@example.com","password":"password123"}' \
  localhost:50051 app.v1.AppService/Login | jq -r '.data.accessToken')

# Protected call
grpcurl -plaintext \
  -H "authorization: Bearer $TOKEN" \
  localhost:50051 app.v1.AppService/ListEvents
```

## Adding a new microservice

1. Create `services/<name>/` with `Dockerfile` and `Dockerfile.dev`.
2. Add the service to `docker-compose.yml` with `context: .` build context.
3. Add an upstream block and `location` block to `nginx/nginx.conf`.
4. Append `"services/<name>"` to `pythonpath` in `pyproject.toml`.
5. Restart: `docker compose up --build nginx`.

See [Architecture](Architecture.md) for the full checklist including CI/CD and Terraform changes.
