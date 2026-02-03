# UEBA-TeamMLCops — User Manual (Azure Deployment Ready)

This manual guides non-technical users through installing, running, and operating the UEBA-TeamMLCops system with an emphasis on deploying the stack on a single Azure Virtual Machine. The system includes a data analytics pipeline, a FastAPI backend, a React dashboard, and an optional Ethereum-style audit log powered by Hardhat.

---

## 1. Title Page

- **Software Name:** UEBA-TeamMLCops
- **Version:** 0.2.0 (Azure-ready)
- **Prepared By:** Project Documentation Team
- **Date:** 9 December 2025

---

## 2. Introduction

- **Purpose:** Provide security and risk teams with automated detection of unusual user and device behaviour, highlighting alerts for investigation and allowing immutable storage of critical findings on a blockchain ledger.
- **Target Users:** Security analysts, SOC operators, IT administrators, and academic evaluators looking for a demonstrable UEBA platform.
- **Problem Solved:** Automates anomaly detection across enterprise activity logs and produces human-readable alerts, meeting audit requirements through optional blockchain-backed logging.
- **High-Level Overview:**
  1. Prepare and normalize activity data, train anomaly models, and generate alerts.
  2. Serve alerts and summaries via a FastAPI service and a React dashboard.
  3. Optionally push alerts to an Ethereum-compatible ledger running on the same Azure VM for tamper-evident retention.

---

## 3. System Requirements

### 3.1 Hardware

| Environment | Minimum | Recommended |
|-------------|---------|-------------|
| Local laptop | 2 CPU cores, 8 GB RAM, 10 GB free disk | 4 CPU cores, 16 GB RAM, 20+ GB free disk |
| Azure VM | Standard B2s (2 vCPU, 4 GB) | Standard B2ms (2 vCPU, 8 GB) or D4s_v5 (4 vCPU, 16 GB) |

### 3.2 Software

- **Operating System:** macOS (local) or Ubuntu 22.04 LTS (Azure VM).
- **Python:** 3.10 or newer.
- **Node.js:** LTS 22.x with npm.
- **Browser:** Latest Chrome, Edge, or Firefox.
- **Python Packages:** Installed via `requirements.txt` (FastAPI, Uvicorn, pandas, numpy, scikit-learn, joblib, pydantic) plus `web3` for blockchain integration.
- **Node Packages:** Installed via npm in `ui/` and `blockchain/` directories (React, Vite, Hardhat, ethers).
- **Azure Networking:** Ability to configure Network Security Group (NSG) rules to expose ports 22 (SSH), 5173 (UI), 8000 (API), and optionally 8545 (Hardhat RPC) to allowed IPs.

---

## 4. Installation Guide

### 4.1 Azure VM Setup

1. **Create VM:** In the Azure portal select *Virtual Machines → Create*. Choose Ubuntu 22.04 LTS, a size with ≥4 GB RAM, SSH authentication, and a resource group of your choice.
2. **Networking:**
   - Allow SSH (22) from your IP.
   - Add inbound rules for ports 5173 (UI) and 8000 (API) limited to your organization’s IP range.
   - Leave port 8545 closed unless you explicitly need remote blockchain access.
3. **Optional Firewall:** On first SSH login run:
   ```bash
   sudo ufw allow 22/tcp
   sudo ufw allow 5173/tcp
   sudo ufw allow 8000/tcp
   sudo ufw enable
   sudo ufw status
   ```

### 4.2 Install Dependencies on VM

```bash
sudo apt-get update -y
sudo apt-get install -y git build-essential curl python3-venv python3-pip

# Node.js LTS 22
curl -fsSL https://deb.nodesource.com/setup_22.x | sudo -E bash -
sudo apt-get install -y nodejs
node -v && npm -v

# Clone project (replace URL with your repo if forked)
cd ~
git clone https://github.com/<your-org>/UEBA-TeamMLCops-main.git
cd UEBA-TeamMLCops-main

# Python environment
python3 -m venv venv
source venv/bin/activate
python -m pip install -U pip
pip install -r requirements.txt
pip install web3

# Frontend dependencies
cd ui
npm install
cd ..

# Blockchain dependencies
cd blockchain
npm install
cp .env.example .env  # update RPC URL and private key before deployment
cd ..
```

### 4.3 Common Installation Issues

- **`command not found` errors:** Ensure the Python virtual environment is activated (`source venv/bin/activate`).
- **Port already in use:** Another process may occupy 5173, 8000, or 8545. Adjust the service port or stop the conflicting service.
- **RPC connection refused:** The Hardhat node is not running or bound to localhost only; start it in a dedicated SSH session.
- **Permission denied cloning repo:** Confirm SSH keys are added to Azure VM or use HTTPS URLs for public repositories.

