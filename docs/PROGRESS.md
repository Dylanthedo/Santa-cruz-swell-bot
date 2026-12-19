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

- Phase 21 #25 on 0243089. Require a list of syntactically valid zone codes containing PZZ535 before zone lifecycle processing. Zone warnings remain regional. Synthetic cross-page changes retain overlapping warnings during point outages. Reviews PRR_kwDOWWagPs8AAAABffBqhw (#19 0243089) and PRR_kwDOWWagPs8AAAABffDxJg (#23 034b871) requested no further corrections.

- PR #27 review 6412115484 (PRR_kwDOWWagPs8AAAABfjEeHA) on 9833a982e6604cb8b8e03c9b4debb79c44067f9f. Reproduced 24 cases of malformed zone duplicates suppressing a verified predecessor. Mark the ID ambiguous across pages. Retain independent positive warnings and incomplete coverage for both page orders, including post-noon onset.

- PR #27 follow-up 6412191114 (PRR_kwDOWWagPs8AAAABfjJFig) on df05b95b5e6403d3c5b4971571dab29ad594e0c4. Reproduced 42 failures before the fix. Reserve CAP IDs before validation and restore eligibility only for valid, consistent copies. Covered both page orders, malformed and future issue times, other early rejections, multi-reference ambiguity and identical valid controls. 284 offline tests and both Ruff checks passed.

- No further correction requested on PR #24 33b1925 PRR_kwDOWWagPs8AAAABfjGTmQ, #27 cdb6417 PRR_kwDOWWagPs8AAAABfjMjng or #28 bcac2d8 PRR_kwDOWWagPs8AAAABfjGWkA.

- #29 · Phase 23 · Preserve warnings across unreliable CAP snapshots on cdb6417. Only fresh pages can authorize lifecycle changes. Retain positive warnings and duplicate conflicts on rejected pages. Existing age limits apply, including the exact boundary. Reproduced 80 failures before correction. 396 offline tests and both Ruff checks passed.

- PR #31 PRR_kwDOWWagPs8AAAABfkC8vw on c50d303c3f395a6aaaf2f9c2d188f6871ddcb497. Reproduced 32 clock rollback failures. Require update ≤ receipt ≤ assessment even for old publication times. 428 offline tests and both Ruff checks passed.

- PR #31 PRR_kwDOWWagPs8AAAABfkFdBw at efb9224 and PR #33 PRR_kwDOWWagPs8AAAABfkIZQg at b9626f1 confirmed prior work without further corrections.

- #34 · Phase 25 · Isolate malformed discovery and alert pagination on efb9224. Reproduced excessive JSON nesting and false terminal metadata failures. Only absent or null pagination ends a query normally. Failed continuations preserve positive evidence and prevent lifecycle removal in that scope. No changes to retry limits or storage errors. 443 offline tests and both Ruff checks passed.

- PR #37 review 6414161217 (PRR_kwDOWWagPs8AAAABflBVQQ) on 0cc5928a9e3f365a8cfab723cfa6775828d2968a. Reproduced 14 malformed or unreliable terminal-page cases. Validate the collection before accepting terminal metadata. Snapshot failures prevent lifecycle removal throughout that query while keeping positive evidence and separate zone processing. All 459 tests and both Ruff checks passed.

- Reviews #37 PRR_kwDOWWagPs8AAAABflFYPQ (cea9999), #38 PRR_kwDOWWagPs8AAAABflCWrw (2f72e13) and #39 PRR_kwDOWWagPs8AAAABflHEMw (91d4bac) confirmed no outstanding correction.

- #40 · Phase 28 · Reject malformed CAP operation fields on cea9999. Reproduced 56 failures. Null or omitted optional timestamps retain fallback behavior. Malformed intervals cannot supply a warning or remove a predecessor. Padded operation IDs cannot retire warnings. Tested both scopes, page orders and afternoon-only overlap. 543 offline tests and both Ruff checks passed.

- PR #45 follow-up PRR_kwDOWWagPs8AAAABfrOZ0A on fc57565 confirmed strict polling interval validation. No remaining finding.

- #46 · Phase 31 · Reject duplicate JSON fields in marine alert queries on 07d530e. Reproduced 28 failures. Reject ambiguous pagination and disable lifecycle removal across affected queries while preserving independent positive features. Raw offline fixtures cover both field orders, page layouts, scopes and windows. 592 offline tests and both Ruff checks passed.

- Reviews #56 PRR_kwDOWWagPs8AAAABfsyP4w (d4b9357) and #57 PRR_kwDOWWagPs8AAAABfsyaOQ (d3f082c) found no blocking issues.

- #58 · Phase 37 · Reject ambiguous NWS discovery routes on 7e77f1e. Shared point decoding rejects ambiguous geometry and parent properties. Duplicated route fields disable only that route. Both orders tested for actual requests, candidate checks, afternoon warning retention and offline delivery. 606 offline tests and both Ruff checks passed.
