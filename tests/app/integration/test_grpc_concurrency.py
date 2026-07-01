"""grpc.server() serves concurrent RPCs from multiple threads in one process.
Flask's app/request context is contextvars-backed and thread-safe, so this
should work — this test exists to confirm it does for this codebase rather
than trusting that by inspection alone.
"""

from concurrent.futures import ThreadPoolExecutor

import app_pb2

from tests.app.integration.conftest import auth_metadata

N = 20


def test_concurrent_logins_do_not_cross_contaminate(stub):
    users = [(f"concurrent{i}@example.com", "Pass123!") for i in range(N)]
    for email, password in users:
        r = stub.Register(app_pb2.RegisterRequest(email=email, password=password))
        assert r.success is True

    def login(args):
        email, password = args
        r = stub.Login(app_pb2.LoginRequest(email=email, password=password))
        return email, r

    with ThreadPoolExecutor(max_workers=N) as pool:
        results = list(pool.map(login, users))

    tokens_by_email = {}
    for email, r in results:
        assert r.success is True
        assert r.data.access_token
        tokens_by_email[email] = r.data.access_token

    # Cross-contamination would show up as two different emails sharing a token
    # (e.g. a thread reading another thread's in-flight db.session/current_app state).
    assert len(set(tokens_by_email.values())) == N


def test_concurrent_list_events_isolated_per_call(stub, access_token):
    def list_events(_):
        return stub.ListEvents(
            app_pb2.ListEventsRequest(), metadata=auth_metadata(access_token)
        )

    with ThreadPoolExecutor(max_workers=N) as pool:
        results = list(pool.map(list_events, range(N)))

    assert all(r.success for r in results)