---

## 5. Getting Started

1. **Start the Hardhat blockchain node (Terminal A):**
   ```bash
    cd ~/UEBA-TeamMLCops-main/blockchain
    npx hardhat node
   ```
   - This binds to `127.0.0.1:8545`, ideal for single-VM deployments.
   - To allow remote RPC (not recommended), run `npx hardhat node --hostname 0.0.0.0 --port 8545` and open the port in Azure NSG.

2. **Deploy the smart contract (Terminal B):**
   ```bash
   cd ~/UEBA-TeamMLCops-main/blockchain
   # ensure .env has AZURE_HARDHAT_RPC_URL, AZURE_PRIVATE_KEY, AZURE_CHAIN_ID if needed
   npm run deploy:azure
   ```
   - The output `deployed.json` stores the contract address and ABI path used by push/fetch scripts.
   - For local-only testing use `npm run deploy:localhost` instead.

3. **Launch the FastAPI backend (Terminal C):**
   ```bash
   cd ~/UEBA-TeamMLCops-main
   source venv/bin/activate
   uvicorn api.main:app --host 0.0.0.0 --port 8000
   ```
   - Access API docs at `http://<VM_PUBLIC_IP>:8000/docs`.

4. **Launch the React dashboard (Terminal D):**
   ```bash
   cd ~/UEBA-TeamMLCops-main/ui
   npm run dev -- --host --port 5173
   ```
   - Open `http://<VM_PUBLIC_IP>:5173` in your browser.

5. **Run the data pipeline and generate alerts:**
   ```bash
   cd ~/UEBA-TeamMLCops-main
   source venv/bin/activate
   python scripts/run_pipeline.py --raw-root data/subsets/new_users
   ```

6. **Configure blockchain integration:** Edit `config/onchain.json` with VM paths:
   ```json
   {
     "alerts_csv": "/home/<user>/UEBA-TeamMLCops-main/data/processed/new_users/streaming/alerts.csv",
     "rpc_url": "http://127.0.0.1:8545",
     "private_key": "<one_of_the_displayed_hardhat_keys>",
     "blockchain_dir": "/home/<user>/UEBA-TeamMLCops-main/blockchain",
     "alerts_out_csv": "/home/<user>/UEBA-TeamMLCops-main/artifacts/alerts_onchain.csv"
   }
   ```

---

## 6. User Interface Overview

- **Dashboard Home:** Displays total alerts, severity distribution, and recent anomalies.
- **Risk Trend Chart:** Shows risk score evolution across days for the dataset.
- **Department Heatmap:** Highlights departments with elevated average risk.
- **Alerts Table:** Interactive listing of generated alerts with severity, user, department, and scores.
- **User Detail View:** Contextual information about a specific user’s anomaly history.
- **Mode Toggle & Navigation:** Switch between day/night mode and navigate through cards, charts, and tables.

All components are accessible through the UI served on port 5173. The dashboard reads CSV data produced by the pipeline and can be extended to call the FastAPI backend for fresh runs.

---

## 7. Functionalities Explained

| Feature | What the User Does | System Response |
|---------|--------------------|-----------------|
| **Run Pipeline** | Execute `scripts/run_pipeline.py` with applicable dataset parameters. | Normalizes data, trains (or reuses) the IsolationForest model, and writes alerts to `data/processed/<dataset>/streaming/alerts.csv`. |
| **View Alerts (UI)** | Open dashboard → Alerts table. | Displays severity, risk score, event date, and related metrics. Filters and sorting help prioritize review. |
| **Retrieve Alerts (API)** | Call `GET /alerts?dataset=<name>` via browser or client. | Returns JSON containing alerts and metadata (source, timestamp, counts). |
| **Trigger Pipeline (API)** | POST to `/pipeline/run` with dataset and threshold options. | Runs full pipeline asynchronously, responds with status, outputs, and recalculated alerts. |
| **Push Alerts On-Chain** | Run `scripts/push_alerts_onchain.py`. | Each alert is written to the Hardhat ledger; transaction hashes are shown for audit trail. |
| **Fetch Alerts On-Chain** | Run `scripts/fetch_alerts_onchain.py`. | Collects on-chain alerts via events/view functions and writes them to `artifacts/alerts_onchain.csv`. |

---

## 8. Use Case Scenarios

### Scenario 1: Daily Monitoring on Azure VM
1. Ensure pipeline outputs are up to date (run nightly cron calling `run_pipeline.py`).
2. Keep API and UI running via `systemd` or `pm2` to provide continuous access.
3. Analysts browse `http://<VM_PUBLIC_IP>:5173`, sort alerts by severity, and flag critical cases.

