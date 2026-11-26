# Architecture and syllabus mapping

## Request paths

```mermaid
flowchart LR
    F[Faculty browser] --> V[Local React server]
    S[Student phone browser] --> V
    V -->|HTTPS /api proxy| G[API Gateway HTTP API]
    G -->|HTTP API events| L[Python AWS Lambda]
    L <-->|Queries and transactions| D[(Amazon DynamoDB)]
    I[AWS IAM execution role] -.->|Grants table access| L
    L -->|Sanitized error events| W[CloudWatch Logs]
```

The React website is served from the demo laptop. Browser API calls go to the same origin and the laptop proxies them to AWS over HTTPS. The QR token is in the student link's fragment, then sent as a lookup header or in the check-in body. AWS credentials stay with the Lambda role and administrator tools.

## DynamoDB table

The table uses a string partition key `pk` and sort key `sk`. Each course groups its metadata, current roster and sessions. Marks use a separate partition per session. Every usual read uses a key lookup or a partition query. Both query iteration and session writes are supported without secondary indexes.

| Partition key | Sort key | Purpose |
| --- | --- | --- |
| `FACULTY#email` | `PROFILE` | Faculty name and salted PBKDF2-SHA256 password hash |
| `FACULTY#email` | `COURSE#courseId` | Courses assigned to the faculty member |
| `COURSE#courseId` | `META` | Course name, code, owner, and roster-completeness flag |
| `COURSE#courseId` | `STUDENT#rollNumber` | Enrollment and salted credential hash |
| `COURSE#courseId` | `SESSION#id` | Session state, start, expiry, rotation nonce, and roster snapshot |
| `MARK#courseId.id` | `STUDENT#rollNumber` | Durable unique mark and server timestamp |
| `AUTH#tokenDigest` | `SESSION` | Revocable eight-hour faculty or course-scoped student sign-in |
| `COURSE#courseId` | `CORRECTION#sessionId#roll` | Review case and its current outcome |
| `COURSE#courseId` | `AUDIT#sessionId#roll#eventNumber` | Submission and decision events |
| `RATE#hashedKey` | time bucket | Atomic counters keyed by source IP and account or roll number |

A request identifier makes session creation idempotent within a course. Lambda uses an HMAC of the session ID and random nonce to recover the active QR token without storing the token. Refresh replaces the nonce. Closing or expiry prevents writes. DynamoDB checks the current session nonce, state and expiry, and the verified enrollment credential, in the same transaction that conditionally inserts a mark. Two successful inserts for the same session and roll number are impossible. TTL eventually cleans up expired authentication and rate-limit rows. Lambda enforces expiry at request time.

Roster snapshots preserve the students eligible when a session started. Reports display absent only for an ended session with a complete roster. Student percentages use sessions in which that student was listed and the session has ended by closure or expiry. An incomplete roster still allows calculation for a known eligible student. Dashboard averages use only completed sessions with full rosters, and divide total present marks by total eligible check-ins. Zero eligible sessions display a dash.

## Corrections and calculator

A student portal login uses one enrollment's course ID, roll number, and existing hashed access credential. Only that enrollment can see its records or request a correction. Faculty review requests for courses they own. An approval conditionally writes the attendance mark, case decision, and audit event in one transaction. Audit events record the actor, timestamp, note, and status before and after review. A rejection also records a decision and audit event. Reports use the corrected mark and expose its source.

The calculator rounds up 75% of counted completed sessions plus expected remaining sessions, then subtracts sessions attended. It shows the number the student must attend, how many they can miss, or the best achievable percentage. A missing mark on an incomplete roster is unverified and excluded from the calculator.

## REST endpoints

| Method | Path | Behavior |
| --- | --- | --- |
| POST | `/api/auth/login` | Check faculty credentials and issue a bearer token |
| GET / POST | `/api/auth/me`, `/api/auth/logout` | Inspect or revoke an authenticated session |
| POST | `/api/student/login`, `/api/student/logout` | Open or revoke a course-scoped student session |
| GET | `/api/student/attendance` | Read own verified counts, history and requests |
| POST | `/api/student/corrections` | Request correction of a verified absence |
| GET / POST | `/api/corrections`, `/api/corrections/review` | List or decide corrections for an owned course |
| GET | `/api/courses` | Fetch assigned courses |
| GET | `/api/dashboard?courseId=…` | Aggregate all assigned courses or one selected course |
| POST / GET | `/api/sessions` | Create or list sessions |
| GET | `/api/sessions/{id}` | Read session, count, and current QR token if active |
| POST | `/api/sessions/{id}/close` | End check-in |
| POST | `/api/sessions/{id}/refresh-qr` | Replace QR token while retaining expiry |
| GET | `/api/sessions/{id}/attendance` | Fetch roster status and timestamps |
| GET | `/api/students/summary?courseId=…` | Fetch per-student percentages for a course |
| GET | `/api/students/{rollNumber}/attendance?courseId=…` | Fetch a single student summary |
| GET | `/api/reports/export?sessionId=…` | Download a session CSV |
| GET | `/api/check-in/session?id=…` | Read public session details with the `X-Check-In-Token` header |
| POST | `/api/check-in` | Validate the token, roll, and credential, then mark attendance |

Faculty endpoints require a bearer token and session/course ownership. Expected errors use JSON `code` and `message` fields. Examples include 401 credential or sign-in errors, 404 invalid QR or inaccessible record, 409 duplicate or closed, 410 expired, and 429 throttled. Body validation caps JSON at 4 KiB. Public routes return only information needed for check-in. The login and check-in endpoints are rate limited with DynamoDB counters and API Gateway route throttles.

## UCS531 syllabus mapping

| Syllabus topic | What the demonstration shows |
| --- | --- |
| Cloud architecture and XaaS | Local client, managed HTTPS API, on-demand compute and persistent cloud storage |
| AWS offerings | API Gateway, Lambda, DynamoDB, IAM and CloudWatch Logs working together |
| RESTful web services | Resource URLs, JSON request and response bodies, HTTP status codes |
| Cloud-based storage and NoSQL | Key-based DynamoDB queries, conditional writes and transactional marks |
| Identity and security | Application authentication and course authorization, plus IAM permissions for infrastructure |
| Serverless computing | Lambda runs on API requests while AWS manages application-server provisioning |
| Cloud cost and elasticity | Request-based scaling, throttling and pay-as-you-go cost drivers |

The project supports the cloud architecture and AWS/REST learning outcomes directly and demonstrates the NoSQL portion of the data outcome. Source references are the UCS531 Cloud Computing syllabus and the team’s Course Project Details Submission.
