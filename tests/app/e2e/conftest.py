import os

import app_pb2
import app_pb2_grpc
import grpc
import pytest

GRPC_TARGET = os.getenv("E2E_GRPC_TARGET", "localhost:80")


@pytest.fixture(scope="session")
def channel():
    chan = grpc.insecure_channel(GRPC_TARGET)
    grpc.channel_ready_future(chan).result(timeout=30)
    yield chan
    chan.close()


@pytest.fixture(scope="session")
def stub(channel):
    return app_pb2_grpc.AppServiceStub(channel)


def auth_metadata(access_token):
    return [("authorization", f"Bearer {access_token}")] if access_token else []


@pytest.fixture(scope="session")
def access_token(stub):
    stub.Register(
        app_pb2.RegisterRequest(email="e2e@ci-test.internal", password="E2eTest1!")
    )
    r = stub.Login(
        app_pb2.LoginRequest(email="e2e@ci-test.internal", password="E2eTest1!")
    )
    return r.data.access_token
