# Testing

## Test structure

```
tests/
└── app/
    ├── unit/          — pure functions, zero external deps (< 2 s total)
    │   ├── grpc_api/    decode_jwt(), verify_access_token(), metadata extraction
    │   ├── logging/     mask_sensitive(), AppLogger fanout, CloudWatch serialisation
    │   └── services/    CacheService JSON wrap/unwrap, TTL, ping
    ├── integration/   — in-process gRPC server + SQLite in-memory (no Docker needed)
    │   ├── test_grpc_auth.py
    │   ├── test_grpc_media.py
    │   ├── test_grpc_events.py
    │   ├── test_grpc_cache.py
    │   ├── test_grpc_health.py
    │   └── test_grpc_concurrency.py
    └── e2e/           — real gRPC channel against the full Docker stack
        └── test_e2e.py
```

Current baseline: **83% coverage** across 76 tests in ~1 s (unit + integration).

## Running tests

### Unit + integration (no Docker needed)

```bash
# Install test dependencies
pip install -r requirements-test.txt

# Run
pytest tests/app/unit tests/app/integration

# With coverage report
pytest tests/app/unit tests/app/integration --cov=app --cov-report=term-missing
```

### E2E (requires the full Docker stack)

```bash
docker compose -f docker-compose.ci.yml up -d --wait
pytest tests/app/e2e
docker compose -f docker-compose.ci.yml down
```

E2E tests target `localhost:80` (through Nginx) by default. Override with:

```bash
E2E_GRPC_TARGET=staging.example.com:443 pytest tests/app/e2e
```

### Run only specific tests

```bash
pytest tests/app/unit/logging/             # one directory
pytest tests/app/integration/test_grpc_auth.py  # one file
pytest -k "test_login"                          # by name pattern
```

## Fixtures

Defined in [tests/app/integration/conftest.py](../../tests/app/integration/conftest.py):

| Fixture | Scope | What it does |
|---|---|---|
| `app` | session | `create_app("testing")` with SQLite in-memory + `StaticPool` |
| `fast_bcrypt` | session, autouse | Patches `bcrypt.gensalt` to 4 rounds (instead of 13) — keeps tests fast |
| `clean_tables` | function, autouse | Truncates all tables after each test for isolation |
| `grpc_server` | session | In-process `grpc.server()` with the same interceptors as production |
| `stub` | session | `AppServiceStub` bound to the in-process `grpc_server` |
| `auth_metadata(token)` | helper function | Builds `[("authorization", "Bearer <token>")]` |
| `access_token` | function | Registers + logs in a user via the stub; returns the token string |
| `mock_cache` | function | Attaches a `MagicMock` as `app.cache`, restores `None` after the test |

### Example test

```python
def test_login_success(stub, access_token):
    # access_token fixture already registered and logged in a user
    assert access_token  # non-empty JWT string

def test_upload_media(stub, access_token):
    response = stub.UploadMedia(
        UploadMediaRequest(
            filename="photo.jpg",
            file_data=b"fake-image-bytes",
            content_type="image/jpeg",
        ),
        metadata=[("authorization", f"Bearer {access_token}")],
    )
    assert response.success
    assert response.data.media_id
```

## Key patterns and gotchas

### Business errors don't raise `RpcError`

The `grpc_envelope` decorator always returns `status=OK` at the transport level. Business failures come back as `success=False` with a status code in the response body. Only catch `RpcError` for genuine transport failures.

```python
# Correct
response = stub.Login(LoginRequest(email="bad@email", password="wrong"))
assert not response.success
assert response.status == "Client.Auth.Invalid"

# Wrong — this never raises for business errors
with pytest.raises(grpc.RpcError):
    stub.Login(...)
```

### Auth in tests

Pass the token as gRPC metadata using the `auth_metadata` helper:

```python
response = stub.PublishEvent(
    PublishEventRequest(event_type="test", payload="{}"),
    metadata=auth_metadata(access_token),
)
```

### `fast_bcrypt` — avoid infinite recursion

The patch captures the real `gensalt` before patching:

```python
_real_gensalt = _bcrypt.gensalt           # capture BEFORE the patch starts
with patch("app.models.user.bcrypt.gensalt",
           side_effect=lambda rounds=12: _real_gensalt(rounds=4)):
    yield
```

Do **not** call `bcrypt.gensalt` by name inside the `side_effect` lambda — that would call the mock, causing infinite recursion.

### SQLite + UUID columns

Both `db.Uuid` (User) and `db.UUID(as_uuid=True)` (Media, Event) work transparently with SQLite. SQLAlchemy handles type coercion without extra config.

### Concurrency test

[tests/app/integration/test_grpc_concurrency.py](../../tests/app/integration/test_grpc_concurrency.py) fires concurrent RPCs against the shared `grpc_server` fixture to verify that Flask's contextvars-backed app context stays correctly isolated per thread. Keep this test passing if you touch `grpc_server.py`'s executor or interceptor setup.

### Mocking at the right boundary

Mock at the service-function level, not the AWS SDK level:

```python
# Correct
with patch("app.services.aws_s3_service.upload_file", return_value="media/user/file.jpg"):
    ...

# Too deep — fragile, hides interface changes
with patch("boto3.client") as mock_boto:
    ...
```

## Code quality

Pre-commit hooks run automatically on `git commit`:

```bash
# Run all hooks manually on the entire codebase
pre-commit run --all-files
```

| Hook | Scope | Behaviour |
|---|---|---|
| `trailing-whitespace` | non-`.py` | Removes trailing spaces |
| `end-of-file-fixer` | non-`.py` | Ensures newline at end of file |
| `check-yaml` | `.yml`/`.yaml` | Validates YAML |
| `check-toml` | `.toml` | Validates TOML |
| `check-merge-conflict` | all | Fails on `<<<<<<<` markers |
| `debug-statements` | `.py` | Fails on `breakpoint()` / `pdb.set_trace()` |
| `ruff` | `.py` | Runs `ruff format` + `ruff check --fix`, then checks for unfixable issues |

Autofixable issues are applied and staged in the same commit. Unfixable issues abort the commit with a clear error.

Tool config is in `pyproject.toml` under `[tool.ruff]`. Target is Python 3.14.

## Coverage exclusions

`grpc_api/generated/` is excluded from coverage — it's generated stub code. Configured in `pyproject.toml`:

```toml
[tool.coverage.run]
omit = ["*/grpc_api/generated/*"]
```

Other intentional gaps (thin SDK wrappers with no project logic to verify):
- `aws_s3_service`, `aws_sqs_service`
- `loki_logger`, `sentry_logger`

## Adding tests for a new feature

1. Unit tests in `tests/app/unit/<layer>/` for new pure or utility functions.
2. gRPC integration tests in `tests/app/integration/test_grpc_<resource>.py`.
3. Add the happy-path to `tests/app/e2e/test_e2e.py` if it involves a new infrastructure dependency (new AWS service, new DB table, etc.).
