# gRPC API Reference

**Package:** `app.v1`
**Proto source:** [services/app/protos/app.proto](../../services/app/protos/app.proto)
**Stubs (generated):** `services/app/app/grpc_api/generated/`

Regenerate stubs after editing the proto:

```bash
./gen_proto.sh
```

## Response envelope

Every RPC returns the same four-field envelope:

```
success  bool    — true on OK, false on any error
message  string  — human-readable description (empty on success)
status   string  — "OK" on success, or a fault code on failure
data     *Data   — populated only when success=true
```

Business errors never fail the RPC at the transport level. Clients check `response.success` first; only catch `RpcError` for genuine transport failures.

### Error status codes

| Status | Meaning |
|---|---|
| `OK` | Success |
| `Client` | Validation error |
| `Client.Auth.Missing` | No `authorization` metadata header |
| `Client.Auth.Expired` | Access token is expired — call `RefreshToken` |
| `Client.Auth.Invalid` | Token is invalid — re-login required |
| `Client.NotFound` | Resource does not exist or belongs to another user |
| `Client.AlreadyExists` | Duplicate (e.g. email already registered) |
| `Server` | Unhandled server-side error |

## Authentication

Protected RPCs require a Bearer token in gRPC metadata:

```
authorization: Bearer <access_token>
```

Obtain tokens via `Login` or `RefreshToken`.

---

## Health

### `GetHealth`

Checks server liveness.

**Request:** `GetHealthRequest` — no fields

**Response:** `GetHealthResponse`

```
data.status     string     — "ok"
data.timestamp  Timestamp  — server time
```

**grpcurl:**

```bash
grpcurl -plaintext localhost:50051 app.v1.AppService/GetHealth
```

---

## Auth

### `Register`

Creates a new user account.

**Request:** `RegisterRequest`

```
email     string  — must be non-empty
password  string  — must be non-empty; stored as bcrypt hash (13 rounds)
```

**Response:** `RegisterResponse`

```
data.user_id  string  — UUID of the created user
```

**Error cases:**

| Status | Condition |
|---|---|
| `Client` | Missing email or password |
| `Client.AlreadyExists` | Email already registered |
| `Server` | Database failure |

**grpcurl:**

```bash
grpcurl -plaintext -d '{"email":"user@example.com","password":"secret"}' \
  localhost:50051 app.v1.AppService/Register
```

---

### `Login`

Authenticates a user and returns access + refresh tokens.

**Request:** `LoginRequest`

```
email     string
password  string
```

**Response:** `LoginResponse`

```
data.access_token   string  — JWT; expires in 15 minutes
data.refresh_token  string  — JWT; expires in 30 days
```

**Error cases:**

| Status | Condition |
|---|---|
| `Client` | Missing email or password |
| `Client.Auth.Invalid` | Wrong credentials |
| `Server` | Unexpected failure |

**grpcurl:**

```bash
grpcurl -plaintext -d '{"email":"user@example.com","password":"secret"}' \
  localhost:50051 app.v1.AppService/Login
```

---

### `RefreshToken`

Issues a new access token using a valid refresh token.

**Request:** `RefreshTokenRequest`

```
refresh_token  string  — the refresh JWT from Login
```

**Response:** `RefreshTokenResponse`

```
data.access_token  string  — new JWT; expires in 15 minutes
```

**Error cases:**

| Status | Condition |
|---|---|
| `Client.Auth.Missing` | Empty refresh token |
| `Client.Auth.Expired` | Refresh token has expired |
| `Client.Auth.Invalid` | Malformed token |

**grpcurl:**

```bash
grpcurl -plaintext -d '{"refresh_token":"<token>"}' \
  localhost:50051 app.v1.AppService/RefreshToken
```

---

## Events

### `PublishEvent`

Publishes a typed event to SQS and records it in the database.

**Auth required:** yes

**Request:** `PublishEventRequest`

```
event_type  string  — arbitrary event type label
payload     string  — JSON string payload
```

**Response:** `PublishEventResponse`

```
data.message_id  string  — SQS message ID
```

**grpcurl:**

```bash
grpcurl -plaintext \
  -H 'authorization: Bearer <token>' \
  -d '{"event_type":"user.action","payload":"{\"key\":\"value\"}"}' \
  localhost:50051 app.v1.AppService/PublishEvent
```

