# Development log

- Issue #21 · Phase 19 from 0243089. Count benchmark eligibility, alignment and conflict exclusions without changing valid pair weighting. Phase 18 was published independently in PR #23.
Started on develop from Phase 1 checkpoint 8d185fd. The approved autonomous run supersedes the Phase 1 hold. No separate overnight phase specification was available. Following DESIGN.md in order, combining ingestion and normalization across phases 2 and 3. Local commits only. No delivery or deployment.

- Phase 2 • Add isolated HTTPX product readers and guarded NWS discovery. 43 tests passed, lint and formatting passed.

- Phase 3 • Normalize grid intervals and separate buoy observations and tide events. 50 tests passed, lint and formatting passed.

- Phase 4 • Check full critical coverage and retain overlapping marine alerts. 53 tests passed, lint and formatting passed.

- Phase 5 • Evaluate independent local windows with hazard and uncertainty precedence. 61 tests passed, lint and formatting passed.

- Phase 6 • Persist versioned SQLite run snapshots and atomic window history. 62 tests passed, lint and formatting passed.

- Phase 7 • Queue local transition previews atomically without delivery. 63 tests passed, lint and formatting passed.

- Phase 8 • Connect opt-in foreground monitoring with outage handling and overlap protection. 68 tests passed, lint and formatting passed.

- Phase 8 review • Preserve explicit NWS grid warnings during independent feed failures. 69 tests passed, lint and formatting passed.

- Phase 9 · Issue #1. Verified point and marine-zone discovery, individual retrieval times, direct SC150 model samples and missing Point Santa Cruz observations. Added source diagnostics, independent layer handling, lifecycle tests and offline wave pairing. See [validation report](VALIDATION_REPORT.md). Live gate retained.

- Draft review · Exercised the full service with complete boundary measurements, missing visibility, zone-only alerts, conflicting grid entries and future grid issuance. Fixed misleading empty-grid diagnostics for overlapping warnings and future products. All 87 tests pass.

- PR #2 independent review of a527aa9 · Fixed atomic CAP replacement, strict active-alert pagination and per-cell SC150 validation. Added 29 offline regression cases. All 116 tests and both Ruff checks passed locally. No change to the live gate.

## GitHub review ledger

Find the correction SHA with `git log -S '<review ID>' -- docs/PROGRESS.md` for new entries. Check current feedback and head before repeating work.

| PR | Review ID | Reviewed commit | Resolution |
|---|---|---|---|
| 2 | PRR_kwDOWWagPs8AAAABfZvqdg | a527aa9a3d5b02533c33199eff5186f0aa164cb1 | Fixed by 853a1d2. Confirmed in follow-up. |
| 2 | PRR_kwDOWWagPs8AAAABfZzuqQ | 853a1d2d481d6ce51b3606569c173cf460af5599 | Resolve predecessor identities across pages before suppression. Ten new regressions, 126 tests passed locally. |

- Phase 10 · Issue #3 · Validate dated candidate polygons and report point, zone and grid evidence without granting permission. Operator boundaries remain unknown.

- Phase 11 · Issue #4 · Report deduplicated prospective wave errors by lead group. No local skill estimate without comparable observations. Adopt the owner efficiency policy at this checkpoint.

- PR #11 review PRR_kwDOWWagPs8AAAABfeHGcQ on c793211e69600a1fb2389f7d0c476a95cb37d888 found no actionable defect.

- Phase 12 · Issue #5 · Persist clipped evidence intervals for missing, stale and conflicting inputs and known warnings, independently for both windows.

- Phase 13 · Issue #6 · Render the latest archived run offline with local times, source intervals, missing evidence and explicit limits.

- Phase 14 · Issue #7 · Export responsive offline snapshots with escaped evidence, visible status labels, restrictive content policy and no overwrite.

## Stacked development reviews

- PR #12 PRR_kwDOWWagPs8AAAABfeKmkA on bc6c1ee. Point identity corrected in fdbb528.
- PR #13 PRR_kwDOWWagPs8AAAABfeJ_NQ on 25762d2. Benchmark exclusions corrected in 3c980a0.
- PR #14 PRR_kwDOWWagPs8AAAABfeMM9w on aef2889 and PR #15 PRR_kwDOWWagPs8AAAABfeMQaw on 9d51447 found no additional scoped defect.
- PR #16 PRR_kwDOWWagPs8AAAABfeMVew on 9bd437a. Enforce the ignored private export suffix in the CLI. See the commit introducing this entry.

