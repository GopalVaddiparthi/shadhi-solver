# Shaadi Seating Solver — 400-Guest Exhaustive Audit Report

**Dataset:** 400 guests (`data/shaadi_400_guests.csv`) across 40 tables (`T01`–`T40`, 10 seats/table = 400/400 seats, 100% capacity).  
**Test Suite:** `pytest` — **8/8 passed in 0.48s**.

## Before vs. After Results (`scripts/exhaustive_audit.py`)

| Case | Scenario (400 Guests / 40 Tables) | Before Status (Hard / Soft) | After Status (Hard / Soft) | After Pure Affinity | After Solve Time |
| :--- | :--- | :--- | :--- | ---: | ---: |
| **Case A** | 400-Guest Baseline (`0` rules, 40 pinned VIPs) | `OPTIMAL` (`0` / `0`) — 42.72 ms | **`OPTIMAL` (`0` / `0`)** | 1,696.0 | **50.48 ms** |
| **Case B** | 40 cross-family `must_separate` grudges | `OPTIMAL` (`0` / `0`) — 55.08 ms | **`OPTIMAL` (`0` / `0`)** | 1,603.0 | **87.04 ms** |
| **Case C** | 25 couples + 5 trios + 3 family chains + pinned anchor | `FEASIBLE` (`1` / `0`) — 43.02 ms | **`OPTIMAL` (`0` / `0`)** | 2,022.0 | **130.49 ms** |
| **Case D** | 50 competing `prefer_together` (weights 10–100) | `OPTIMAL` (`0` / `0`) — 80.75 ms | **`OPTIMAL` (`0` / `0`)** | 4,186.0 | **44.58 ms** |
| **Case E** | 40 `zone_preference` across 5 hall zones | `OPTIMAL` (`0` / `0`) — 75.63 ms | **`OPTIMAL` (`0` / `0`)** | 2,694.0 | **53.84 ms** |
| **Case F** | Combined Stress (25 sep, 20 tog, 40 pref, 30 zone) | `OPTIMAL` (`0` / `7`) — 66.22 ms | **`OPTIMAL` (`0` / `1`)** | 3,262.0 | **178.37 ms** |
| **Case G** | Contradictory / Impossible Rules (4 conflicts) | `FEASIBLE` (`4` / `0`, no diagnostics) | **`FEASIBLE` (`4` / `0`, 4 diagnostics)** | 1,373.0 | **93.42 ms** |

## Key Improvements Implemented
1. **Connected-Component Pinned-Anchor Initialization (`src/shadhi_solver/solver.py`):** Unpinned partners of pinned guests are anchored onto the pinned guest's `fixed_table_id` during initialization, resolving the Case C pinned-anchor trap (`hard=1 -> 0`).
2. **Block-Aware SA Moves & Multi-Start Reheating (`src/shadhi_solver/solver.py`):** Atomic `must_sit_together` blocks relocate/swap together under 100% capacity, with automatic reheating if hard violations remain.
3. **Pre-Solve Conflict Diagnostics (`src/shadhi_solver/models.py`, `solver.py`, `RulesStep.tsx`, `FloorPlanStep.tsx`):** Detects and explains same-table pinned grudges, different-table pinned couples, `> 10` guest chains, and circular contradictions both pre-add in the UI and in `SolveResponse.conflict_explanations`.
4. **Frontend & Lambda Packaging:** Bundled `frontend/dist/index.html` + `frontend/dist/assets/app.js` via `esbuild-wasm` (`tsc --noEmit` clean) and repackaged `dist/shaadi_solver_lambda.zip` (3.80 MB).
