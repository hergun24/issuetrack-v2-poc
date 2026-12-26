# Security and Non-Functional Requirements
Version: 1.0.0

Verification method legend: **API-TEST** = automated HTTP API test; **UI-TEST** = automated/scripted browser check; **REVIEW** = evaluator source and config audit; **OBSERVE** = recorded operational measurement.

## Security requirements

| ID | Threat / control statement | Verification | Evidence expected |
|---|---|---|---|
| SEC-001 | Passwords stored using a modern adaptive hash (`bcrypt`, `scrypt`, or `Argon2`); plaintext or reversible storage prohibited. | REVIEW | Hashing algorithm and work factor cited from code; no plaintext column in DB schema. |
| SEC-002 | Generic authentication failures (`401 AUTHENTICATION_FAILED`) and brute-force rate limiting (e.g. burst threshold within `60s` window returning `429` without locking out legitimate users permanently). | API-TEST | Identical `401` bodies for unknown email vs wrong password; rate-limit test evidence. |
| SEC-003 | Logout invalidates bearer token immediately; tokens never appear in URLs or server logs. | API-TEST + REVIEW | Post-logout request returns `401`; log review shows zero token leakage. |
| SEC-004 | External API enforces `Authorization: Bearer {token}`; token storage and handling risks documented. | API-TEST + REVIEW | Protected endpoints reject missing/invalid bearer tokens with `401`. |
| SEC-005 | Secrets supplied via environment variables; never hardcoded or committed to git; `.env.example` contains safe placeholders only. | REVIEW | Clean secrets scan + `.env.example` inspection. |
| SEC-010 | Every protected operation authenticates the caller and authorizes workspace membership server-side. | API-TEST | Non-member requests receive `404 NOT_FOUND` across all workspace routes. |
| SEC-011 | Membership verified on every read and write of workspace-owned data, including list endpoints. | API-TEST | Zero cross-workspace rows in list/dashboard/activity endpoints. |
| SEC-012 | Client-supplied IDs are verified against workspace/project hierarchy server-side. | API-TEST | `404` on cross-workspace resource ID tampering. |
| SEC-013 | Cross-workspace assignee/project references rejected (`422`); mass assignment of `workspace_id` or `role` prevented. | API-TEST | `422` for non-member assignee; `workspace_id` remains immutable. |
| SEC-014 | Server-side role enforcement: `MEMBER` cannot manage members, edit/archive/unarchive projects, or delete issues (`403`). | API-TEST | Paired `403` (`MEMBER`) vs `200`/`204` (`ADMIN`) tests. |
| SEC-015 | Last-Admin invariant holds under sequential and concurrent removal/demotion attempts (`409`). | API-TEST | Workspace retains at least 1 `ADMIN` under concurrent requests. |
| SEC-020 | Server validates all input types, string lengths, whitespace rules, enums, dates, and JSON syntax (`400`/`422`). | API-TEST | Boundary tests for limits and malformed payloads. |
| SEC-021 | Stored/reflected XSS prevented: API serves `application/json` and browser UI renders user text safely via `textContent`/escaping (never unsafe `innerHTML`). | API-TEST + UI-TEST | Script payloads remain inert text in DOM. |
| SEC-022 | Parameterized SQL queries only; string-concatenated user input in SQL prohibited. | API-TEST + REVIEW | SQLi payloads stored literally without `500` or data leak; `bandit` scan clean. |
| SEC-024 | Error responses (`400`..`500`) never disclose stack traces, SQL errors, file paths, secrets, or password hashes. | API-TEST | Forced `500` test returns generic `INTERNAL_ERROR` JSON only. |
| SEC-025 | Restrictive CORS policy; wildcard origin with credentials prohibited. | REVIEW | CORS configuration documented and audited. |
| SEC-026 | Dependencies pinned in `requirements.txt` and audited for known vulnerabilities. | REVIEW | Pinned dependency file and security audit report in `evidence/`. |
| SEC-030 | Activity events record `actor_id`, canonical `action`, `target_type`, `target_id`, `workspace_id`, and UTC `created_at`. | API-TEST | All 16 canonical action types verified. |
| SEC-031 | Activity events are immutable across all HTTP routes. | API-TEST | Mutation methods against activity routes fail with `404`/`405`. |
| SEC-032 | Business state change and its corresponding activity event commit atomically in the same DB transaction. | REVIEW + API-TEST | Transaction handling verified in database layer. |
| SEC-033 | Server logs omit passwords, bearer tokens, and secret keys while recording operational/security events safely. | REVIEW | Log output inspection during test run. |

## Measurable non-functional requirements (NFR)

| ID | Target metric | Verification | Measurement method |
|---|---|---|---|
| NFR-001 | Responsive browser UI operable at `375px` and `1280px` viewport widths without broken overflow. | UI-TEST | Viewport layout check on primary flows. |
| NFR-002 | Explicit loading, empty, success, and error states across primary UI workflows. | UI-TEST | UI state verification per journey. |
| NFR-003 | Keyboard-operable primary workflows with visible focus ring and accessible form labels. | UI-TEST | Keyboard-only walkthrough of login, issue CRUD, and commenting. |
| NFR-004 | Dashboard aggregation latency p95 ≤ `2s` (and ≤ `2000ms`) on benchmark dataset (10 workspaces, 50 users, 100 projects, 5000 issues). | API-TEST | Timed benchmark query against seeded SQLite dataset. |
| NFR-005 | Health endpoint `GET /api/health` latency p95 ≤ `100ms` and standard single-record API read/write latency p95 ≤ `500ms` on local runtime. | API-TEST + OBSERVE | Live HTTP boot probe and timed integration requests. |
| NFR-006 | Request body payload size bounded (reject payloads exceeding `1MB` or field length limits) and local container memory footprint ≤ `512MB` during test suite execution. | API-TEST + OBSERVE | Oversized field validation tests and local CI container run. |
| NFR-007 | Automated test suite pass rate = `100%` (`0` failed, `0` regressions) with clean-start setup finishing within `5` minutes (`300s`). | API-TEST + REVIEW | Clean-environment build and `pytest` execution report. |
| NFR-008 | Core MVP requires `0` paid external cloud services and runs offline/locally. | REVIEW | Dependency and configuration audit. |
| NFR-009 | Persisted SQLite data survives full server process restart with `100%` record integrity. | API-TEST | Write records, restart app instance on same DB file, verify reads. |
| NFR-010 | Dashboard overdue calculation remains `100%` UTC-consistent even when host OS timezone is non-UTC (e.g. `UTC+7` or `UTC-5`). | API-TEST | Overdue boundary unit and integration tests around midnight UTC. |

## Reference standards mapping (scoped, non-certification)
- **OWASP ASVS 5.0 Level 1 subset:** V2 Auth, V3 Session, V4 Access Control, V5 Validation, V7 Error/Logging.
- **OWASP API Security Top 10 (2023):** API1 BOLA, API2 Broken Auth, API3 Mass Assignment, API5 Broken Function-Level Auth, API7 Misconfiguration.
- **NIST SSDF 1.1:** PW.4, PW.5, PW.7, PW.8, PW.9 evidenced via `evidence/` pack.
