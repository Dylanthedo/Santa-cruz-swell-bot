# Phase 9 validation · issue #1

## Decision

Keep the live gate. No rental boundary or representative grid has been approved. **Live assessments remain UNKNOWN unless a recognized applicable hazard produces BLOCKED.** A quiet alert snapshot, a gap in modeled waves and missing observations never establish future clearance. Threshold breaches and the worst contributing source intervals remain available independently. Nothing here certifies boating safety.

## Geography and direct reads

Read-only probes on 17 December 2026 UTC used published locations. These are research points, not rental recommendations or CLI defaults. The [NWS point service](https://www.weather.gov/documentation/services-web-api) returned [Monterey Bay PZZ535](https://www.weather.gov/marine/mtrmz) for all three, despite distinct grid cells.

| Source | Probe latitude, longitude | NWS grid | Role |
|---|---|---|---|
| [CDIP MOP SC150](https://cdip.ucsd.edu/mops/?mop=SC150&xitem=info) | 36.94408, -122.02505, queried as [36.9441, -122.0251](https://api.weather.gov/points/36.9441,-122.0251) | MTR 91,66 | Nearshore model at 15.03 m depth, 767 m transect length. Rounding for discovery does not prove collocation. |
| [NDBC 46269 / Scripps 254](https://www.ndbc.noaa.gov/station_page.php?station=46269) | [36.934, -122.034](https://api.weather.gov/points/36.934,-122.034) | MTR 91,65 | Point Santa Cruz, 20 m depth. No recent reports and realtime2 HTTP 404. |
| [NDBC 46236 / Scripps 156](https://www.ndbc.noaa.gov/station_page.php?station=46236) | [36.759, -121.95](https://api.weather.gov/points/36.759,-121.95) | MTR 92,57 | Monterey Canyon Outer. Context only. |

The zone query runs only after exact NWS zone discovery. Zone-wide warnings are conservative regional evidence, not proof of a point impact. A different or absent zone leaves coverage unverified. Grid IDs are checked against the discovery URL when available. A mismatch discards that grid. Missing identity is flagged. Each reading is tied to the requested point or its native station. No extrapolation or shelter factors.

## Source horizons and limitations

At 23:40:46 UTC the [raw grid](https://api.weather.gov/gridpoints/MTR/91,66) reported updateTime 20:26:21 UTC, validTimes starting December 17 at 14:00 UTC for 7 days 11 hours. These are observed last interval ends, not guarantees of contiguous coverage. All times below are UTC in December 2026.

| Grid fields | Last end | Native units |
|---|---|---|
| Wind, gust, direction | 25th 03:00 | km/h, degrees |
| Visibility | 19th 01:00 | metres |
| Wave height, wind wave height | 24th 06:00 | metres |
| Primary swell height and direction | 23rd 00:00 | metres, degrees |
| Secondary swell height and direction | 23rd 00:00 | metres, degrees |
| Hazards | 20th 08:00 | One empty array interval |

wavePeriod and wavePeriod2 appeared in seconds. Their raw identities are retained without assigning either to a specific swell partition. The grid did not establish partition-specific periods. Use of wind wave height as the chop proxy and regional grid representativeness still need evaluation. Per-field missing layers, nulls, bad units and invalid rows are recorded, leaving other layers intact.

[Direct CDIP SC150 forecast](https://thredds.cdip.ucsd.edu/thredds/dodsC/cdip/model/MOP_alongshore/SC150_forecast.nc.html) returned dataset creation 19:39:38 UTC, December 17. Creation is a publication proxy, not the initialization time of an underlying model. OPeNDAP metadata and ASCII supplied waveTime, waveTimeBounds, primary QC, Hs in metres, peak period in seconds, peak direction in true degrees, coordinates and depth. 80 samples passed primary QC. Declared coverage began December 13 at 23:30 and ended December 23 at 23:30. Actual last cell ended at 21:30. One-hour cells three hours apart leave two-hour gaps. No interpolation, backfilled forecast credit or substitution for NWS. The separate metadata and data reads are not atomic.

[NDBC observations](https://www.ndbc.noaa.gov/obsdes.shtml) use station UTC time. Latest rows in the probe were 23:00 for 46236 and 23:10 for [46042](https://www.ndbc.noaa.gov/station_page.php?station=46042). Both are independent context from the requested location. Each Scripps instrument is counted once. Neither replaces 46269. Tides remain contextual predictions.

## Hazard and age policy

The [point](https://api.weather.gov/alerts/active?point=36.9441,-122.0251) and [zone](https://api.weather.gov/alerts/active?zone=PZZ535) collections both reported updated 23:36:42 UTC with zero features and no continuation. These checks indicate no known active event in those snapshots only. Follow up to five same-scope NWS pages per query. Reject changed hosts and filters. Explicit newer CAP Update and Cancel references supersede older IDs within that scope. Expired messages are excluded. Malformed, unsupported or partial evidence is flagged. Recognized positive evidence from surviving sources still blocks overlapping windows. Lifecycle and pagination were exercised offline, not observed live. See [NWS schema](https://api.weather.gov/openapi.json).

The provisional age limits are configurable. Grid age uses updateTime with a 180-minute fallback. Alerts check collection updated and receipt time against 30 minutes, separately honoring issuance, onset, end and expiry. Buoys use observation time with 120 minutes. MOP uses dataset creation with 720 minutes. These are engineering defaults pending cadence validation. Per-request receipt times are saved with the raw products. The two contextual sources cannot clear gaps in critical data.

## Verification and remaining work

An in-memory live run at 23:44:09–10 UTC produced 283 grid records, 80 separate MOP samples and 14 UNKNOWN windows. Grid age exceeded 180 minutes. The 46269 outage remained visible. The above is a historical probe, not a current forecast. Offline tests use controlled inputs, including complete preference equality and missing or conflicting evidence. No outbound sender is enabled.

The offline wave_pair helper accepts only an earlier NWS prediction at the published 46269 point and that station's subsequent wave observation within the half-open validity interval. It records issuance lead and signed error in feet. No valid local pairs were available. No skill, bias, safety or threshold calibration claim is possible. Before operational use, obtain operator boundaries, verify grid and transect relevance and the full regional hazard catalog, confirm product ages and comparable averaging periods, and collect independent prospective matchups across lead times. Owner review is required before any relaxation of the gate.

## PR #2 review corrections

An Update or Cancel may supersede earlier alerts only after its complete reference list passes validation. Mixed valid and invalid references leave the previous warning in effect and mark evidence incomplete. A recognizable positive warning is retained even when its replacement links are unusable.

Continuation URLs must stay on the same HTTPS NWS active-alert endpoint with exactly the original point or zone selection and a single nonempty cursor. An altered, duplicate or unknown filter stops pagination, marks the query incomplete and preserves warnings from preceding pages.

The SC150 parser checks declared array sizes, every cell's metadata bounds, chronological order, non-overlap and prediction time before applying QC. Actual gaps remain missing. **Consistency of the separate metadata and forecast reads remains unverified.** These structural checks cannot prove both came from the same model run. MOP remains contextual only.

### CAP identity verification

Within each alert query, collect identities across all pages before applying updates or cancellations. A reference must resolve to an unambiguous older predecessor. Supplied issue timestamps must match the same instant, and supplied sender identifiers must agree. Missing predecessors or conflicting duplicate messages mark the snapshot incomplete and prevent that operation from suppressing any warning. A positive update still contributes its own overlapping warning. This does not establish future hazard coverage.

### Window evidence intervals

Each stored result includes UTC evidence intervals clipped to the window. Missing and conflicting fields are reported between consecutive evidence boundaries. Stale or future records and explicit warnings retain their source. An outage or incomplete alert snapshot remains a separate run diagnostic. No confidence scores or clearance are inferred from absent data. Older snapshots lack interval details.

## Phase 18 · SC150 provenance

The historical probe above used a publication proxy. New snapshots keep metadata creation, metadata receipt and data receipt separate. Neither the forecast issue time nor common run identity can be established from these responses. Matching names, dimensions, time bounds and nearby receipts do not prove identity. Valid samples are unverified context only, stored outside the decision records. The age check concerns metadata only. Missing components, invalid structures, contradictory coverage or impossible creation times leave raw available evidence and diagnostics without normalized samples. Older archives are unchanged.
