"""Serve a temporary SQLite fixture or the explicitly selected MySQL acceptance database."""

import os
import sys
from contextlib import ExitStack
from pathlib import Path
from tempfile import TemporaryDirectory

import uvicorn

root = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(root / "backend" / "src"))

if __name__ == "__main__":
    live_env = os.getenv("LEARNPILOT_LIVE_MYSQL_ENV")
    simulated_env = os.getenv("LEARNPILOT_SIMULATED_MYSQL_ENV")
    if live_env and simulated_env:
        raise SystemExit("Choose either live or simulated MySQL acceptance")
    mysql_env = simulated_env or live_env
    with ExitStack() as resources:
        if mysql_env:
            sys.path.insert(0, str(root / "backend" / "scripts"))
            from live_acceptance_env import acceptance_environment

            resources.enter_context(acceptance_environment(Path(mysql_env), simulated=bool(simulated_env)))
        else:
            directory = resources.enter_context(TemporaryDirectory(prefix="learnpilot-browser-"))
            os.environ.update(
                DATABASE_MODE="sqlite",
                SQLITE_DATABASE_URL="sqlite:///" + (Path(directory) / "learning.db").as_posix(),
                APP_ENV="development",
                USE_ML_SERVICE="false",
                LEARNPILOT_LLM_MODE="template",
                PRODUCER_ASYNC_ENABLED="false",
                LEARNPILOT_VIDEO_RENDER_ENABLED="false",
            )
        from backend.app.core.database import SessionLocal, engine
        from backend.app.core.security import hash_password
        from backend.app.main import app
        from backend.app.models import User
        from backend.app.services.course_catalog import seed_bundled_courses
        from backend.app.services.course_materials import ingest_ai_for_beginners

        if not mysql_env:
            with SessionLocal() as db:
                seeded = seed_bundled_courses(db)
                course = seeded["ai-foundations"]
                ingest_ai_for_beginners(db, course["course_id"])
                db.add(
                    User(
                        username="browser-admin",
                        email="admin@browser.example.test",
                        role="admin",
                        is_admin=True,
                        password_hash=hash_password("local-browser-fixture"),
                    )
                )
                db.commit()
        try:
            port = int(os.environ.get("LEARNPILOT_TEST_API_PORT", "18317"))
            uvicorn.run(app, host="127.0.0.1", port=port, log_level="warning")
        finally:
            engine.dispose()
