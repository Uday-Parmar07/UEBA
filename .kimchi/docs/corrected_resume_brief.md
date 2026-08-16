# UEBA: Insider Threat Detection Platform — Corrected Resume Brief

> Code-accurate version. Use this instead of the original brief to avoid overclaiming in interviews.

## One-line pitch
Batch UEBA pipeline that turns raw CERT enterprise logs into daily user-behavior feature vectors, scores them with an Isolation Forest, and serves ranked insider-risk alerts through a FastAPI backend and React SOC dashboard.

## Bullets

- Built a Python ETL pipeline (pandas) that reads CERT CSV logs (logon, device, file, email, HTTP), normalizes timestamps, and aggregates events into per-user daily behavioral feature vectors including activity counts, failed-login rates, removable-media file actions, email size/attachment counts, and HTTP unique-domain counts.
- Trained an unsupervised Isolation Forest model (scikit-learn, StandardScaler pipeline, `n_estimators=300`, `contamination=0.08`) for outlier detection on daily feature vectors; serialized model artifacts with joblib.
- Implemented a separate peer-aware scoring module that trains per-department Isolation Forest models and blends global and department-level anomaly scores (60/40 weighting) for contextual risk scoring.
- Built a FastAPI backend (`api/main.py`) exposing endpoints for health, alerts, user risk profiles, natural-language keyword search, and pipeline orchestration; served scored alerts from CSV artifacts.
- Developed a React 18 + Vite SOC dashboard using Ant Design 5 and Recharts, with an alerts table, alert feed, user detail view, department summary, trend chart, and a keyword-driven NL query console.
- Added Solidity/Hardhat smart-contract modules (`Alerts.sol`) for append-only on-chain alert logging, with manual push/fetch scripts using web3.py; blockchain layer is implemented as a standalone audit-log demo and is the next integration step.

## Honest scope statement (use if asked)

> "The current repository is a functional batch prototype. Peer-aware scoring and blockchain audit logging are implemented as standalone modules and are the next integration steps. Model evaluation metrics and dependency pinning are also on the roadmap."

## Claims removed from original brief

- "Off-hours logon features" — not implemented in current code.
- "Department-level models are production" — they exist but are not wired into the main pipeline/API.
- "NL alert search" — it is keyword matching, not NLP/embeddings/LLM.
- "Heatmaps" — department view is a bar chart, not a heatmap.
- "Solidity audit trail is wired into the pipeline" — it is a manual standalone script.
