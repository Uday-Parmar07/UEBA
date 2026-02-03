import json
import os
import sys
from pathlib import Path
import pandas as pd

# Ensure project root is on sys.path so `src` can be imported
THIS_DIR = Path(__file__).resolve().parent
PROJECT_ROOT = THIS_DIR.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from src.onchain import append_alert


def main():
    # Load config from file instead of CLI args
    # Default path: config/onchain.json relative to project root
    config_path = os.environ.get(
        "ONCHAIN_CONFIG",
        str(PROJECT_ROOT / "config" / "onchain.json"),
    )
    with open(config_path, "r") as f:
        cfg = json.load(f)

    alerts_csv = cfg.get("alerts_csv", "/Users/uday/Downloads/UEBA-TeamMLCops-main/data/processed/3000_users/streaming/alerts.csv")
    rpc_url = cfg.get("rpc_url", "http://127.0.0.1:8545")
    private_key = cfg.get("private_key") or os.environ.get("HH_PRIVKEY", "")
    blockchain_dir = cfg.get("blockchain_dir", "blockchain")

    if not private_key:
        raise RuntimeError("Missing private_key in config/onchain.json or HH_PRIVKEY env var.")

    alerts_path = Path(alerts_csv)
    if not alerts_path.exists():
        raise FileNotFoundError(f"Alerts CSV not found at: {alerts_path}. Update config/onchain.json 'alerts_csv'.")
    df = pd.read_csv(alerts_path)

    # Normalize severity to integer levels expected by the contract
    def to_severity_str(value):
        if pd.isna(value):
            return "unknown"
        s = str(value).strip().lower()
        # Normalize common variants to canonical strings
        mapping = {
            "1": "low",
            "2": "medium",
            "3": "medium",
            "0": "high",
        }
        return mapping.get(s, s or "unknown")

    def to_int_score(value):
        try:
            return int(float(value))
        except Exception:
            return 0
    # Expect columns: user_id, department, severity, blended_score, ...
    for _, row in df.iterrows():
        metadata = {
            "blended_score": int(row.get("blended_score", 0)),
            "anomaly_score_peer": float(row.get("anomaly_score_peer", 0.0)),
            "anomaly_score_global": float(row.get("anomaly_score_global", 0.0)),
            "flags": json.loads(row.get("flags", "{}")) if isinstance(row.get("flags"), str) else {},
            "timestamp": row.get("date", None),
        }
        tx_hash = append_alert(
            rpc_url=rpc_url,
            private_key=private_key,
            blockchain_dir=blockchain_dir,
            user_id=str(row.get("user_id", "")),
            department=str(row.get("department", "")),
            score=to_int_score(row.get("blended_score", 0)),
            severity=to_severity_str(row.get("severity", "unknown")),
            metadata_json=json.dumps(metadata),
        )
        print("Alert pushed:", tx_hash)


if __name__ == "__main__":
    main()
