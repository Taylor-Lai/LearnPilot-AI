"""Configure an explicitly selected disposable MySQL database before importing the app."""

import os
import re
from contextlib import contextmanager
from pathlib import Path
from unittest.mock import patch

import pymysql
from dotenv import dotenv_values, load_dotenv

ROOT = Path(__file__).resolve().parents[2]
DB_KEYS = ("MYSQL_HOST", "MYSQL_PORT", "MYSQL_USER", "MYSQL_PASSWORD", "MYSQL_DATABASE")


def _configure_mysql(mysql_env: Path) -> dict[str, str]:
    if not mysql_env.is_file():
        raise ValueError("Provide a MySQL test connection file with --mysql-env")
    values = dotenv_values(mysql_env, interpolate=False)
    if values.get("DATABASE_MODE", "mysql") != "mysql" or any(values.get(k) is None for k in DB_KEYS):
        raise ValueError("The connection file must explicitly define all five MYSQL_* connection fields")
    database = values["MYSQL_DATABASE"]
    if not re.fullmatch(r"learnpilot_(?:(?:test|qa|acceptance)_[a-z0-9_]+|live_test)", database):
        raise ValueError("Use a dedicated database named learnpilot_qa_*, learnpilot_test_* or learnpilot_acceptance_*")

    with (
        pymysql.connect(
            host=values["MYSQL_HOST"],
            port=int(values["MYSQL_PORT"]),
            user=values["MYSQL_USER"],
            password=values["MYSQL_PASSWORD"],
            database=database,
            charset="utf8mb4",
            connect_timeout=5,
        ) as connection,
        connection.cursor() as cursor,
    ):
        cursor.execute("SELECT DATABASE(), VERSION(), @@version_comment")
        actual, version, description = cursor.fetchone()
    if actual != database or "mariadb" in f"{version} {description}".lower():
        raise ValueError("The connection must select the designated MySQL database")
    os.environ.update({key: values[key] for key in DB_KEYS})
    os.environ.update(
        DATABASE_MODE="mysql",
        APP_ENV="development",
        USE_ML_SERVICE="false",
        LEARNPILOT_LLM_MODE="online",
        PRODUCER_ASYNC_ENABLED="false",
        LEARNPILOT_VIDEO_RENDER_ENABLED="false",
    )
    return {"database": database, "mysql_version": version}


def configure_live(mysql_env: Path) -> dict[str, str]:
    load_dotenv(ROOT / ".env", override=False)
    provider = os.environ.get("LEARNPILOT_LLM_PROVIDER", "spark").strip().lower()
    key_name = {"spark": "SPARK_API_PASSWORD", "qwen": "DASHSCOPE_API_KEY"}.get(provider)
    if not key_name or not os.environ.get(key_name, "").strip():
        raise ValueError("Configure the project's online Spark or Qwen provider before running live acceptance")
    return {**_configure_mysql(mysql_env), "provider": provider, "mode": "live"}


def add_model_options(parser):
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument(
        "--simulated", action="store_true", help="Exercise the tutor with a deterministic loopback provider"
    )
    mode.add_argument("--live", action="store_true", help="Call the configured external model")


@contextmanager
def acceptance_environment(mysql_env: Path, *, simulated: bool):
    # Load the application only after selecting its database and model transport.
    with patch.dict(os.environ):
        if not simulated:
            yield configure_live(mysql_env)
            return
        from local_tutor_endpoint import MODEL, local_tutor_endpoint

        database = _configure_mysql(mysql_env)
        with local_tutor_endpoint() as (url, counts):
            os.environ.update(
                LEARNPILOT_LLM_PROVIDER="qwen",
                QWEN_MODEL=MODEL,
                QWEN_BASE_URL=url,
                DASHSCOPE_API_KEY="unused-local-fixture",
                SPARK_API_PASSWORD="",
                NO_PROXY="127.0.0.1,localhost",
                no_proxy="127.0.0.1,localhost",
            )
            yield {**database, "mode": "simulated", "provider": "qwen", "model": MODEL, "local_requests": counts}


def used_expected_model(generation: dict, report: dict) -> bool:
    from local_tutor_endpoint import MODEL

    return (
        generation.get("fallback_used") is False
        and generation.get("provider") == report["provider"]
        and bool(generation.get("model"))
        and ((generation["model"] == MODEL) == (report["mode"] == "simulated"))
    )
