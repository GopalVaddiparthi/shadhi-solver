# Shaadi Seating Solver — Exhaustive 241,400-Rule + Multi-Condition Verification Report

**Dataset:** `data/shaadi_400_guests.csv` (`400` guests `G001`–`G400`, including `40` pinned VIPs `G001`–`G040` across `T01`–`T04`)  
**Banquet Layout:** `40` tables (`T01`–`T40`, `10` seats/table = `400/400` seats, 100% capacity) across 5 hall zones (`Mandap Front`, `Bride Pavilion`, `Groom Pavilion`, `Central Courtyard`, `Garden Lounge`)  
**Solver Mode:** `auto_converge=True`, `max_time_ms=8000` (`scripts/exhaustive_241400_sweep.py` on 12 CPU workers)

---

## 1. Exhaustive Verification Summary (`243,900` Total Solves — `0` Failures)

| Sweep | Total Configs | Solvable Passed | Impossible Passed | Failures | Min (ms) | Median (ms) | Mean (ms) | P99 (ms) | Max (ms) |
| :--- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| **1. `must_separate` (All 79,800 pairs)** | 79,800 | 79,620 / 79,620 (100%) | 180 / 180 (100%) | **0** | 41.33 | 99.09 | 99.38 | 152.27 | 256.24 |
| **2. `must_sit_together` (All 79,800 pairs)** | 79,800 | 64,800 / 64,800 (100%) | 15,000 / 15,000 (100%) | **0** | 42.64 | 325.56 | 296.28 | 464.96 | 2,316.96 |
| **3. `prefer_together` (All 79,800 pairs, w=100)** | 79,800 | 64,800 / 64,800 (100%) | 15,000 / 15,000 (100%) | **0** | 40.10 | 101.13 | 119.87 | 258.04 | 318.75 |
| **4. `zone_preference` (400 guests × 5 zones)** | 2,000 | 1,840 / 1,840 (100%) | 160 / 160 (100%) | **0** | 42.11 | 88.68 | 91.02 | 150.26 | 194.37 |
| **5. Multi-Condition Interactions** | 2,500 | 2,000 / 2,000 (100%) | 500 / 500 (100%) | **0** | 51.00 | 239.46 | 317.10 | 650.50 | 730.36 |
| **TOTAL** | **243,900** | **213,060 / 213,060 (100%)** | **30,840 / 30,840 (100%)** | **0** | — | — | — | — | — |

---

## 2. Before-Fix vs. After-Fix Pass Rates

- **Initial Sweep (`must_sit_together` before fix):** `9,311` failures out of the first `10,000` pairs (`impossible_pass=560/9,871`) because unpinned partners attempting to join a `10/10` pinned table (`T01`–`T04`) lacked a `Pinned Table Full` pre-solve diagnostic, leaving `conflict_explanations` empty and triggering 6 unnecessary reheats (~25 solves/s).
- **After Fix:** Added `Pinned Table Full` detection in `conflict_explanations` and targeted O(1)-delta affinity/zone swaps at 100% capacity, achieving **100.00% pass rate (`0` failures across all `243,900` solves)**.

---

## 3. Algorithmic Improvements in `src/shadhi_solver/solver.py`

1. **Pre-Solve Conflict Diagnostics (`conflict_explanations`):**
   - Detects same-table pinned grudges, cross-table pinned couples, **full-pinned-table `must_sit_together` overflows (`Pinned Table Full`)**, `> max_table_cap` connected chains, and circular contradictions (`A=B, B=C, A!=C`).
2. **Connected-Component Pinned-Anchor Initialization:**
   - Anchors unpinned partners of pinned guests onto the pinned guest's `fixed_table_id` when seats are available, before placing unpinned clusters.
3. **Targeted O(1)-Delta Affinity & Zone Swaps:**
   - At 100% (`400/400`) capacity where single-guest relocations cannot fire, directly swaps an unsatisfied `prefer_together` or `zone_preference` guest with a non-pinned guest at the target partner's table or target zone.
4. **Block-Aware SA Moves & Adaptive Auto-Convergence:**
   - Relocates/swaps atomic `must_sit_together` blocks, uses plateau early-stopping (`stagnation_steps >= max(4000, n * 15)`), and runs up to 6 escalating reheats within `max_time_ms` if `hard_violations > theoretical_min_hv`.
