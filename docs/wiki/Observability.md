# Observability

## Pipeline overview

```
gRPC handlers ──► AppLogger ──► ConsoleLogger   (stdout)
                           ──► SentryLogger     (Sentry — opt-in)
                           ──► CloudWatchLogger  (AWS CloudWatch — opt-in)
                           ──► LokiLogger        (Grafana Loki — opt-in)

MetricsInterceptor ──► prometheus_client ──► /metrics HTTP endpoint
                                          ──► Prometheus (scrapes every 15 s)
                                          ──► Grafana (PromQL dashboards)

node-exporter ──► Prometheus ──► Grafana (host OS metrics)
cAdvisor      ──► Prometheus ──► Grafana (container metrics — non-functional on Windows)
```

## Logging

### AppLogger

[services/app/app/logging/logger.py](../../services/app/app/logging/logger.py) implements a fan-out adapter. All loggers implement `LoggerProtocol` (`info`, `warning`, `error` methods). `AppLogger` calls every registered backend on each log event.

```python
from flask import current_app

logger = current_app.logger_adapter
logger.log("upload failed", level=logger.Level.ERROR, data={"key": s3_key}, exc=e)
```

**Log levels:**

| `AppLogger.Level` | Behaviour |
|---|---|
| `INFO` (default) | Informational events |
| `WARN` | Business failures (`success=False`, no exception) |
| `ERROR` | Unexpected failures with traceback |

### Automatic RPC logging

`LoggingInterceptor` logs every RPC with method, status, and duration:

```json
{"method": "/app.v1.AppService/Login", "status": "OK", "duration_ms": 42.1}
```

Level is `INFO` on success, `WARN` on `success=False`.

### Sensitive data masking

`mask_sensitive()` in [services/app/app/logging/data_filter.py](../../services/app/app/logging/data_filter.py) recursively replaces values of sensitive keys (`password`, `token`, `secret`, `authorization`, etc.) with `***` before any logger sees the data. Applied automatically in `AppLogger.log()`.

SQL statements and connection strings are stripped from tracebacks by `sanitize_traceback()` in the same file.

To add masked keys, extend `SENSITIVE_KEYS` in `data_filter.py`.

### Log backends

| Class | Enabled when |
|---|---|
| `ConsoleLogger` | Always (DEBUG level in dev, WARNING in prod) |
| `SentryLogger` | `SENTRY_DSN` env var is set |
| `CloudWatchLogger` | `CLOUDWATCH_LOG_GROUP` env var is set (failure is non-fatal) |
| `LokiLogger` | `LOKI_URL` env var is set (push failures are silently swallowed) |

### Loki labels

Every event is tagged with:

```json
{"app": "python-grpc-boilerplate", "env": "development", "level": "info"}
```

Query in Grafana Explore:

```logql
{app="python-grpc-boilerplate"}
{app="python-grpc-boilerplate", level="error"}
```

### Sentry notes

- `info`/`warn` calls appear as breadcrumbs inside Sentry error events, not as standalone events (intentional — saves quota).
- JWT auth failures happen before reaching app code; add a custom `@app.errorhandler(JWTExtendedException)` if you want them in Sentry.

### CloudWatch / LocalStack notes

```bash
# Query logs via CLI (Git Bash on Windows needs MSYS_NO_PATHCONV=1)
MSYS_NO_PATHCONV=1 aws --endpoint-url=http://localhost:4566 \
  logs get-log-events \
  --log-group-name /myapp/dev \
  --log-stream-name app
```

### Adding a new logger backend

1. Create a class in `services/app/app/logging/` implementing `LoggerProtocol` (`info`, `warning`, `error` methods).
2. Instantiate it conditionally in `create_app()` and append to `loggers`.
3. Add the required env var to `services/app/app/config.py` base `Config` class.

## Metrics

### Prometheus

`MetricsInterceptor` ([services/app/app/grpc_api/interceptors/metrics_interceptor.py](../../services/app/app/grpc_api/interceptors/metrics_interceptor.py)) records two metrics for every RPC:

| Metric | Type | Labels |
|---|---|---|
| `grpc_requests_total` | Counter | `method`, `status` |
| `grpc_request_duration_seconds` | Histogram | `method` |

The metrics HTTP server starts at boot via `prometheus_client.start_http_server(METRICS_PORT)` — a stdlib HTTP/1.1 endpoint on port 9090, independent of the gRPC server.

Prometheus scrape config ([prometheus.yml](../../prometheus.yml)):

```yaml
- job_name: app
  static_configs:
    - targets: ['app:9090']
  scrape_interval: 15s
```

### Node Exporter (host OS metrics)

Exposes kernel-level metrics from `/proc` and `/sys`:

- `node_cpu_seconds_total`
- `node_memory_MemAvailable_bytes`
- `node_filesystem_avail_bytes`
- `node_disk_read_bytes_total`
- `node_network_receive_bytes_total`
- `node_load1`, `node_load5`, `node_load15`

Works correctly on Docker Desktop for Windows (uses WSL2 `/proc` and `/sys`).

### cAdvisor (container resource metrics)

Pinned to `v0.47.2` for Docker Desktop compatibility. Provides per-container CPU, memory, network, and disk. **Non-functional on Docker Desktop for Windows** (overlayfs path mismatch). Included for production parity — works correctly on a real Linux host.

## Grafana

Open [http://localhost:3000](http://localhost:3000) — credentials `admin` / `admin`.

### Auto-provisioned datasources

Both datasources are wired at startup via [grafana/provisioning/datasources/datasources.yml](../../grafana/provisioning/datasources/datasources.yml):

| Name | UID | Type |
|---|---|---|
| Prometheus | `prometheus` | Prometheus |
| Loki | `loki` | Loki |

### Pre-built dashboards

| Dashboard | File | Panels |
|---|---|---|
| Flask App | `grafana/dashboards/flask-app.json` | Request rate, error rate, p95/p99 latency, requests by status/endpoint, error logs, all logs |
| Host Metrics | `grafana/dashboards/host-metrics.json` | CPU usage, memory, network I/O, disk I/O, load average, open file descriptors |

### Useful PromQL queries

```promql
# Total RPC rate (per second, 5 min window)
rate(grpc_requests_total[5m])

# Error rate
rate(grpc_requests_total{status!="OK"}[5m])

# p95 latency by method
histogram_quantile(0.95, rate(grpc_request_duration_seconds_bucket[5m]))

# CPU usage (host)
100 - (avg by (cpu) (rate(node_cpu_seconds_total{mode="idle"}[5m])) * 100)
```

## Production observability on AWS Fargate

Fargate is serverless — there is no accessible host OS, Docker socket, or cgroup filesystem. Replace the local stack:

| Local | AWS Fargate equivalent |
|---|---|
| Node Exporter + cAdvisor | **CloudWatch Container Insights** — enable on the ECS cluster |
| Prometheus (storage) | **Amazon Managed Prometheus (AMP)** |
| Prometheus scraping `/metrics` | **ADOT sidecar** — runs in the same Fargate task, scrapes `localhost:9090/metrics`, ships to AMP |
| Loki | **CloudWatch Logs** — already wired via `CloudWatchLogger` |
| Grafana | **Amazon Managed Grafana (AMG)** — connects to AMP and CloudWatch |

The app only needs to expose `/metrics` — ADOT picks it up without any code changes.
