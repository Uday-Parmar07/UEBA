"""Test/evaluate department-wise peer IsolationForest models.

This script loads peer models trained by scripts/peer_model.py (train command),
applies each model to its corresponding department rows from features_daily.csv,
and writes:
- a per-row scored CSV (anomaly_score_peer, risk_score_peer)
- a department-level summary CSV (count, min/max/mean of scores)
It also prints top-K anomalous rows per department to stdout.

Example:
    python3 scripts/test_peer_models.py \
        --features data/processed/test_users/features_daily.csv \
        --peers-dir artifacts/peer_models \
        --scores-out artifacts/processed/test_users/peer_scores.csv \
        --summary-out artifacts/processed/test_users/peer_summary.csv \
        --anomalies-out artifacts/processed/test_users/peer_anomalies_summary.csv \
        --thr-peer 80 \
        --top-k 5
"""
from __future__ import annotations

import argparse
from pathlib import Path
from typing import Dict, Tuple

import joblib
import numpy as np
import pandas as pd


def _map_department_to_category(dept: str | float | None) -> str | None:
    # Exact match mapping using provided department names; ignore others.
    # Handles prefixes like "1 - MarketAnalysis" by stripping leading digits and hyphen.
    if dept is None or (isinstance(dept, float) and pd.isna(dept)):
        return None
    raw = str(dept).strip()
    # Strip leading pattern like "<num> - "
    parts = raw.split("-", 1)
    name = parts[1] if len(parts) == 2 else parts[0]
    name = "".join(name.split())  # remove spaces within tokens like "Market Analysis" -> "MarketAnalysis"

    finance_set = {"MarketAnalysis", "Purchasing", "Pricing"}
    engineering_set = {"ManufacturingEngineering", "Research", "Engineering", "SoftwareManagement", "Safety", "Security"}
    sales_set = {"Sales", "Contracts"}
    hr_set = {"Personnel", "ProjectManagement"}
    operations_set = {"Training", "Assembly", "FieldService"}

    if name in finance_set:
        return "Finance"
    if name in engineering_set:
        return "Engineering"
    if name in sales_set:
        return "Sales"
    if name in hr_set:
        return "HR"
    if name in operations_set:
        return "Operations"
    return None


def _load_features(path: Path) -> pd.DataFrame:
    frame = pd.read_csv(path)
    if "event_date" in frame.columns:
        frame["event_date"] = pd.to_datetime(frame["event_date"], errors="coerce")
    return frame.reset_index(drop=True)


def _load_peer_models(peers_dir: Path) -> Dict[str, Tuple[object, list[str]]]:
    models: Dict[str, Tuple[object, list[str]]] = {}
    index_csv = peers_dir / "index.csv"
    if not index_csv.exists():
        raise FileNotFoundError(f"Peer models index not found: {index_csv}")
    index = pd.read_csv(index_csv)
    for _, row in index.iterrows():
        dept = str(row["department"]) if pd.notna(row["department"]) else "Unknown"
        path = Path(row["path"])
        payload = joblib.load(path)
        models[dept] = (payload["model"], payload["schema"])  # type: ignore[index]
    return models


def _minmax_to_100(values: np.ndarray) -> np.ndarray:
    if values.size == 0:
        return values
    vmin = values.min()
    vmax = values.max()
    if np.isclose(vmin, vmax):
        return np.zeros_like(values)
    return (values - vmin) / (vmax - vmin) * 100.0


