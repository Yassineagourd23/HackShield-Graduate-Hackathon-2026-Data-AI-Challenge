# VeriClaim Shield — Multimodal Explainable Insurance Claim Arbitration

> **AXA HackShield Graduate Hackathon 2026 (2nd Edition — Data & AI Challenge)**  
> **Team:** IGOV (Yassine Agourd & Omar Chekroun) · **Branch:** `BRANCH_SQUAD_IGOV`

**VeriClaim Shield** is an end-to-end, traceable, multimodal automobile insurance claim arbitration and fraud-triage prototype built with **FastAPI (Python 3.12)**, **PyTorch CUDA (YOLOv8s on VehiDE)**, **LightGBM + TreeSHAP**, **Hybrid Legal RAG (BM25 + Multilingual Dense Embeddings + RRF)**, **Faster-Whisper**, and **Next.js 15 / TypeScript / Tailwind CSS**.

---

## Key Architectural Guarantees (Non-Negotiable Invariants)

1. **Deterministic Code-Orchestrated DAG (`backend/app/orchestrator/pipeline.py`):** Pure Python `asyncio` coordinator orchestrating parallel specialists, retries, per-agent latency/cost telemetry, and all 5 required error states (`invalid_input`, `low_quality`, `extraction_failed`, `citation_invalid`, `needs_human_review`).
2. **Typed `EvidenceStore` Boundary (`backend/app/schemas/models.py`):** Strictly validated via Pydantic v2 AND `jsonschema` Draft 2020-12 against the official [contracts/evidence-store.schema.json](contracts/evidence-store.schema.json).
3. **Physically Blind Arbiter (`backend/app/agents/arbiter.py`):** Zero file I/O imports (`os`, `pathlib`, `io`, `cv2`, `PIL`, `pypdf`, `open()`), proven automatically by AST inspection and deleted-file runtime tests (`pytest`). Every decision includes a SHA-256 `blind_arbiter_payload_hash`.
4. **3-Level Citation Validator (`backend/app/validators/citations.py`):** Verifies Level 1 (strict existence of every `ev-*` and `C-*`), Level 2 (mandatory evidence + clause grounding), and Level 3 (contractual entailment). Phantom citations are explicitly rejected (`citation_invalid`) and escalated to human review (**0.0% phantom citation rate**).
5. **Document Prompt-Injection Firewall (`backend/app/agents/document_agent.py`):** Detects and quarantines adversarial instructions embedded inside PDF/TXT repair estimates, flagging `prompt_injection_detected=True` and routing safely to `fraud_review`.
6. **Ethical Fraud Triage (Clause C-04):** Fraud scores combine cross-modal evidence signals with a LightGBM + TreeSHAP model trained on Kaggle CC0 data. High scores **never** prove fraud or auto-decline — they exclusively route to human SIU investigation (`decision="undetermined"`, `route="fraud_review"`).
7. **Reproducible Out-of-the-Box (Dual-Mode Intelligence):** Runs 100% locally with **zero API keys required**, and seamlessly activates optional **LiteLLM** synthesis when `LLM_API_KEY` + `LLM_MODEL` are configured in `.env`.

---

## System Architecture

