# Development log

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

- #36 · Phase 27 · Validate every archived assessment during preflight on 0243089. Stream assessment rows across locations and compare parent keys, status, window and aware instants against serialized details. Reject ambiguous JSON. Accept equivalent offsets and legacy results without interval evidence. Tests verify bounded private diagnostics and byte-identical backups. No classification replay, repair or release approval. 192 offline tests and both Ruff checks passed.

- PR #39 review 6414197739 (PRR_kwDOWWagPs8AAAABflDj6w) on c0baf4edfd8672a37c87edf3c89fc0a9fb66f469. Reproduced acceptance of NaN, Infinity and -Infinity in nested unknown fields of older assessments. Reject these literals during decoding. Valid extensions and legacy rows still pass. Verified bounded diagnostics, unchanged backup bytes, 196 offline tests and both Ruff checks.

- PR #43 review PRR_kwDOWWagPs8AAAABfrMgjg at 07d530e reported no further blocking findings.

- #42 · Phase 30 · Verify simulated previews against archived transitions on 91d4bac. Reuse preflight assessment validation. Compare current and prior records in archive order and render only regenerated, matching transitions. Count suppressed entries without printing stored bodies or locations. Legacy wording is suppressed. Tests cover corrupt, mixed and valid read-only backups. 211 offline tests and both Ruff checks passed.

- PR #45 review 6420648567 (PRR_kwDOWWagPs8AAAABfrNSdw) on fc831c2e1b815174424610ce7c5bae516763718b. Reproduced ambiguous polling intervals in both key orders. Apply the same strict JSON decoder to archived settings and assessments before validation. Suppress unverifiable candidates while preserving independent previews. Verified unchanged archive bytes, 216 passing tests and both Ruff checks.

- PR #49 review PRR_kwDOWWagPs8AAAABfrgqQA at 7e77f1e found no further blocking issues.

- #48 · Phase 33 · Validate archive windows before text and dashboard display on fc57565. Fail closed on unverified parent metadata and withhold inconsistent windows with a bounded count. Preserve verified sibling warnings and legacy rows. Tested both output paths with network disabled, strict preflight rejection and byte-identical synthetic archives. No historical decisions recalculated. 227 offline tests and both Ruff checks passed.

- PR #51 review 6420980387 (PRR_kwDOWWagPs8AAAABfrhiow) on 9f52b40b486e7bf469eb5b066aaa1b4efecfa17a. Reproduced four failures. Require positive intervals contained within the assessment. Display withholds invalid windows and retains sibling warnings. Strict preflight rejects contradictions. Exact bounds, empty evidence and legacy rows remain supported. 233 tests and both Ruff checks passed.

- PR #61 review PRR_kwDOWWagPs8AAAABftAWoQ at ba480b3 reported no blocking findings.

- #60 · Phase 39 · Show archived measurement ages and uncertainty on 1f22c5a. Display issue and receipt times separately from validity. Annotate recorded field conflicts and stale or future evidence only for overlapping spans. Legacy freshness remains unknown. Text and HTML tests preserve independent warnings and unchanged archive bytes. 236 offline tests and both Ruff checks passed.
