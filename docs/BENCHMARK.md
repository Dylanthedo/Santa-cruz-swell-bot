# Historical wave comparisons

The experimental 46269 benchmark requires stored discovery for its exact published point, PZZ535 and MTR/91,65, including matching raw grid identifiers. Missing or contradictory evidence excludes that forecast. Older archives without these products remain unverified. Source failures remain in the original read-only archive. Revalidate the mapping before using another cell.

Review PRR_kwDOWWagPs8AAAABfeJ_NQ on 25762d2701b95a9c085fca81dbe5174000af5a60 requested archive-level verification.

### Counting rules

Only runs at the benchmark key enter this report. Missing station data counts runs without a normalized observation. A station failure flag, malformed observation, wrong source, absent wave measurement or observation retrieved before measurement instead counts as a rejected run. Eligible observations are unique UTC observation times after excluding conflicting heights.

Geography/grid and invalid-source exclusions count wave-bearing forecast records. Eligible forecast intervals count unique issuance/start/end tuples before alignment. The no-alignment count is per eligible record with no eligible observation in its half-open interval. Late retrieval counts record–observation attempts at or after observation time. These operational counts can increase with repeated polling. They measure different stages and should not be added together.

A matched pair counts once per observation time and issue time across all intervals, even across identical polls. Conflicting repeated errors exclude the whole pair. Bucket boundaries and error definitions remain unchanged. Zero pairs yields no bias or MAE. Diagnostics omit raw products and coordinates. Errors remain exploratory and cannot influence live status.
