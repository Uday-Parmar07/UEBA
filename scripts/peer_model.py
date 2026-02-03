"""Train peer IsolationForest models per department and blend scores.

Usage examples:

1) Train per-department peer models from processed data and save artifacts:
   python3 scripts/peer_model.py train \
	 --features data/processed/features_daily.csv \
	 --out-dir artifacts/peer_models

2) Compute blended scores using a global model plus peer models:
   python3 scripts/peer_model.py score \
	 --features data/processed/features_daily.csv \
	 --global-model artifacts/isolation_forest.joblib \
	 --schema artifacts/feature_columns.txt \
	 --peers-dir artifacts/peer_models \
	 --out-csv artifacts/processed/streaming/daily_scores_blended.csv

Blending strategy:
- Compute global anomaly score via the global model: S_global = -model.score_samples(X)
- For each row, if a department peer model exists, compute S_peer similarly.
- Normalize each score to [0,100] within its respective scope using min-max.
- Blend: S_blended = w_global * S_global_norm + w_peer * S_peer_norm
  with default weights w_global=0.6, w_peer=0.4. If peer is missing, use S_global_norm.
"""
from __future__ import annotations

import argparse
from pathlib import Path
from typing import Dict, Tuple

import joblib
import numpy as np
import pandas as pd
from sklearn.ensemble import IsolationForest
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import StandardScaler


def _load_features(path: Path) -> pd.DataFrame:
	frame = pd.read_csv(path)
	if "event_date" in frame.columns:
		frame["event_date"] = pd.to_datetime(frame["event_date"], errors="coerce")
	return frame.sort_values(["event_date", "user"]).reset_index(drop=True)


def _numeric_schema(frame: pd.DataFrame) -> list[str]:
	# Select numeric columns and drop HTTP-derived metrics to ignore http_daily.csv features
	cols = frame.select_dtypes(include=["number"]).columns.tolist()
	# Exclude any feature with 'http' in its name (case-insensitive)
	return [c for c in cols if "http" not in c.lower()]


def _build_model(contamination: float, random_state: int) -> Pipeline:
	forest = IsolationForest(n_estimators=300, contamination=contamination, random_state=random_state)
	return Pipeline([("scaler", StandardScaler()), ("model", forest)])


def train_peer_models(features_csv: Path, out_dir: Path, contamination: float = 0.08, random_state: int = 42) -> Dict[str, Path]:
	out_dir.mkdir(parents=True, exist_ok=True)
	frame = _load_features(features_csv)

	if "department" not in frame.columns:
		raise FileNotFoundError("Department column missing in features; cannot train peer models.")

	schema = _numeric_schema(frame)
	outputs: Dict[str, Path] = {}

	for dept, group in frame.groupby("department", dropna=False):
		# Handle NaN department by naming it "Unknown"
		dept_name = str(dept) if pd.notna(dept) else "Unknown"
		X = group[schema].copy().replace([np.inf, -np.inf], np.nan).fillna(0.0)
		if len(X) < 50:
			# Skip extremely small cohorts to avoid unstable models
			continue
		model = _build_model(contamination=contamination, random_state=random_state)
		model.fit(X)
		path = out_dir / f"model_{dept_name.replace(' ', '_').replace('/', '_')}.joblib"
		joblib.dump({"model": model, "schema": schema}, path)
		outputs[dept_name] = path

	# Save an index file listing available peer models
	index_path = out_dir / "index.csv"
	pd.DataFrame({"department": list(outputs.keys()), "path": [str(p) for p in outputs.values()]}).to_csv(index_path, index=False)
	outputs["index"] = index_path
	return outputs


def _load_global(global_model_path: Path, schema_path: Path) -> Tuple[Pipeline, list[str]]:
	model = joblib.load(global_model_path)
	schema = [line.strip() for line in Path(schema_path).read_text().splitlines() if line.strip()]
	# Drop any HTTP-related columns from schema to align with dataset
	schema = [c for c in schema if "http" not in c.lower()]
	return model, schema