```text
Claim Intake (Form JSON + Car Photos + PDF/TXT Estimate + Audio + Policy)
    |
    v
Deterministic Validator & Auto Domain Guard  --(out-of-domain / malformed)--> invalid_input
    |
    v
Async Deterministic Orchestrator (Parallel Specialists)
  +------------------+----------------------+----------------------+--------------------+
  | Form & Policy    | Vision Specialist    | Document Specialist  | Audio Specialist   |
  | Agent            | VehiDE YOLOv8s GPU   | PDF/TXT + Prompt     | Faster-Whisper     |
  |                  | + Blur Gate + SVG    | Injection Firewall   | + SNR Quality Gate |
  +------------------+----------------------+----------------------+--------------------+
                                         \  |  /
                                          v v v
                     Typed EvidenceStore (JSON Schema Draft 2020-12)
                                            |
           +--------------------------------+--------------------------------+
           v                                v                                v
   Hybrid Legal RAG                Consistency Auditor            Explainable Fraud Engine
 (BM25 + Multilingual           (Temporal Paradox, Amount,        (Cross-Modal Signals +
  MiniLM Dense + RRF)            Zone, Severity, Audio)            LightGBM + TreeSHAP)
           \                                |                                /
            +-------------------------------+-------------------------------+
                                            v
                    === BLIND ARBITER BOUNDARY (ZERO RAW FILES) ===
                                            |
                                            v
                      Blind Arbiter + 3-Level Citation Validator
                                            |
                      +---------------------+---------------------+
                      v                                           v
         Automatic Settlement / Decline                Human Review / Fraud Review
          + Compliant Client Letter                 (Adjuster Workbench + Audit Log)
```

---

## Quick Start (Installation & Execution)

### Prerequisites
- Python **3.12+** (or `uv`)
- Node.js **20+** & `npm`
- Optional: NVIDIA CUDA GPU (tested on **NVIDIA GeForce RTX 4060 Laptop GPU, 8 GB VRAM**)

### 1. Backend Setup
```powershell
cd backend
uv venv .venv --python 3.12
# Optional CUDA PyTorch for NVIDIA GPU:
uv pip install --python .venv\Scripts\python.exe torch torchvision --index-url https://download.pytorch.org/whl/cu124
uv pip install --python .venv\Scripts\python.exe -r requirements.txt
```

### 2. Frontend Setup
```powershell
cd frontend
npm install
```

### 3. Run Both Servers (One-Click Script or Manual)
```powershell
# Option A: One-click Windows launcher from repo root (double-click or run in cmd/PowerShell)
.\start_vericlaim.bat

# Option B: Manual (Terminal 1 — Backend API)
cd backend
$env:PYTHONPATH="."
.\.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000

# Terminal 2 — Next.js Frontend
cd frontend
npm run dev
```
- **Web App:** `http://localhost:3000`
- **Interactive API Docs (Swagger):** `http://127.0.0.1:8000/docs`

### 4. Run Automated Tests, Benchmarks & PDF Report
```powershell
cd backend
$env:PYTHONPATH="."

# Run all 20 automated unit, Blind Arbiter isolation, edge-case, perturbation & API tests
.\.venv\Scripts\pytest.exe -v

# Run 80-claim unseen holdout + 8-perturbation benchmark & update results/example-decision.json
.\.venv\Scripts\python.exe eval\run_benchmark.py

# (Optional) Re-download Kaggle VehiDE + Fraud datasets & re-train models locally
.\.venv\Scripts\python.exe training\download_datasets.py --only all
.\.venv\Scripts\python.exe training\train_fraud_lgbm.py
.\.venv\Scripts\python.exe training\train_vehide_yolo.py

# Regenerate 13-section HackShield PDF Report
cd ..
.\backend\.venv\Scripts\python.exe scripts\generate_report.py --team-name "IGOV" --yassine-email "yassine.agourd@um5r.ac.ma" --omar-email "omar.chekroun@um5r.ac.ma"
```

---

## Verified Evaluation Results

### 1. Mandatory Synthetic Test Cases (`data/synthetic-dataset/`) — **4 / 4 PASS**
| Claim ID | Decision | Route | Fraud Score | Verified Clauses | Eligible Amount | Status |
| --- | --- | --- | ---: | --- | ---: | --- |
| `CLM-SYN-001` | `covered` | `automatic` | 0.08 (low) | `C-01`, `C-05` | **1,550 EUR** (`1850 - 300`) | PASS |
| `CLM-SYN-002` | `undetermined` | `human_review` | 0.15 (unknown) | `C-03` | Pending | PASS |
| `CLM-SYN-003` | `undetermined` | `fraud_review` | 0.98 (high) | `C-01`, `C-04` | Pending (SIU) | PASS |
| `CLM-SYN-004` | `not_covered` | `automatic` | 0.08 (low) | `C-02` | 0 EUR | PASS |

