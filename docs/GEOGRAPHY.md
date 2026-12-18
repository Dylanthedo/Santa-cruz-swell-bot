# Candidate area evidence

The default is null. Leave it null without a dated source. Use the ignored local config.yaml to supply a candidate_area mapping containing source (a non-secret reference), observed_on and expires_on (inclusive local calendar dates), zone (PZZ plus three digits), grid (office/X,Y), and vertices. Each vertex is a mapping with decimal latitude and longitude. Supply three to 100 unique perimeter points in order without repeating the first. Use only a simple local polygon with no holes, crossing edges, redundant collinear corners or dateline crossing.

The CLI still requires an explicit point for monitoring. It compares that point against straight edges in latitude/longitude, distinguishes boundaries and checks discovery metadata and the run date. History retains the settings snapshot and diagnostics. A match does not verify future dates, navigability, exclusions or permission. Do not use a polygon to approximate missing operator restrictions. No operator boundaries have been supplied. Live UNKNOWN and BLOCKED restrictions remain unconditional.

Require a returned GeoJSON Point in longitude, latitude order. Compare the two finite numbers at parsed numeric precision with zero tolerance. Supply the exact published precision to the request. If NWS rounds a coordinate, omit the discovered zone and grid and flag the mismatch. Independent point warnings remain applicable.

Review PRR_kwDOWWagPs8AAAABfeKmkA on bc6c1ee5ee686685d7003f1cca7362014e2e027b prompted this check.

The poll and each window start are checked against inclusive Pacific calendar dates. Future observations remain unverified at poll time, even for later windows. Each stored window carries its own date check for console, historical report and dashboard display. Older results without this check say so. Date coverage cannot override a geographic mismatch or establish operator permission.
