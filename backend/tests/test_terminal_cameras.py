def test_terminal_camera_assignment(client):
    rt = client.app.state.runtime
    path = "/api/access-points"
    ids = [client.post("/api/cameras", json={"name": n}).json()["id"] for n in ("A", "B")]
    res = client.post(path, json={"name": "New", "camera_ids": ids[:1]})
    assert res.status_code == 201
    point = res.json()["id"]
    url = path + "/" + point

    def linked():
        return {c["id"] for c in client.get("/api/cameras").json() if c["access_point_id"] == point}

    assert linked() == {ids[0]}
    assert client.put("/api/cameras/" + ids[0], json={"name": "Renamed", "source": "[configured]"}).is_success
    assert client.put(url, json={"name": "Renamed point"}).is_success
    assert linked() == {ids[0]}
    assert client.put(url, json={"name": "New", "camera_ids": ids[1:]}).is_success
    assert linked() == {ids[1]}
    assert rt.store.one("SELECT access_point_id FROM cameras WHERE id=?", (ids[0],))["access_point_id"] is None
    assert client.put(url, json={"name": "New", "camera_ids": []}).is_success
    assert not linked()


def test_conflicting_terminal_assignment_rolls_back(client):
    path = "/api/access-points"
    before = client.get(path).json()
    cashier = client.post("/api/cameras", json={"name": "POS", "checkout": True}).json()["id"]
    for camera in ("cam-01", cashier, "not-found"):
        res = client.post(path, json={"name": "No partial changes", "camera_ids": [camera]})
        assert res.status_code == 409
    assert client.get(path).json() == before