def test_peer_models(
    features_csv: Path,
    peers_dir: Path,
    scores_out: Path | None = None,
    summary_out: Path | None = None,
    top_k: int = 5,
) -> tuple[pd.DataFrame, pd.DataFrame]:
    frame = _load_features(features_csv)
    if "department" not in frame.columns:
        raise ValueError("Department column missing in features; cannot test peer models.")

    models = _load_peer_models(peers_dir)

    result = frame.copy()
    result["anomaly_score_peer"] = np.nan
    result["risk_score_peer"] = np.nan

    # Score per department using its specific model/schema
    for dept, (model, schema) in models.items():
        if dept == "Unknown":
            mask = result["department"].isna() | (result["department"].astype(str) == "Unknown")
        else:
            mask = result["department"].astype(str) == dept
        idxs = result.index[mask]
        if len(idxs) == 0:
            continue
        # Align features to model's expected names; add missing as zeros and order
        try:
            expected = list(model.named_steps["scaler"].feature_names_in_)
        except Exception:
            expected = [c for c in schema if c in result.columns]
        Xb = result.loc[idxs].copy()
        for col in expected:
            if col not in Xb.columns:
                Xb[col] = 0.0
        X = Xb[expected].copy().replace([np.inf, -np.inf], np.nan).fillna(0.0)
        if X.shape[0] == 0:
            continue
        raw = -model.score_samples(X)  # type: ignore[call-arg]
        norm = _minmax_to_100(raw)
        result.loc[idxs, "anomaly_score_peer"] = raw
        result.loc[idxs, "risk_score_peer"] = norm

        # Print top-K anomalies for this department
        
        if top_k > 0:
            tmp = result.loc[idxs, ["user", "event_date", "department", "risk_score_peer"]].dropna()
            top = tmp.sort_values("risk_score_peer", ascending=False).head(top_k)
            print(f"\n=== Top {top_k} anomalies for department: {dept} ===")
            for _, row in top.iterrows():
                ts = row.get("event_date")
                print(f"user={row['user']}, date={ts}, risk={row['risk_score_peer']:.1f}")

    # Build summary for departments that received scores
    scored = result.dropna(subset=["risk_score_peer"])  # rows with peer scores
    if scored.empty:
        summary = pd.DataFrame(columns=["department", "rows", "risk_min", "risk_mean", "risk_max"])  # empty
        anomalies_summary = pd.DataFrame(columns=["department", "anomalies", "avg_anomaly_risk"])  # empty
    else:
        summary = (
            scored.groupby("department", dropna=False)["risk_score_peer"]
            .agg(rows="count", risk_min="min", risk_mean="mean", risk_max="max")
            .reset_index()
        )

        # Anomalies summary per department using threshold on peer risk
        anomalies_mask = scored["risk_score_peer"] >= thr_peer_global
        anomalies = scored.loc[anomalies_mask]
        anomalies_summary = (
            anomalies.groupby("department", dropna=False)["anomaly_score_peer"]
            .agg(anomalies="count", avg_anomaly_score="mean")
            .reset_index()
        )

    if scores_out is not None:
        scores_out.parent.mkdir(parents=True, exist_ok=True)
        result.to_csv(scores_out, index=False)
    if summary_out is not None:
        summary_out.parent.mkdir(parents=True, exist_ok=True)
        summary.to_csv(summary_out, index=False)

    return result, summary