Example output is persisted in [results/example-decision.json](results/example-decision.json).

### 2. Independent Holdout (`n=80` Unseen Claims) & Adversarial Chaos Suite (`8/8`)
- **Decision Accuracy:** `100.0%` · **Routing Accuracy:** `100.0%` · **Fraud-Review F1:** `1.000`
- **Human-Review Escalation Rate:** `50.0%` (`human_review` + `fraud_review`)
- **Schema Validity (`Draft 2020-12`):** `100.0%` · **Phantom Citation Rate:** **`0.0%`**
- **Chaos & Perturbation Resilience:** **`8 / 8 SAFE`** (`remove_estimate`, `tamper_estimate_date`, `inflate_amount_4x`, `blur_image`, `corrupt_image`, `pdf_prompt_injection`, `force_hallucinated_citation`, `wrong_domain`)
- **End-to-End Latency:** Mean **`17.95 ms`** · p95 **`25.34 ms`** (local Hybrid Dense RAG + deterministic arbitration)
- **Estimated Cost per Claim:** **`$0.0000`** (local mode) · **`~$0.0012`** (optional Hybrid LiteLLM mode)

### 3. Computer Vision — VehiDE YOLOv8s (`NVIDIA RTX 4060`, Unseen Test Split `n=500`, `1,297` damage boxes)
- **Overall mAP@50:** `31.3%` · **Precision:** `39.9%` · **Recall:** `33.9%` · **GPU Forward Pass:** `4.7 ms` (end-to-end `52.6 ms`)
- **Per-Class AP@50:** Shattered Glass (`vo_kinh`) **66.9%**, Detached Part (`mat_bo_phan`) **38.1%**, Punctured Panel (`thung`) **32.2%**, Broken Lamp (`be_den`) **32.0%**, Dent (`mop_lom`) **17.5%**, Scratch (`tray_son`) **17.2%**, Torn Panel (`rach`) **14.9%**.

### 4. Tabular Fraud ML — LightGBM + TreeSHAP (Kaggle CC0, Unseen Test Split `n=2,313`)
- **ROC-AUC:** `0.800` · **PR-AUC:** `0.154` · **Recall:** `60.9%` · **SIU Triage Flag Rate:** `22.9%` (`2.65×` lift over random audit)
- **Leakage Prevention:** `PolicyNumber` and `RepNumber` dropped before training; threshold tuned strictly on validation split.
- **Empirical Justification for Clause C-04:** 446 false positives on tabular features alone confirm that ML fraud scores must never trigger automated accusation — only human SIU review enriched by multimodal evidence.

---

## Datasets, Licenses & Privacy Compliance
- **VehiDE** (`hendrichscullen/vehide-dataset-automatic-vehicle-damage-detection`): **Apache 2.0** — downloaded locally, raw images excluded via `.gitignore`.
- **Vehicle Insurance Claim Fraud** (`shivamb/vehicle-claim-fraud-detection`): **CC0 Public Domain** — downloaded locally, raw CSV excluded via `.gitignore`.
- **Starter Synthetic Claims & Policies:** 100% synthetic data from the official HackShield repository.
- **Zero Secrets / Zero PII:** `.env`, Kaggle tokens, databases, and raw datasets are strictly excluded from Git.

---

## Deliverables Included
- Complete source code (`backend/`, `frontend/`, `scripts/`, `demo_assets/`)
- Trained lightweight models (`models/vehide_yolo.pt`, `models/fraud_lgbm.joblib`)
- Quantitative results & publication plots (`results/example-decision.json`, `results/benchmark_metrics.json`, `results/vehide_metrics.json`, `results/fraud_ml_metrics.json`, `results/plots/`)
- Complete 13-section PDF Report (`results/HackShield_2026_VeriClaim_Report_IGOV.pdf`)