- Phase 15 · Issue #8 · Simulate only recent unsuperseded transition previews from read-only history with no transport or credential access.

- Phase 16 · Issue #9 · Exercise timeout limits, rollback, restart deduplication and SQLite backup integrity across 48 simulated outage polls.

- PRs #12, #13 and #14 follow-ups PRR_kwDOWWagPs8AAAABfeORkw (fdbb528), PRR_kwDOWWagPs8AAAABfeOVUw (3c980a0) and PRR_kwDOWWagPs8AAAABfeOaTQ (ddd7783) confirmed the geographic corrections. Release is still blocked.

- Phase 17 · Issue #10 · Provide read-only configuration and SQLite preflight plus recovery and rollback instructions. Even successful local checks keep release blocked.

- PR #19 review PRR_kwDOWWagPs8AAAABfeSmgw on 0249a50aebdbec11d0117e3f04dc3bf15706abed. Reproduced both constraint-stripped copies passing. Require canonical table definitions and non-null relationship keys. Verify real backups stay byte-identical and release blocked.
- No correction requested for reviews PRR_kwDOWWagPs8AAAABfeSOgQ (e0b6b1c), PRR_kwDOWWagPs8AAAABfeSSXA (2ff48cf), PRR_kwDOWWagPs8AAAABfeSWrA (d835089), PRR_kwDOWWagPs8AAAABfeSaWw (6381d2e), PRR_kwDOWWagPs8AAAABfeSeHQ (5a9630a), PRR_kwDOWWagPs8AAAABfeSiMg (151358a).

- PR #24 review PRR_kwDOWWagPs8AAAABffD0Pg on 6cce66887aa5e7755513a965ad2f4b28d2ee13c0. Count non-object forecast records separately from malformed run containers. Preserve usable pairs and expose only aggregate counts. Mixed read-only database regression and malformed container tests passed.

- #30 · Phase 24 · Require integer grid coordinates in archived benchmarks on 33b1925. Require exact stored grid identity without coercion. Reproduced both text-coordinate failures. Fifteen read-only cases verify geography exclusions, unchanged valid bias and MAE, and byte-identical archives. This benchmark cannot establish safety. 194 offline tests and both Ruff checks passed.

- #41 · Phase 29 · Validate buoy timestamp and column alignment on 5dabd1e. Check the documented UTC prefix and units, timestamp shape and equal column counts before extraction. Aligned suffixes and MM remain supported. Equal-width substitutions cannot be detected by layout alone. Offline ingestion tests retain independent warnings and exclude shifted observations from new wave pairs. 210 offline tests and both Ruff checks passed.

- #47 · Phase 32 · Verify archived receipts before wave pairing on b850f49. Reproduced impossible forecast and observation receipts. Check aware completion and explicit product receipts before deduplication. Report exclusions separately and retain independent valid pairs. Legacy records require actual normalized retrieval times. Tested byte-identical synthetic archives. 230 offline tests and both Ruff checks passed.

- PR #50 review 6420975677 (PRR_kwDOWWagPs8AAAABfrhQPQ) on de573455b03054655aaa1f2a271c2f79122c1737. Reproduced eight failures. Duplicate normalized fields count as receipt exclusions without discarding independent sibling records. Both field orders and optional maps tested. 246 tests and both Ruff checks passed.

- #53 · Phase 35 · Check archived wave issue times and native labels on 39c319b. Reject malformed, ambiguous or mismatched grid issue evidence and incompatible wave labels before pairing. Count legacy omissions separately from verified metadata. Synthetic archives cover equivalent offsets, duplicate times and lead-bin changes. No historical updates or decision changes. 266 offline tests and both Ruff checks passed.

- Phase 40 · #64 on codex/phase-40-archived-discovery from #56 d4b9357. Reject repeated JSON members anywhere in the stored point response, including identical repeats. Each affected wave forecast counts once under geography/grid and contributes no benchmark error. Valid sibling runs remain eligible. Reproduced 12 failures before correction. Read-only analysis cannot recover ambiguous routes.
