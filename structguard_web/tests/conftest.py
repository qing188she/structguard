import pytest

from structguard import create_app


@pytest.fixture()
def app(tmp_path):
    return create_app({"TESTING": True, "DATABASE": str(tmp_path / "app.db"), "SEED_DATABASE": False})


@pytest.fixture()
def client(app):
    return app.test_client()