---

### `ListEvents`

Returns all events in the database (most recently created first).

**Auth required:** yes

**Request:** `ListEventsRequest` — no fields

**Response:** `ListEventsResponse`

```
data.items[]
  .id              string     — UUID
  .sqs_message_id  string     — SQS message ID
  .type            string     — event type label
  .payload         string     — JSON string
  .status          string     — "processed" | "failed"
  .created_at      Timestamp
  .processed_at    Timestamp  — unset if not yet processed
```

**grpcurl:**

```bash
grpcurl -plaintext \
  -H 'authorization: Bearer <token>' \
  localhost:50051 app.v1.AppService/ListEvents
```

---

## Media

### `UploadMedia`

Uploads a file to S3 and returns a presigned URL.

**Auth required:** yes

**Request:** `UploadMediaRequest`

```
filename      string  — original filename including extension
file_data     bytes   — raw binary content (max 50 MB)
content_type  string  — MIME type
```

Allowed file extensions: `jpg`, `jpeg`, `png`, `gif`, `webp`, `pdf`, `mp4`, `mov`

S3 key format: `media/<user_uuid>/<filename>`

**Response:** `UploadMediaResponse`

```
data.media_id   string  — UUID of the Media record
data.url        string  — presigned S3 URL (valid for 1 hour)
data.expires_in int32   — seconds until URL expires (3600)
```

**Error cases:**

| Status | Condition |
|---|---|
| `Client` | Missing filename or disallowed extension |
| `Server` | S3 upload failed or DB write failed |

**grpcurl:**

```bash
grpcurl -plaintext \
  -H 'authorization: Bearer <token>' \
  -d "{\"filename\":\"photo.jpg\",\"file_data\":\"$(base64 photo.jpg)\",\"content_type\":\"image/jpeg\"}" \
  localhost:50051 app.v1.AppService/UploadMedia
```

---

### `GetMediaUrl`

Generates a fresh presigned URL for a previously uploaded file.

**Auth required:** yes (user must own the media record)

**Request:** `GetMediaUrlRequest`

```
media_id  string  — UUID from UploadMedia
```

**Response:** `GetMediaUrlResponse`

```
data.media_id   string  — UUID of the Media record
data.url        string  — presigned S3 URL
data.expires_in int32   — seconds until expiry (3600)
```

**Error cases:**

| Status | Condition |
|---|---|
| `Client` | Invalid UUID format |
| `Client.NotFound` | Record not found or belongs to another user |
| `Server` | Presigned URL generation failed |

**grpcurl:**

```bash
grpcurl -plaintext \
  -H 'authorization: Bearer <token>' \
  -d '{"media_id":"<uuid>"}' \
  localhost:50051 app.v1.AppService/GetMediaUrl
```

---

## Cache

### `CachePing`

Checks whether the Redis cache is reachable.

**Auth required:** no

**Request:** `CachePingRequest` — no fields

**Response:** `CachePingResponse`

```
data.available  bool  — true if Redis is reachable
```

**grpcurl:**

```bash
grpcurl -plaintext localhost:50051 app.v1.AppService/CachePing
```

---

### `CacheTest`

Stores a key/value pair in Redis, then reads it back to confirm round-trip.

**Auth required:** no

**Request:** `CacheTestRequest`

```
key    string  — cache key
value  string  — value to store
```

**Response:** `CacheTestResponse`

```
data.matched        bool            — true if stored value matches sent value
data.key            string          — the key used
data.stored_value   optional string — what was retrieved from cache
data.ttl            int32           — remaining TTL in seconds
```

**grpcurl:**

```bash
grpcurl -plaintext \
  -d '{"key":"hello","value":"world"}' \
  localhost:50051 app.v1.AppService/CacheTest
```

---

## Manual testing tools

### grpcui (browser)

Open [http://localhost:8091](http://localhost:8091) — a web UI that lets you call any RPC interactively. Server reflection must be enabled (it is in dev/debug mode).

### grpcurl (CLI)

```bash
# List all services
grpcurl -plaintext localhost:50051 list

# Describe the AppService
grpcurl -plaintext localhost:50051 describe app.v1.AppService
```

### Postman

Import `services/app/protos/app.proto` directly in Postman v10+ (File → Import → gRPC). Server reflection is not required for this.
