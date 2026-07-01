# Security

This page documents the intentional security controls in the codebase and the equally intentional gaps. **Do not remove or weaken any control listed below without a documented reason.**

## Application controls

### `SECRET_KEY` fail-fast

**Location:** [services/app/app/config.py](../../services/app/app/config.py) — `require()`

```python
def require(name: str) -> str:
    value = os.environ.get(name)
    if not value:
        raise RuntimeError(f"{name} environment variable is not set — refusing to start")
    return value

class Config:
    SECRET_KEY = require("SECRET_KEY")
```

The app raises `RuntimeError` at startup if `SECRET_KEY` is unset. Never add a default fallback value — a default would silently deploy with a known secret.

### JWT algorithm pinned

**Location:** [services/app/app/config.py](../../services/app/app/config.py) — `JWT_ALGORITHM = "HS256"`

Pinned to `HS256` to prevent silent algorithm changes on library upgrades. The `none` algorithm vulnerability and algorithm confusion attacks require the algorithm to be explicitly specified.

### JWT token lifetimes

| Token | Lifetime |
|---|---|
| Access token | 15 minutes |
| Refresh token | 30 days |

Tokens are stateless — there is no blacklist. See [Intentional gaps](#intentional-gaps) below.

### gRPC message size cap

**Location:** [services/app/grpc_server.py](../../services/app/grpc_server.py)

```python
MAX_MESSAGE_LENGTH = 50 * 1024 * 1024  # 50 MB

grpc.server(
    ...,
    options=[
        ("grpc.max_receive_message_length", MAX_MESSAGE_LENGTH),
        ("grpc.max_send_message_length", MAX_MESSAGE_LENGTH),
    ],
)
```

50 MB hard limit on all RPC payloads. This is the gRPC-native equivalent of the Flask `MAX_CONTENT_LENGTH` upload cap.

### File upload allowlist

**Location:** [services/app/app/grpc_api/handlers/media.py](../../services/app/app/grpc_api/handlers/media.py)

```python
ALLOWED_EXTENSIONS = {"jpg", "jpeg", "png", "gif", "webp", "pdf", "mp4", "mov"}
```

Allowlist only — never switch to a blocklist. Extend deliberately by adding to this set.

### SQL masking in logs

**Location:** [services/app/app/logging/data_filter.py](../../services/app/app/logging/data_filter.py)

`sanitize_traceback()` strips `[SQL: ...]`, `[parameters: ...]`, and connection strings from every traceback before it reaches any log backend. This prevents database schema and query details from appearing in Sentry, CloudWatch, or Loki.

### Sensitive data masking

`mask_sensitive()` recursively replaces values of sensitive keys (`password`, `token`, `secret`, `authorization`, etc.) with `***` before any logger sees the data. Applied automatically in `AppLogger.log()`.

To add keys, extend `SENSITIVE_KEYS` in [services/app/app/logging/data_filter.py](../../services/app/app/logging/data_filter.py).

### Bcrypt with 13 rounds

**Location:** [services/app/app/models/user.py](../../services/app/app/models/user.py)

```python
self.password_hash = bcrypt.hashpw(password.encode(), bcrypt.gensalt(rounds=13)).decode()
```

13 rounds makes each hash operation ~600 ms — sufficient to make brute-force attacks impractical. Tests use 4 rounds via the `fast_bcrypt` fixture to keep test runtime fast.

## Nginx controls

**Location:** [nginx/nginx.conf](../../nginx/nginx.conf)

### Security headers

All headers use the `always` flag so they apply to error responses (4xx, 5xx) as well as successful ones:

| Header | Value |
|---|---|
| `X-Frame-Options` | `SAMEORIGIN` |
| `X-Content-Type-Options` | `nosniff` |
| `Referrer-Policy` | `strict-origin-when-cross-origin` |
| `Permissions-Policy` | `geolocation=(), camera=(), microphone=()` |
| `server_tokens` | `off` (suppresses Nginx version) |

### HSTS

`Strict-Transport-Security` is present in `nginx.conf` but commented out. Enable it **only after** TLS is live on the ALB. Enabling HSTS over HTTP permanently breaks access for returning visitors.

### Rate limiting and connection capping

```nginx
limit_req_zone $binary_remote_addr zone=api:10m rate=300r/m;
limit_conn_zone $binary_remote_addr zone=conn:10m;
```

Protects against brute-force and Slowloris attacks:

```nginx
client_body_timeout   10s;
client_header_timeout 10s;
keepalive_timeout     30s;
send_timeout          10s;
client_body_buffer_size     16k;
client_header_buffer_size   1k;
large_client_header_buffers 4 8k;
```

## Infrastructure controls

### Redis TLS

**Location:** [terraform/modules/elasticache/main.tf](../../terraform/modules/elasticache/main.tf)

`transit_encryption_enabled = true`. The output URL uses `rediss://` (double-s). Both the TF flag and the URL prefix must stay in sync.

### Non-root containers

**Location:** [services/app/Dockerfile](../../services/app/Dockerfile), `lambda/Dockerfile`, `lambda/Dockerfile.lambda`

- App container: runs as a non-root `app` system user
- Lambda container: runs as `nobody`

The `USER` instruction must remain **after** all `COPY`/`RUN` steps to take effect.

### ECS task role SQS scoping

**Location:** [terraform/modules/iam/main.tf](../../terraform/modules/iam/main.tf)

| Role | SQS permissions |
|---|---|
| Flask app (ECS task role) | `sqs:SendMessage` + `sqs:GetQueueAttributes` only |
| Lambda worker | `sqs:ReceiveMessage` + `sqs:DeleteMessage` only |

Never cross-assign — the app must not be able to consume its own events, and the worker must not be able to enqueue.

### Secrets Manager recovery window

**Location:** `terraform/main.tf`, [terraform/modules/rds/main.tf](../../terraform/modules/rds/main.tf)

`recovery_window_in_days = 7`. Never set to `0` in committed code — `0` allows immediate deletion with no recovery window.

### WAF logging

**Location:** [terraform/modules/waf/main.tf](../../terraform/modules/waf/main.tf)

CloudWatch log group `aws-waf-logs-{prefix}`, 90-day retention. The `aws_wafv2_web_acl_logging_configuration` resource must not be removed — it's the audit trail for WAF block decisions.

## Intentional gaps

These controls are **not implemented by design**. Each has a clear reason; add them when the prerequisite is met.

| Control | Status | When to add |
|---|---|---|
| **Content-Security-Policy** | Commented in `nginx/nginx.conf` | After you know the frontend's allowed origins — CSP requires tuning per deployment |
| **HSTS** | Commented in `nginx/nginx.conf` | Only after TLS is live on the ALB |
| **Redis AUTH token** | Not set | Cluster is in a private subnet accessible only via security group. Add `auth_token` when moving to multi-tenant or shared infrastructure |
| **MIME type sniffing** | Not implemented | Files go to S3 and are never executed server-side. Extension allowlisting is sufficient. Add `python-magic` if serving files from a public CDN without `Content-Disposition: attachment` |
| **JWT refresh token blacklisting** | Stateless by design | Add a Redis-backed blacklist if logout must immediately invalidate tokens |

## Threat model summary

| Threat | Mitigation |
|---|---|
| Secret leak at startup | `require()` fail-fast in config |
| Brute-force login | Bcrypt 13 rounds (~600 ms/hash), Nginx rate limiting |
| Token replay after expiry | 15-minute access token TTL |
| Algorithm confusion (JWT) | `JWT_ALGORITHM = "HS256"` pinned |
| Oversized payload (DoS) | 50 MB gRPC message cap |
| Malicious file upload | Extension allowlist |
| SQL/credential leak in logs | `sanitize_traceback()` + `mask_sensitive()` |
| Clickjacking | `X-Frame-Options: SAMEORIGIN` |
| MIME confusion | `X-Content-Type-Options: nosniff` |
| Container privilege escalation | Non-root users in all images |
| Over-permissioned cloud roles | SQS permissions scoped per role; Secrets Manager ARN-level access |
| Accidental secret deletion | Secrets Manager 7-day recovery window |
| Web application attacks | AWS WAF (OWASP Top 10, SQLi, rate limit) |
| Network lateral movement | Private subnets; security groups with minimal ingress |
| Redis data interception | TLS (`rediss://`) |
