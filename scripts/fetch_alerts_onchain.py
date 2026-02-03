import json
import os
import sys
from pathlib import Path
import pandas as pd
from web3 import Web3


def _load_deployment(blockchain_dir: str):
    with open(os.path.join(blockchain_dir, "deployed.json")) as f:
        meta = json.load(f)
    with open(meta["artifactPath"]) as f:
        artifact = json.load(f)
    return meta["address"], artifact["abi"]


def main():
    project_root = Path(__file__).resolve().parent.parent
    config_path = os.environ.get("ONCHAIN_CONFIG", str(project_root / "config" / "onchain.json"))
    with open(config_path, "r") as f:
        cfg = json.load(f)

    rpc_url = cfg.get("rpc_url", "http://127.0.0.1:8545")
    blockchain_dir = cfg.get("blockchain_dir", "blockchain")
    out_csv = cfg.get("alerts_out_csv", str(project_root / "artifacts" / "alerts_onchain.csv"))

    address, abi = _load_deployment(blockchain_dir)
    w3 = Web3(Web3.HTTPProvider(rpc_url))
    contract = w3.eth.contract(address=Web3.to_checksum_address(address), abi=abi)

    # Try event-based fetch first (AlertIngested)
    try:
        # web3.py v6: use get_logs with from_block/to_block
        logs = contract.events.AlertIngested.get_logs(from_block=0, to_block="latest")
        rows = []
        for log in logs:
            args = log["args"]
            rows.append({
                "user_id": args.get("userId"),
                "department": args.get("department"),
                "risk_score": int(args.get("riskScore", 0)),
                "reason": args.get("reason"),
                "uri": args.get("uri"),
                "tx_hash": log["transactionHash"].hex(),
                "block_number": log["blockNumber"],
            })
        df = pd.DataFrame(rows)
        Path(out_csv).parent.mkdir(parents=True, exist_ok=True)
        df.to_csv(out_csv, index=False)
        print(f"Wrote {len(df)} alerts to {out_csv}")
        return
    except Exception as e:
        print("Event fetch failed, attempting view function:", e)

    # Fallback to view function with paging
    try:
        count = contract.functions.getAlertCount().call()
        rows = []
        batch = 100
        for start in range(0, count, batch):
            end = min(start + batch, count)
            alerts = contract.functions.getAlerts(start, end).call()
            # alerts is array of tuples matching struct Alert
            for a in alerts:
                rows.append({
                    "timestamp": int(a[0]),
                    "user_id": a[1],
                    "department": a[2],
                    "risk_score": int(a[3]),
                    "reason": a[4],
                    "uri": a[5],
                })
        df = pd.DataFrame(rows)
        Path(out_csv).parent.mkdir(parents=True, exist_ok=True)
        df.to_csv(out_csv, index=False)
        print(f"Wrote {len(df)} alerts to {out_csv}")
    except Exception as e:
        print("View fetch failed:", e)
        sys.exit(1)


if __name__ == "__main__":
    main()
