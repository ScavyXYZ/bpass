import sqlite3

import pytest

from app.core.config import Config
from app.database.store import Store
from app.services.showcase import prepare_showcase


def config_for(directory):
    return Config(
        _env_file=None, mode="production", prototype=True, data_dir=directory,
        admin_password="Showcase-Password-123", led_port=None,
    )


@pytest.mark.parametrize("indices", [[0, 1, 2], [1, 3, 5, 7], [1, 2, 3, 4, 0]])
def test_showcase_has_dedicated_checkout_and_distinct_usb_sources(tmp_path, indices):
    config = config_for(tmp_path)
    assert prepare_showcase(config, indices)
    store = Store(config.directory / "facepass.sqlite3")
    cameras = store.all("SELECT * FROM cameras ORDER BY id")
    assert [int(c["source"]) for c in cameras] == indices
    assert all(c["source_type"] == "usb" for c in cameras)
    assert all(c["access_point_id"] and not c["checkout"] for c in cameras[:-1])
    assert cameras[-1]["checkout"] and cameras[-1]["access_point_id"] is None
    assert len(store.all("SELECT * FROM access_points")) == len(indices) - 1
    assert {h["kind"] for h in store.all("SELECT * FROM hardware_devices")} == {"mock"}
    assert not store.all("SELECT * FROM users WHERE role_id='member'")
    assert not store.all("SELECT * FROM users")  # Account setup is deferred to the interactive launcher.
    assert not store.all("PRAGMA foreign_key_check")


def test_restart_preserves_operator_changes(tmp_path):
    config = config_for(tmp_path)
    prepare_showcase(config, [0, 1, 2])
    store = Store(config.directory / "facepass.sqlite3")
    store.execute("UPDATE access_points SET name='My entrance' WHERE id='showcase-door-1'")
    store.execute("UPDATE cameras SET enabled=0 WHERE id='showcase-cam-1'")
    assert not prepare_showcase(config, [0, 1, 2])
    assert store.one("SELECT name FROM access_points WHERE id='showcase-door-1'")["name"] == "My entrance"
    assert store.one("SELECT enabled FROM cameras WHERE id='showcase-cam-1'")["enabled"] == 0
    with pytest.raises(ValueError, match="not changed"):
        prepare_showcase(config, [0, 1, 3])


def test_existing_unrelated_database_is_not_modified(tmp_path):
    config = config_for(tmp_path)
    config.directory.mkdir(parents=True)
    path = config.directory / "facepass.sqlite3"
    with sqlite3.connect(path) as db:
        db.execute("CREATE TABLE original (value TEXT)")
        db.execute("INSERT INTO original VALUES ('keep me')")
    original = path.read_bytes()
    with pytest.raises(ValueError, match="not changed"):
        prepare_showcase(config, [0, 1, 2])
    assert path.read_bytes() == original


@pytest.mark.parametrize("indices", [[0, 0, 1], [0, 1], [0, 1, 2, 3, 4, 5], [-1, 1, 2], [0, 1, 1000]])
def test_invalid_topology_never_creates_data(tmp_path, indices):
    config = config_for(tmp_path)
    with pytest.raises(ValueError):
        prepare_showcase(config, indices)
    assert not config.directory.exists()
