# Shaadi Seating Solver

A constraint-based Indian wedding banquet seating optimizer built for **400+ guests, 40+ tables, hard grudges, couples, and hall zone preferences** in under **500 ms**.

---

## Architecture Overview

1. **3-Step React + Tailwind CSS v4 Frontend (`frontend/`)**
   - Luxury Indian wedding planner aesthetic (**Ivory `#FAF6F0`**, **Deep Maroon `#6B1D2F`**, **Antique Gold `#C59B27`**, **Emerald `#15803D`**, **Crimson `#B91C1C`**) with `Playfair Display` + `Inter`.
   - **Step 1 — Guests (`GuestsStep`)**: KPI summary cards, single-guest form (`side`, `group`, `vip`, `dietary`, `fixed_table_id`), CSV/JSON bulk import & export, and searchable roster.
   - **Step 2 — Rules (`RulesStep`)**: Visual rule builder for `must_separate` (hard grudge), `must_sit_together` (couple/family), `prefer_together` (soft bond), and `zone_preference` (`mandap_front`, `family_wing`, `friends_lounge`, `general`).
   - **Step 3 — Floor Plan (`FloorPlanStep`)**: One-click **400-Guest Royal Wedding Preset**, live API endpoint switcher (`http://127.0.0.1:8000` or AWS API Gateway URL), executive KPI strip (`status`, `hard_violations`, pure `affinity_score`, `solve_time_ms`), and zone-grouped table cards with Bride/Groom balance bars and conflict highlights.

2. **Python O(1) Delta Simulated Annealing Engine (`src/shadhi_solver/`)**
   - **Strict Pydantic v2 Validation (`models.py`)**: Enforces safety bounds (`MAX_GUESTS = 500`, `MAX_TABLES = 60`, `MAX_ITERATIONS = 25,000`), unique IDs, and foreign-key checks, while separating pure `affinity_score` from internal penalty weights.
   - **O(1) Delta Evaluation (`solver.py`)**: Maintains a running `table_guest_affinity[t][g]` matrix and `zone_bonus[t][g]` table so both relocate and swap moves evaluate in **O(1)** time, keeping 400-guest / 10,000-iteration runs well under **500 ms**.

3. **AWS Serverless Stack (`infra/`)**
   - **API Gateway HTTP API (`ShaadiSolverHttpApi`)**: CORS (`GET, POST, OPTIONS`) and stage throttling (`ThrottlingRateLimit: 20`, `ThrottlingBurstLimit: 40`).
   - **Synchronous Express Step Functions (`ShaadiSeatingWorkflow` in `infra/statemachine.asl.json`)**:
     1. `ValidateAndNormalize` &rarr; `ValidateFunction` (`shadhi_solver.handler.validate_and_normalize_handler`) with `Catch` returning structured `422` errors.
     2. `SolveSeatingConstraints` &rarr; `SolverFunction` (`shadhi_solver.handler.optimize_seating_handler`) with exponential backoff `Retry` and `Catch` returning structured `500` errors.
   - **Least-Privilege IAM**: Scoped strictly to `lambda:InvokeFunction`, `states:StartSyncExecution`, and CloudWatch Logs.
   - **Health Route**: `GET /health` &rarr; `HealthFunction` (`shadhi_solver.handler.lambda_handler`).

---

## Windows PowerShell Quick Start

### 1. Run Backend Unit Tests (`pytest`)
```powershell
uv run pytest
```

### 2. Build the React + Tailwind v4 Frontend
```powershell
cd frontend
npm install
npm run build
cd ..
```

### 3. Launch the Local Full-Stack Server
Serves the compiled React SPA from `frontend/dist/` and routes `POST /solve` through the two-stage Step Functions handler pipeline (`validate_and_normalize_handler` &rarr; `optimize_seating_handler`):
```powershell
uv run python -m shadhi_solver.local_server
```
Open `http://127.0.0.1:8000` in your browser.

---

## Deploy to AWS

### Option A: AWS SAM (Step Functions Express + HTTP API)
```powershell
sam build --template-file infra/template.yaml
sam deploy --guided
```

### Option B: Direct ZIP Fallback (No S3 Required)
If S3 bucket listing is restricted by an AWS Organizations SCP, deploy directly via `aws lambda` and `aws apigatewayv2`:
```powershell
.\infra\deploy_direct.ps1 -Region us-east-1
```
Copy the printed `ApiEndpoint` URL into the **API Endpoint** input in the header of the React UI.
