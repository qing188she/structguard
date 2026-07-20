"""StructGuard monitoring application package."""

from pathlib import Path
import os

from flask import Flask

from .database import connect_database, init_database
from .mock_data import seed_database


def create_app(test_config=None):
    base = Path(__file__).resolve().parent.parent
    app = Flask(__name__, template_folder=base / "templates", static_folder=base / "static")
    app.config.from_mapping(
        DATABASE=str(base / "structguard.db"),
        SEED_DATABASE=os.getenv("STRUCTGUARD_SEED_DATABASE") == "1",
        TEMPLATES_AUTO_RELOAD=True,
        SEND_FILE_MAX_AGE_DEFAULT=0,
        INGEST_API_KEY=os.getenv("STRUCTGUARD_INGEST_API_KEY", ""),
    )
    if test_config:
        app.config.update(test_config)
    init_database(app.config["DATABASE"])
    if app.config["SEED_DATABASE"]:
        connection = connect_database(app.config["DATABASE"])
        try:
            seed_database(connection)
        finally:
            connection.close()
    from .routes import bp
    app.register_blueprint(bp)
    return app