def _load_peer_models(peers_dir: Path) -> Dict[str, Tuple[Pipeline, list[str]]]:
	models: Dict[str, Tuple[Pipeline, list[str]]] = {}
	index_csv = peers_dir / "index.csv"
	if not index_csv.exists():
		return models
	index = pd.read_csv(index_csv)
	for _, row in index.iterrows():
		dept = str(row["department"]) if pd.notna(row["department"]) else "Unknown"
		path = Path(row["path"])
		try:
			payload = joblib.load(path)
			models[dept] = (payload["model"], payload["schema"])  # type: ignore[index]
		except Exception:
			continue
	return models


def _minmax_to_100(scores: np.ndarray) -> np.ndarray:
	min_s = scores.min()
	max_s = scores.max()
	if np.isclose(min_s, max_s):
		return np.zeros_like(scores)
	norm = (scores - min_s) / (max_s - min_s) * 100.0
	return norm


def compute_blended_scores(
	features_csv: Path,
	global_model_path: Path,
	schema_path: Path,
	peers_dir: Path,
	w_global: float = 0.6,
	w_peer: float = 0.4,
) -> pd.DataFrame:
	frame = _load_features(features_csv)
	global_model, global_schema = _load_global(global_model_path, schema_path)
	# Ensure schema columns exist in the provided features
	missing_global = [c for c in global_schema if c not in frame.columns]
	if missing_global:
		print(f"[peer_model] Warning: Dropping {len(missing_global)} global schema columns not in features: {missing_global}")
	global_schema = [c for c in global_schema if c in frame.columns]
	peer_models = _load_peer_models(peers_dir)

	# Ensure expected feature names for the fitted scaler; add missing as zeros and order columns
	try:
		expected_global = list(global_model.named_steps["scaler"].feature_names_in_)
	except Exception:
		expected_global = global_schema
	Xg_base = frame.copy()
	for col in expected_global:
		if col not in Xg_base.columns:
			Xg_base[col] = 0.0
	X_global = Xg_base[expected_global].copy().replace([np.inf, -np.inf], np.nan).fillna(0.0)
	global_raw = -global_model.score_samples(X_global)
	global_norm = _minmax_to_100(global_raw)

	# Peer scores per department
	peer_norm = np.zeros_like(global_norm)
	if "department" in frame.columns and peer_models:
		for dept, idxs in frame.groupby("department", dropna=False).groups.items():
			dept_name = str(dept) if pd.notna(dept) else "Unknown"
			if dept_name not in peer_models:
				peer_norm[idxs] = global_norm[idxs]  # fallback
				continue
			model, schema = peer_models[dept_name]
			# Filter peer schema to available columns and log drops per department
			missing_peer = [c for c in schema if c not in frame.columns]
			if missing_peer:
				print(f"[peer_model] Warning: Dept '{dept_name}' dropping {len(missing_peer)} peer schema columns not in features: {missing_peer}")
			schema = [c for c in schema if c in frame.columns]
			# Ensure expected peer feature names; add missing as zeros and order columns
			try:
				expected_peer = list(model.named_steps["scaler"].feature_names_in_)
			except Exception:
				expected_peer = schema
			Xp_base = frame.loc[idxs].copy()
			for col in expected_peer:
				if col not in Xp_base.columns:
					Xp_base[col] = 0.0
			X_peer = Xp_base[expected_peer].copy().replace([np.inf, -np.inf], np.nan).fillna(0.0)
			raw_peer = -model.score_samples(X_peer)
			peer_norm[idxs] = _minmax_to_100(raw_peer)

	blended = w_global * global_norm + w_peer * peer_norm

	result = frame.copy()
	result["anomaly_score_global"] = global_raw
	result["risk_score_global"] = global_norm
	result["risk_score_peer"] = peer_norm
	result["risk_score_blended"] = blended
	return result