### Scenario 2: Audit Preparation with Immutable Logs
1. After reviewing alerts, run `push_alerts_onchain.py` to capture results on-chain.
2. Generate CSV evidence with `fetch_alerts_onchain.py` and archive `artifacts/alerts_onchain.csv`.
3. Use transaction hashes to prove no tampering occurred.

### Scenario 3: API-Driven Pipeline Run for New Dataset
1. POST to `http://<VM_PUBLIC_IP>:8000/pipeline/run` with `{ "dataset": "new_users", "alert_threshold": 75 }`.
2. Monitor the JSON response for `status: "completed"` and review returned alerts.
3. Refresh the UI to visualise the new results.

---

## 9. Error Handling & Troubleshooting

| Issue | Meaning | User Action |
|-------|---------|-------------|
| `ECONNREFUSED` when pushing/fetching | Hardhat node not running or bound to inaccessible interface. | Start `npx hardhat node` on the VM and ensure `rpc_url` in `config/onchain.json` matches. |
| `HH100: Network doesn't exist` | Hardhat network name missing or command run outside `blockchain/`. | Run commands inside `blockchain/` and use `--network localhost`. |
| UI/API unreachable | Ports blocked by NSG or UFW. | Confirm Azure NSG rules allow your IP on ports 5173/8000; adjust firewall if needed. |
| Alerts CSV not found | Pipeline has not produced alerts yet. | Re-run `scripts/run_pipeline.py` or verify dataset path. |
| Port already in use | Service already running or port conflict. | Stop conflicting service or choose alternate port (e.g., UI on 5174). |

---

## 10. Security Features & Recommendations

- **Authentication:** The demonstration stack is open locally. For production, place API/UI behind an identity provider or reverse proxy.
- **Data Protection:** Alerts stored on disk; secure the VM with restricted permissions and encrypted storage snapshots if required.
- **Access Control:** Limit inbound NSG rules to trusted IP ranges. Disable public RPC (8545) unless necessary.
- **Blockchain Immutability:** On-chain alerts cannot be altered without detection; the `AlertIngested` event history serves as an immutable audit trail.

---

## 11. FAQs

1. **Do I need to create user accounts?** No. The demo does not include authentication; consider adding it before production use.
2. **Can I adjust the anomaly threshold?** Yes, supply `--alert-threshold` to `run_pipeline.py` or the API request.
3. **How do I keep services running after SSH logout?** Use `pm2` or create `systemd` units for the API, UI, and Hardhat node.
4. **Is the Hardhat node safe to expose?** Only for demos. Keep it private or restrict inbound IPs; never use Hardhat default keys on public networks.
5. **Can I swap datasets?** Place new CSV subsets under `data/subsets/` and point `--raw-root` to the folder.
6. **Where do I see blockchain transactions?** Hardhat logs transactions in the node terminal; `fetch_alerts_onchain.py` outputs transaction hashes.
7. **How do I reset the environment?** Stop services, delete `data/processed/<dataset>` and rerun the pipeline; restart Hardhat node for a fresh chain.
8. **Does the UI require the API to be running?** No, it reads CSV files by default, but the API enables on-demand pipeline runs.
9. **How do I update Node or Python packages?** Pull the latest code, rerun `npm install`, and `pip install -r requirements.txt` inside the VM.
10. **How do I back up alerts?** Copy `data/processed/<dataset>/streaming/alerts.csv` and `artifacts/alerts_onchain.csv` to secure storage.

---

## 12. Glossary

- **Alert:** A flagged user or department event indicating unusual behaviour.
- **Severity:** Qualitative risk level (Medium, High, Critical) derived from risk scores.
- **Pipeline:** Automated sequence that normalizes data, trains models, and produces alerts.
- **Hardhat:** Local Ethereum development environment used for immutable logging.
- **RPC:** Remote Procedure Call interface to interact with the Hardhat node.
- **NSG (Network Security Group):** Azure firewall ruleset controlling VM ingress/egress.
- **ABI:** Application Binary Interface describing contract functions/events for clients.

---

## 13. Known Limitations

- No built-in authentication; relies on network isolation.
- Hardhat ledger resets when the node restarts; redeploy contracts and re-push alerts.
- Requires preformatted datasets; ingestion from raw enterprise logs is out of scope.
- UI depends on CSV outputs; real-time ingestion would need additional engineering.

---

## 14. Contact & Support

- **Maintainers:** UEBA-TeamMLCops Project Team
- **Support Channel:** Raise issues in the project repository or contact the supervising faculty.
- **Suggested Email:** example-support@domain.com (replace with your team’s contact address).

---

You now have a complete guide to deploy, operate, and showcase UEBA-TeamMLCops on Azure.