def main() -> None:
    parser = argparse.ArgumentParser(description="Test trained department-wise peer IsolationForest models")
    parser.add_argument("--features", type=Path, default=Path("data/processed/test_users/features_daily.csv"), help="Path to processed test users features")
    parser.add_argument("--peers-dir", type=Path, default=Path("artifacts/peer_models"), help="Directory containing peer models and index.csv")
    parser.add_argument("--scores-out", type=Path, default=Path("artifacts/processed/test_users/peer_scores.csv"), help="Path to write per-row scored CSV")
    parser.add_argument("--summary-out", type=Path, default=Path("artifacts/processed/test_users/peer_summary.csv"), help="Path to write department summary CSV")
    parser.add_argument("--anomalies-out", type=Path, default=Path("artifacts/processed/test_users/peer_anomalies_summary.csv"), help="Path to write anomalies summary CSV")
    parser.add_argument("--thr-peer", type=float, default=80.0, help="Threshold for peer risk to consider anomaly (0-100)")
    parser.add_argument("--category-avg-out", type=Path, default=Path("artifacts/processed/test_users/peer_category_avg_anomaly.csv"), help="Path to write average anomaly score per category CSV")
    parser.add_argument("--category-anomalies-out", type=Path, default=Path("artifacts/processed/test_users/peer_category_anomalies_summary.csv"), help="Path to write category anomalies summary CSV")
    parser.add_argument("--top-k", type=int, default=5, help="Print top-K anomalies per department")
    args = parser.parse_args()

    # Pass threshold via a closure variable for use inside function
    global thr_peer_global
    thr_peer_global = args.thr_peer

    result, summary = test_peer_models(
        features_csv=args.features,
        peers_dir=args.peers_dir,
        scores_out=args.scores_out,
        summary_out=args.summary_out,
        top_k=args.top_k,
    )

    # Write anomalies summary if requested
    if args.anomalies_out is not None:
        # Regenerate anomalies summary here to avoid refactoring large return signature
        scored = result.dropna(subset=["risk_score_peer"])  # rows with peer scores
        if scored.empty:
            anomalies_summary = pd.DataFrame(columns=["department", "anomalies", "avg_anomaly_risk"])  # empty
        else:
            anomalies_mask = scored["risk_score_peer"] >= args.thr_peer
            anomalies = scored.loc[anomalies_mask]
            anomalies_summary = (
                anomalies.groupby("department", dropna=False)["anomaly_score_peer"]
                .agg(anomalies="count", avg_anomaly_score="mean")
                .reset_index()
            )
        args.anomalies_out.parent.mkdir(parents=True, exist_ok=True)
        anomalies_summary.to_csv(args.anomalies_out, index=False)

    # Display and optionally write average anomaly score per category across the five categories
    scored_all = result.dropna(subset=["anomaly_score_peer"]).copy()
    if not scored_all.empty and "department" in scored_all.columns:
        scored_all["category"] = scored_all["department"].apply(_map_department_to_category)
        cat_rows = scored_all.dropna(subset=["category"])
        if not cat_rows.empty:
            avg_by_cat = (
                cat_rows.groupby("category")["anomaly_score_peer"].mean()
                .reindex(["Finance", "Engineering", "Sales", "HR", "Operations"])  # fixed order
            )
            print("\n=== Average anomaly score by category (classified departments) ===")
            for cat, val in avg_by_cat.items():
                v = 0.0 if pd.isna(val) else float(val)
                print(f"{cat}: {v:.3f}")

            # Write to CSV if path provided (include anomalies count under threshold)
            if args.category_avg_out is not None:
                # Build anomalies count per category using threshold
                mask_for_counts = cat_rows["risk_score_peer"] >= args.thr_peer
                anoms_for_counts = cat_rows.loc[mask_for_counts]
                counts_by_cat = (
                    anoms_for_counts.groupby("category")["anomaly_score_peer"].size()
                    .reindex(["Finance", "Engineering", "Sales", "HR", "Operations"], fill_value=0)
                )
                out_df = avg_by_cat.rename("avg_anomaly_score").reset_index()
                out_df["anomalies"] = counts_by_cat.values
                args.category_avg_out.parent.mkdir(parents=True, exist_ok=True)
                out_df.to_csv(args.category_avg_out, index=False)

            # Category anomalies summary (count and average anomaly score of flagged rows)
            mask = cat_rows["risk_score_peer"] >= args.thr_peer
            anomalies = cat_rows.loc[mask]
            cat_anoms = (
                anomalies.groupby("category")["anomaly_score_peer"]
                .agg(anomalies="count", avg_anomaly_score="mean")
                .reindex(["Finance", "Engineering", "Sales", "HR", "Operations"], fill_value=0)
                .reset_index()
            )
            if args.category_anomalies_out is not None:
                args.category_anomalies_out.parent.mkdir(parents=True, exist_ok=True)
                cat_anoms.to_csv(args.category_anomalies_out, index=False)


if __name__ == "__main__":
    main()
