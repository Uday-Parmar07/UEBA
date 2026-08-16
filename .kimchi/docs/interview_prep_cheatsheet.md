# UEBA Interview Prep Cheatsheet

## Numbers to memorize

- Default dataset subset: `data/subsets/3000_users`
- Chunk size: 250,000 rows
- Isolation Forest: `n_estimators=300`, `contamination=0.08`, `random_state=42`
- Alert threshold: 70.0 (risk score 0–100)
- Severity bins: 70–80 medium, 80–95 high, >95 critical
- Peer blend weights: 0.6 global + 0.4 peer
- FastAPI version: 0.1.0
- React: 18.3.1, Ant Design: 5.12.2, Vite: 5.2.8

## Key files and their purpose

| File | Purpose |
|------|---------|
| `src/normalizer.py` | CERT CSV → daily feature CSVs |
| `scripts/train_baseline_model.py` | Train global Isolation Forest |
| `scripts/run_streaming_demo.py` | Score features, build alerts, department summary |
| `scripts/peer_model.py` | Train per-department models + blended scoring (standalone) |
| `api/main.py` | FastAPI endpoints |
| `ui/src/context/AlertsContext.jsx` | Fetches `/alerts`, stores state |
| `blockchain/contracts/Alerts.sol` | Append-only alert log |

## Features actually implemented

- Logon: logon, logoff, total, failed, failed rate + z7/z30
- Device: connect, disconnect
- File: open, write, copy, delete, to/from removable
- Email: send, view, total size, attachment count, total events
- HTTP: request count, unique domain count

## Honest weaknesses to volunteer

1. No `requirements.txt` / `pyproject.toml`.
2. No evaluation metrics (precision/recall/AUC) against ground truth.
3. Peer models are not integrated into the main pipeline/API.
4. “Streaming” is batch CSV scoring.
5. Some dashboard charts use mock data.
6. No authentication/authorization; CORS wide open.
7. Blockchain is a standalone manual demo.
8. `contamination=0.08` would generate too many alerts in production.

## Soundbites

- Why unsupervised? "Insider labels are rare and delayed; Isolation Forest flags statistical outliers without needing labeled positives."
- Why not LSTM? "Sequential models would be better but cost more; for a tabular daily-aggregation prototype, Isolation Forest is faster and more interpretable."
- Scale to 100k? "Move to Spark/Flink, use approximate models, incremental scoring, and a real database."
- Alert fatigue? "Add per-user baselines, analyst feedback loop, adaptive thresholds, and alert grouping."

## Red lines — do not claim

- Do not say peer models are production.
- Do not say NL search uses NLP/LLM.
- Do not say blockchain is automatically wired.
- Do not quote precision/recall/AUC numbers.
