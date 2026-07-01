import app_pb2


def test_get_health_returns_ok(stub):
    r = stub.GetHealth(app_pb2.GetHealthRequest())
    assert r.success is True
    assert r.data.status == "ok"
    assert r.data.HasField("timestamp")