def _build_alerts(df: pd.DataFrame, thr_global: float, thr_peer: float, thr_blended: float) -> pd.DataFrame:
	# Basic alerting: flags and anomaly boolean using thresholds on 0-100 scores
	alerts = df.copy()
	alerts["flag_global"] = (alerts["risk_score_global"] >= thr_global).astype(int)
	alerts["flag_peer"] = (alerts["risk_score_peer"] >= thr_peer).astype(int)
	alerts["flag_blended"] = (alerts["risk_score_blended"] >= thr_blended).astype(int)
	alerts["is_anomalous"] = ((alerts["flag_global"] == 1) | (alerts["flag_peer"] == 1) | (alerts["flag_blended"] == 1)).astype(int)

	# Optional severity buckets based on blended score
	def _sev(x: float) -> str:
		return "high" if x >= 90 else ("medium" if x >= 80 else ("low" if x >= 70 else "normal"))
	alerts["severity"] = alerts["risk_score_blended"].apply(_sev)

	# Keep a concise set of columns if present
	cols = []
	for c in ["event_date", "user", "department", "risk_score_global", "risk_score_peer", "risk_score_blended", "flag_global", "flag_peer", "flag_blended", "is_anomalous", "severity"]:
		if c in alerts.columns:
			cols.append(c)
	return alerts[cols] if cols else alerts


def main() -> None:
	parser = argparse.ArgumentParser(description="Peer models: train per-department and compute blended scores.")
	sub = parser.add_subparsers(dest="cmd", required=True)

	t = sub.add_parser("train", help="Train per-department peer models")
	t.add_argument("--features", type=Path, default=Path("data/processed/3000_users/features_daily.csv"), help="Path to processed features (default: data/processed/features_daily.csv)")
	t.add_argument("--out-dir", type=Path, default=Path("artifacts/peer_models"), help="Directory to write peer models (default: artifacts/peer_models)")
	t.add_argument("--contamination", type=float, default=0.08)
	t.add_argument("--random-state", type=int, default=42)

	s = sub.add_parser("score", help="Compute blended scores using global + peer models")
	s.add_argument("--features", type=Path, default=Path("data/processed/3000_users/features_daily.csv"))
	s.add_argument("--global-model", type=Path, default=Path("artifacts/isolation_forest.joblib"))
	s.add_argument("--schema", type=Path, default=Path("artifacts/feature_columns.txt"))
	s.add_argument("--peers-dir", type=Path, default=Path("artifacts/peer_models"))
	s.add_argument("--out-csv", type=Path, default=Path("artifacts/processed/streaming/daily_scores_blended.csv"))
	s.add_argument("--alerts-csv", type=Path, help="Optional path to write alerts CSV with flags and anomaly")
	s.add_argument("--thr-global", type=float, default=80.0, help="Threshold for global risk to flag (0-100)")
	s.add_argument("--thr-peer", type=float, default=80.0, help="Threshold for peer risk to flag (0-100)")
	s.add_argument("--thr-blended", type=float, default=80.0, help="Threshold for blended risk to flag (0-100)")
	s.add_argument("--w-global", type=float, default=0.6)
	s.add_argument("--w-peer", type=float, default=0.4)

	args = parser.parse_args()
	if args.cmd == "train":
		outputs = train_peer_models(args.features, args.out_dir, args.contamination, args.random_state)
		print("Peer models trained:")
		for k, v in outputs.items():
			print(f"- {k}: {v}")
	elif args.cmd == "score":
		df = compute_blended_scores(
			features_csv=args.features,
			global_model_path=args.global_model,
			schema_path=args.schema,
			peers_dir=args.peers_dir,
			w_global=args.w_global,
			w_peer=args.w_peer,
		)
		args.out_csv.parent.mkdir(parents=True, exist_ok=True)
		df.to_csv(args.out_csv, index=False)
		print(f"Blended scores written to {args.out_csv}")

		# If alerts output requested, generate and write alerts CSV
		if args.alerts_csv:
			alerts = _build_alerts(df, thr_global=args.thr_global, thr_peer=args.thr_peer, thr_blended=args.thr_blended)
			args.alerts_csv.parent.mkdir(parents=True, exist_ok=True)
			alerts.to_csv(args.alerts_csv, index=False)
			print(f"Alerts written to {args.alerts_csv}")


if __name__ == "__main__":
	main()

