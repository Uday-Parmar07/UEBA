from __future__ import annotations

import asyncio
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import pandas as pd
from fastapi import FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from fastapi.concurrency import run_in_threadpool
from pydantic import BaseModel, Field

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.append(str(PROJECT_ROOT))

from scripts.run_pipeline import (  # noqa: E402
    DEFAULT_ALERT_THRESHOLD,
    DEFAULT_MODEL_PATH,
    DEFAULT_RAW_ROOT,
    DEFAULT_SCHEMA_PATH,
    run_pipeline_workflow,
)

app = FastAPI(title="UEBA Backend", version="0.1.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)

_PIPELINE_LOCK = asyncio.Lock()

DEFAULT_RAW_DIR = PROJECT_ROOT / DEFAULT_RAW_ROOT
DEFAULT_MODEL_FILE = PROJECT_ROOT / DEFAULT_MODEL_PATH
DEFAULT_SCHEMA_FILE = PROJECT_ROOT / DEFAULT_SCHEMA_PATH
DEFAULT_PROCESSED_DIR = PROJECT_ROOT / "data" / "processed"

METRIC_COLUMNS = [
    "logon_logon_events",
    "logon_logoff_events",
    "logon_total_events",
    "device_connect_events",
    "device_disconnect_events",
    "file_open_events",
    "file_write_events",
    "file_copy_events",
    "file_delete_events",
    "file_to_removable_events",
    "file_from_removable_events",
    "email_send_events",
    "email_view_events",
    "email_total_size",
    "email_attachment_count",
    "email_total_events",
    "http_request_count",
    "http_unique_domain_count",
]


class PipelineRequest(BaseModel):
    dataset: str | None = Field(
        default=None, pattern=r"^[A-Za-z0-9_-]+$", description="Folder name under data/subsets."
    )
    raw_root: str | None = Field(default=None, description="Override path to raw CERT CSV folder.")
    processed_root: str | None = Field(
        default=None, description="Override path for normalized outputs."
    )
    model_output: str | None = Field(
        default=None, description="Override model artifact path (joblib)."
    )
    schema_output: str | None = Field(
        default=None, description="Override feature schema path."
    )
    chunk_size: int = Field(default=250_000, ge=1)
    contamination: float = Field(default=0.08, gt=0.0, lt=1.0)
    random_state: int = Field(default=42)
    alert_threshold: float = Field(default=DEFAULT_ALERT_THRESHOLD)
    skip_training: bool = Field(default=False)


def _normalise_path(value: str | Path | None, fallback: Path | None = None) -> Path:
    if value is None:
        if fallback is None:
            raise ValueError("Path value is required")
        return fallback
    path = Path(value)
    if not path.is_absolute():
        path = PROJECT_ROOT / path
    return path


def _resolve_paths(request: PipelineRequest) -> tuple[Path, Path, Path, Path]:
    if request.dataset:
        raw_candidate = PROJECT_ROOT / "data" / "subsets" / request.dataset
        processed_candidate = DEFAULT_PROCESSED_DIR / request.dataset
    else:
        raw_candidate = DEFAULT_RAW_DIR
        processed_candidate = None

    raw_root = _normalise_path(request.raw_root, raw_candidate)
    processed_root = (
        _normalise_path(request.processed_root)
        if request.processed_root is not None
        else (processed_candidate or (DEFAULT_PROCESSED_DIR / raw_root.name))
    )
    model_path = _normalise_path(request.model_output, DEFAULT_MODEL_FILE)
    schema_path = _normalise_path(request.schema_output, DEFAULT_SCHEMA_FILE)
    return raw_root, processed_root, model_path, schema_path


def _metric_value(value: Any) -> int | float:
    if pd.isna(value):
        return 0
    if isinstance(value, (int, float)):
        return int(value) if float(value).is_integer() else float(value)
    try:
        numeric = float(value)
    except (TypeError, ValueError):
        return 0
    return int(numeric) if numeric.is_integer() else numeric


def _row_to_alert(row: pd.Series, idx: int, columns: list[str]) -> dict[str, Any]:
    event_date = row.get("event_date")
    if pd.isna(event_date):
        event_iso = None
    else:
        try:
            event_iso = pd.to_datetime(event_date).date().isoformat()
        except Exception:  # pragma: no cover - defensive fallback
            event_iso = str(event_date)

    user = row.get("user", "unknown")
    anomaly_score = float(row.get("anomaly_score", 0.0) or 0.0)
    risk_score = float(row.get("risk_score", 0.0) or 0.0)
    severity = str(row.get("severity", "medium") or "medium").strip().title()

    metrics = {
        column: _metric_value(row.get(column, 0))
        for column in METRIC_COLUMNS
        if column in columns
    }

    return {
        "id": f"{user}-{event_iso or idx}",
        "user": user,
        "department": row.get("department") or "Unknown",
        "functional_unit": row.get("functional_unit") or None,
        "event_date": event_iso,
        "anomaly_score": anomaly_score,
        "risk_score": risk_score,
        "severity": severity,
        "metrics": metrics,
    }


def _load_alerts(processed_root: Path) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    alerts_path = processed_root / "streaming" / "alerts.csv"
    if not alerts_path.exists():
        raise HTTPException(status_code=404, detail=f"Alerts not found at {alerts_path}")

    try:
        frame = pd.read_csv(alerts_path)
    except Exception as exc:  # pragma: no cover - passthrough for visibility
        raise HTTPException(status_code=500, detail=f"Unable to read alerts: {exc}") from exc

    alerts = [_row_to_alert(row, idx, frame.columns.tolist()) for idx, row in frame.iterrows()]

    meta = {
        "dataset": processed_root.name,
        "record_count": len(alerts),
        "source": str(alerts_path.relative_to(PROJECT_ROOT)),
        "generated_at": datetime.fromtimestamp(alerts_path.stat().st_mtime, tz=timezone.utc).isoformat(),
    }
    return alerts, meta


def _load_scores(processed_root: Path) -> pd.DataFrame:
    scores_path = processed_root / "streaming" / "daily_scores.csv"
    if not scores_path.exists():
        raise HTTPException(status_code=404, detail=f"Scores not found at {scores_path}")
    try:
        frame = pd.read_csv(scores_path)
    except Exception as exc:  # pragma: no cover - passthrough for visibility
        raise HTTPException(status_code=500, detail=f"Unable to read scores: {exc}") from exc
    if "event_date" in frame.columns:
        frame["event_date"] = pd.to_datetime(frame["event_date"], errors="coerce")
    return frame


def _resolve_processed_root(dataset: str | None, processed_root: str | None) -> Path:
    request = PipelineRequest(dataset=dataset, processed_root=processed_root)
    _, resolved_processed_root, _, _ = _resolve_paths(request)
    return resolved_processed_root


def _event_item(timestamp: str | None, label: str) -> dict[str, str | None]:
    return {"timestamp": timestamp, "event": label}


def _build_user_profile(user_id: str, processed_root: Path) -> dict[str, Any]:
    scores = _load_scores(processed_root)
    user_scores = scores[scores["user"].astype(str) == user_id].copy()
    if user_scores.empty:
        raise HTTPException(status_code=404, detail=f"No scored rows found for user {user_id}")

    user_scores.sort_values("risk_score", ascending=False, inplace=True)
    latest = user_scores.iloc[0]
    user_alerts = user_scores[user_scores["risk_score"] >= DEFAULT_ALERT_THRESHOLD].copy()
    if "severity" not in user_alerts.columns:
        user_alerts["severity"] = pd.cut(
            user_alerts["risk_score"],
            bins=[DEFAULT_ALERT_THRESHOLD - 1e-6, DEFAULT_ALERT_THRESHOLD + 10, DEFAULT_ALERT_THRESHOLD + 25, 1000],
            labels=["medium", "high", "critical"],
            include_lowest=True,
        ).astype(str)

    columns = user_scores.columns.tolist()
    alerts = [
        _row_to_alert(row, idx, columns)
        for idx, row in user_alerts.sort_values("event_date", ascending=False).head(25).iterrows()
    ]
    risk_score = float(latest.get("risk_score", 0.0) or 0.0)
    event_date = pd.to_datetime(latest.get("event_date"), errors="coerce")
    event_iso = None if pd.isna(event_date) else event_date.date().isoformat()
    metrics = {
        column: _metric_value(latest.get(column, 0))
        for column in METRIC_COLUMNS
        if column in columns
    }

    logons = metrics.get("logon_total_events", 0)
    file_writes = metrics.get("file_write_events", 0)
    file_copies = metrics.get("file_copy_events", 0)
    removable = metrics.get("file_to_removable_events", 0)
    device_connects = metrics.get("device_connect_events", 0)
    device_disconnects = metrics.get("device_disconnect_events", 0)
    email_events = metrics.get("email_total_events", 0)
    email_size = metrics.get("email_total_size", 0)

    return {
        "user": user_id,
        "name": user_id,
        "department": latest.get("department") or "Unknown",
        "functionalUnit": latest.get("functional_unit") or "-",
        "role": "N/A",
        "riskScore": round(risk_score, 1),
        "alertCount": int(len(user_alerts)),
        "riskBreakdown": {
            "mlScore": round(min(risk_score, 100.0), 1),
            "ruleScore": round(min(max(float(removable) * 6 + float(file_writes), 0), 100), 1),
            "peerModifier": round(min(max(float(device_connects) + float(file_copies), 0), 100), 1),
        },
        "authenticationHistory": [
            _event_item(event_iso, f"{logons} logon events recorded"),
        ],
        "fileTimeline": [
            _event_item(event_iso, f"{file_writes} writes, {file_copies} copies, {removable} removable-media writes"),
        ],
        "deviceUsage": [
            _event_item(event_iso, f"{device_connects} connects and {device_disconnects} disconnects"),
        ],
        "emailActivity": [
            _event_item(event_iso, f"{email_events} email events, total size {email_size} bytes"),
        ],
        "explanations": [
            f"Highest model risk score is {risk_score:.1f} on {event_iso}",
            f"IsolationForest anomaly score is {float(latest.get('anomaly_score', 0.0) or 0.0):.3f}",
            f"{len(user_alerts)} alert rows exceed the {DEFAULT_ALERT_THRESHOLD:.0f} risk threshold",
        ],
        "timeline": [
            _event_item(event_iso, f"Model score generated for {user_id}"),
            _event_item(event_iso, f"Department: {latest.get('department') or 'Unknown'}"),
            _event_item(event_iso, f"Risk score: {risk_score:.1f}"),
        ],
        "alerts": alerts,
        "metrics": metrics,
    }


def _run_nlq(query: str, processed_root: Path, limit: int) -> dict[str, Any]:
    alerts, _ = _load_alerts(processed_root)
    lowered = query.strip().lower()

    if not lowered:
        return {"intent": "empty", "results": []}

    if any(term in lowered for term in ["critical", "highest", "top"]):
        intent = "top_risk"
        filtered = alerts
    elif "high" in lowered or "risk" in lowered:
        intent = "high_risk_users"
        filtered = [alert for alert in alerts if alert["risk_score"] >= 80]
    elif "medium" in lowered:
        intent = "medium_risk_users"
        filtered = [alert for alert in alerts if alert["severity"] == "Medium"]
    else:
        intent = "search"
        filtered = [
            alert
            for alert in alerts
            if any(
                lowered in str(alert.get(field, "")).lower()
                for field in ["user", "department", "functional_unit", "severity"]
            )
        ]

    filtered.sort(key=lambda item: item["risk_score"], reverse=True)
    results = [
        {
            "user": item["user"],
            "department": item["department"],
            "severity": item["severity"],
            "riskScore": round(item["risk_score"], 1),
            "eventDate": item["event_date"],
            "anomalyScore": round(item["anomaly_score"], 3),
        }
        for item in filtered[:limit]
    ]
    return {"intent": intent, "results": results}


@app.get("/health")
async def healthcheck() -> dict[str, str]:
    return {"status": "ok"}


@app.get("/alerts")
async def get_alerts(
    dataset: str | None = Query(default=None, pattern=r"^[A-Za-z0-9_-]+$"),
    processed_root: str | None = Query(default=None),
) -> dict[str, Any]:
    resolved_processed_root = _resolve_processed_root(dataset, processed_root)
    alerts, meta = await run_in_threadpool(_load_alerts, resolved_processed_root)
    return {"alerts": alerts, "meta": meta}


@app.get("/nlq")
async def nlq(
    query: str = Query(default=""),
    dataset: str | None = Query(default=None, pattern=r"^[A-Za-z0-9_-]+$"),
    processed_root: str | None = Query(default=None),
    limit: int = Query(default=25, ge=1, le=100),
) -> dict[str, Any]:
    resolved_processed_root = _resolve_processed_root(dataset, processed_root)
    return await run_in_threadpool(_run_nlq, query, resolved_processed_root, limit)


@app.get("/api/nlq")
async def api_nlq(
    query: str = Query(default=""),
    dataset: str | None = Query(default=None, pattern=r"^[A-Za-z0-9_-]+$"),
    processed_root: str | None = Query(default=None),
    limit: int = Query(default=25, ge=1, le=100),
) -> dict[str, Any]:
    return await nlq(query=query, dataset=dataset, processed_root=processed_root, limit=limit)


@app.get("/users/{user_id}")
async def get_user_profile(
    user_id: str,
    dataset: str | None = Query(default=None, pattern=r"^[A-Za-z0-9_-]+$"),
    processed_root: str | None = Query(default=None),
) -> dict[str, Any]:
    resolved_processed_root = _resolve_processed_root(dataset, processed_root)
    return await run_in_threadpool(_build_user_profile, user_id, resolved_processed_root)


@app.post("/pipeline/run")
async def run_pipeline(request: PipelineRequest) -> dict[str, Any]:
    if _PIPELINE_LOCK.locked():
        raise HTTPException(status_code=409, detail="Pipeline is already running")

    raw_root, processed_root, model_path, schema_path = _resolve_paths(request)

    start = time.perf_counter()
    async with _PIPELINE_LOCK:
        try:
            outputs = await run_in_threadpool(
                run_pipeline_workflow,
                raw_root,
                processed_root,
                request.chunk_size,
                request.contamination,
                request.random_state,
                model_path,
                schema_path,
                request.alert_threshold,
                request.skip_training,
            )
        except FileNotFoundError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        except Exception as exc:  # pragma: no cover - propagate unexpected errors
            raise HTTPException(status_code=500, detail=str(exc)) from exc

    duration = time.perf_counter() - start
    response_outputs = {
        name: str(path) if isinstance(path, Path) else None for name, path in outputs.items()
    }

    alerts, meta = await run_in_threadpool(_load_alerts, processed_root)
    meta.update({"duration_seconds": round(duration, 3)})

    return {"status": "completed", "outputs": response_outputs, "alerts": alerts, "meta": meta}
