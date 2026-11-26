# Classmark

**Cloud-Based Student Attendance System Using Dynamic QR Code Check-in**  
UCS531 · Cloud Computing · Thapar Institute of Engineering and Technology  
**Team:** Aashna (1024031018) · Shubhangi Gupta (1024031063) · Twisha Jain (1024031069) · **Lab faculty:** Ms. Ishani Rana

Manual roll calls interrupt teaching and make attendance hard to audit. Classmark lets faculty open a timed check-in, project a QR code and review the records submitted by enrolled students. A student enters a registered roll number and access credential, and the API confirms the check-in only after DynamoDB commits it.

## Features

- **Three roles:** administrators create faculty, courses and enrollments; faculty sign in with email and password; students sign in with course ID, roll number and access credential.
- **Timed sessions:** server-side expiry, a projector view with countdown and live count, and instant QR rotation or closure.
- **One mark per student:** a conditional DynamoDB write rejects duplicate, expired, closed or invalid check-ins, with clear feedback on the phone.
- **Corrections with audit trail:** students request a correction for a verified absence; faculty approve or reject with a note, and the mark, request and audit event update together.
- **Reports:** dashboard charts, roll-number search, per-student summaries, roster-based absences and CSV export.
- **75% calculator:** shows how many remaining classes a student must attend, based on verified completed sessions.

## Project structure

```text
classmark/
  frontend/             React, Vite, Tailwind, React Router, Lucide, Recharts
    tests/              API client and 75% calculator tests
  backend/
    src/app.py          Lambda handler: authentication, validation, reporting
    src/store.py        DynamoDB queries, conditional writes, transactions
    tests/test_api.py   23 integration tests against DynamoDB Local
    local.py            Local HTTP adapter for the Lambda handler
    seed.py             Fictional faculty account and 24-student roster
    bootstrap_admin.py  Creates the first administrator
  docs/                 Architecture, deployment guides, evaluation checklist, report
  template.yaml         AWS SAM backend (API Gateway, Lambda, DynamoDB, IAM, logs)
  cloudfront.yaml       Website hosting (private S3 bucket + CloudFront)
```

The React site is served over HTTPS by CloudFront from a private S3 bucket, and `/api/*` requests go to API Gateway. A Python Lambda function runs the backend and writes to DynamoDB through a scoped IAM role. See [docs/architecture.md](docs/architecture.md) for the data model, API and syllabus mapping.

## Run locally

Needs Node.js 22.12+, Python 3.13, Java 17+ and [DynamoDB Local](https://docs.aws.amazon.com/amazondynamodb/latest/developerguide/DynamoDBLocal.DownloadingAndRunning.html). Commands use PowerShell from the project root.

```powershell
# Terminal 1 - from the extracted DynamoDB Local folder
java '-Djava.library.path=./DynamoDBLocal_lib' -jar DynamoDBLocal.jar -sharedDb -port 8001 -dbPath .data

# Terminal 2 - backend (choose a faculty password of 12+ characters when prompted)
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r backend/requirements-dev.txt
.\.venv\Scripts\python.exe backend/seed.py --local
.\.venv\Scripts\python.exe backend/local.py

# Terminal 3 - frontend
Set-Location frontend; npm.cmd ci; npm.cmd run dev
```

Open `http://localhost:5173` and sign in with `faculty@classmark.example`. Student roll numbers and credentials are in the private `.demo-credentials.csv`. To test on a phone, run `npm.cmd run dev -- --host 0.0.0.0` and open the network URL on the same trusted Wi-Fi before generating the QR.

Settings: `TABLE_NAME` (DynamoDB table), `DYNAMODB_ENDPOINT` (local only), `APP_SECRET` (QR token key, set by SAM) and `CLASSMARK_API_TARGET` (API origin for the Vite proxy).

## Test

With DynamoDB Local running on port 8001:

```powershell
.\.venv\Scripts\python.exe -m unittest discover -s backend/tests -v   # 23 backend tests
Set-Location frontend; npm.cmd test; npm.cmd run build                 # 8 frontend tests + build
```

Verification results and the demo checklist are in [docs/evaluation.md](docs/evaluation.md).

## Deploy on AWS

Follow [docs/aws-cloudshell.md](docs/aws-cloudshell.md) from AWS CloudShell in your project's assigned region (Sydney, `ap-southeast-2`, for this project). It covers:

1. **Backend stack `classmark-demo`:** `sam package` and `aws cloudformation deploy` with a generated `AppSecret`, creating API Gateway, Lambda, DynamoDB, the IAM role and logs.
2. **Seed data:** `backend/seed.py --table <table>` for the demo roster, then `backend/bootstrap_admin.py` for the first administrator ([docs/admin-setup.md](docs/admin-setup.md)).
3. **Website stack `classmark-site`:** deploy `cloudfront.yaml`, build the frontend, upload `frontend/dist` to the S3 bucket and invalidate CloudFront.
4. **Check:** the site returns HTTP 200 and `/api/dashboard` returns HTTP 401 without sign-in.

On the CloudFront URL, faculty sign in at `/#/login`, students at `/#/student/login` (course ID `ucs531`) and administrators at `/#/admin/login`.

## Notes and limits

- Each student sign-in covers one course enrollment. Check-in confirms the session and enrollment, not physical presence.
- An approved correction records a new mark with source `correction` and keeps the original absence in the audit trail.
- Keep the credential CSVs and `AppSecret` private. To remove everything, empty the website bucket, then delete the `classmark-site` and `classmark-demo` stacks. This also deletes the attendance records.
