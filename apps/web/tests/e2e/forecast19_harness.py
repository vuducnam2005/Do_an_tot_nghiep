"""Real-auth browser harness. Mutations are restricted to an owned test schema and tmp copy."""
from __future__ import annotations

import json
import os
from pathlib import Path
import secrets
import shutil
import subprocess
import sys
import tempfile
import time

ROOT = Path(__file__).resolve().parents[4]
API = ROOT / "services/api"
sys.path.insert(0, str(API))

from dotenv import load_dotenv
from sqlalchemy import create_engine, pool
from sqlalchemy.orm import Session
from alembic import command
from alembic.config import Config
from app.core.config import get_settings
from app.data_pipeline.config import PipelinePaths
from app.ml.source import pin_active_snapshot
from app.ml.artifacts import ModelArtifactManager
from app.modules.auth.models import AuthUser
from app.modules.auth.service import hash_password
from tests.auth.pg_test_guard import (
    OwnedSchemaRegistry, validate_test_database_url, create_owned_test_schema,
    build_schema_scoped_dsn, drop_owned_test_schema,
)

STATE = ROOT / "tmp/forecast19-browser-state.json"
CONTROL = ROOT / "tmp/forecast19-browser-control.json"


def main():
    load_dotenv(ROOT / ".env.auth.local", override=False)
    settings = get_settings()
    target = validate_test_database_url(os.environ.get("TEST_DATABASE_URL", ""), raw_app_url=settings.database_url)
    registry = OwnedSchemaRegistry()
    run_id = f"forecast19_browser_{secrets.token_hex(8)}"
    work = Path(tempfile.mkdtemp(prefix="forecast19-browser-", dir=ROOT / "tmp")).resolve()
    assert work.parent == (ROOT / "tmp").resolve()
    snap = pin_active_snapshot(settings)
    original_manifest = PipelinePaths.from_settings(settings).published_gold_manifest_path.read_text(encoding="utf-8")
    meta = work / "metadata"
    meta.mkdir()
    manifest = meta / "published_gold_manifest.json"
    manifest.write_text(original_manifest, encoding="utf-8")
    lake = work / "lake"
    for ds in snap.manifest.datasets:
        if ds.parquet_relpath:
            dest = lake / ds.parquet_relpath
            dest.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(settings.lakehouse_dir / ds.parquet_relpath, dest)
    for rel in (snap.manifest.silver_valid_parquet_relpath, snap.manifest.silver_rejected_parquet_relpath):
        if rel:
            dest = lake / rel
            dest.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(settings.lakehouse_dir / rel, dest)
    manager = ModelArtifactManager(settings.forecast_models_dir)
    source_dir = manager.resolve_active_directory()
    models = work / "models"
    shutil.copytree(source_dir, models / "runs" / source_dir.name)
    pointer = models / "active_model.json"
    original_pointer = (manager.models_dir / "active_model.json").read_text(encoding="utf-8")
    pointer.write_text(original_pointer, encoding="utf-8")
    engine = create_engine(target.dsn, poolclass=pool.NullPool)
    schema = None
    api_proc = web_proc = None
    logs = []
    try:
        with engine.connect() as conn:
            schema = create_owned_test_schema(conn, target=target, registry=registry, run_id=run_id)
        scoped = build_schema_scoped_dsn(target.dsn, schema)
        cfg = Config(str(API / "alembic.ini"))
        cfg.set_main_option("script_location", str(API / "migrations"))
        cfg.set_main_option("sqlalchemy.url", scoped.replace("%", "%%"))
        os.environ["DATABASE_URL"] = scoped
        command.upgrade(cfg, "head")
        os.environ["DATABASE_URL"] = settings.database_url
        credentials = {}
        scoped_engine = create_engine(scoped, poolclass=pool.NullPool)
        with Session(scoped_engine) as session:
            for role in ("admin", "manager", "analyst", "viewer"):
                password = f"Forecast19{role.title()}#2026!"
                username = f"forecast19_{role}"
                session.add(AuthUser(username=username, display_name=f"Kiểm tra {role}", password_hash=hash_password(password), role=role, is_admin=role=="admin", is_active=True, must_change_password=False))
                credentials[role] = {"username": username, "password": password}
            session.commit()
        scoped_engine.dispose()
        api_env = {**os.environ, "DATABASE_URL": scoped, "ANALYTICS_SOURCE_MODE": "gold", "LAKEHOUSE_DIR": str(lake), "METADATA_DIR": str(meta), "QUALITY_DIR": str(work / "quality"), "FORECAST_MODELS_DIR": str(models), "SALES_WORKER_ENABLED": "false", "CORS_ORIGINS": "http://127.0.0.1:13019"}
        web_env = {**os.environ, "API_INTERNAL_BASE_URL": "http://127.0.0.1:18019", "APP_ORIGIN": "http://127.0.0.1:13019"}
        def start_api():
            log = (work / "api.log").open("ab"); logs.append(log)
            return subprocess.Popen([str(API / ".venv/Scripts/python.exe"), "-m", "uvicorn", "app.main:app", "--host", "127.0.0.1", "--port", "18019"], cwd=API, env=api_env, stdout=log, stderr=log, creationflags=subprocess.CREATE_NO_WINDOW)
        api_proc = start_api()
        web_log = (work / "web.log").open("ab"); logs.append(web_log)
        web_proc = subprocess.Popen(["node", str(ROOT / "apps/web/node_modules/next/dist/bin/next"), "start", "-H", "127.0.0.1", "-p", "13019"], cwd=ROOT / "apps/web", env=web_env, stdout=web_log, stderr=web_log, creationflags=subprocess.CREATE_NO_WINDOW)
        state = {"schema": schema, "work_dir": str(work), "credentials": credentials, "mode": "ready"}
        CONTROL.write_text(json.dumps({"mode": "ready"}), encoding="utf-8")
        STATE.write_text(json.dumps(state), encoding="utf-8")
        print(f"FORECAST19_HARNESS_READY schema={schema}", flush=True)
        while True:
            requested = json.loads(CONTROL.read_text(encoding="utf-8"))["mode"]
            if requested == "stop":
                break
            if requested != state["mode"]:
                if requested == "outage":
                    api_proc.terminate(); api_proc.wait(timeout=10)
                else:
                    manifest.write_text(original_manifest, encoding="utf-8")
                    pointer.write_text(original_pointer, encoding="utf-8")
                    if requested == "mismatch":
                        payload = json.loads(original_manifest)
                        payload["snapshot_id"] = "isolated_source_changed"
                        manifest.write_text(json.dumps(payload), encoding="utf-8")
                    elif requested == "missing":
                        pointer.unlink()
                    elif requested != "ready":
                        raise ValueError("Unsupported test mode")
                    if api_proc.poll() is not None:
                        api_proc = start_api()
                state["mode"] = requested
                STATE.write_text(json.dumps(state), encoding="utf-8")
            if web_proc.poll() is not None:
                raise RuntimeError("Test web process exited")
            time.sleep(0.1)
    finally:
        for proc in (web_proc, api_proc):
            if proc is not None and proc.poll() is None:
                proc.terminate(); proc.wait(timeout=10)
        for log in logs:
            log.close()
        if schema:
            with engine.connect() as conn:
                drop_owned_test_schema(conn, target=target, registry=registry, run_id=run_id, schema_name=schema)
        engine.dispose()
        STATE.unlink(missing_ok=True)
        print("FORECAST19_HARNESS_CLEANED", flush=True)


if __name__ == "__main__":
    main()
