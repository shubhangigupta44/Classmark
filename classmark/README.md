# Classmark

**Cloud-Based Student Attendance System Using Dynamic QR Code Check-in**  
UCS531 · Cloud Computing · Thapar Institute of Engineering and Technology

Manual roll calls interrupt teaching and make attendance hard to audit. Classmark lets faculty open a timed check-in, project a QR code, and review the records submitted by enrolled students. A student supplies a registered roll number and an access credential. The API confirms the check-in only after DynamoDB commits it.

## Features

- Separate sign-ins for faculty and students. Faculty use email and password. Students use their course ID, roll number, and assigned access credential.
- Dashboard with active sessions, recent sessions, and attendance charts calculated from records.
- Server-timed sessions, a presentation view with a countdown and live count, and immediate QR rotation or closure.
- Student attendance history, correction requests with an audit trail, and a 75% attendance calculator driven by verified completed sessions.
- Faculty review queue that updates attendance, audit history, and reporting when a correction is approved.
- Mobile check-in with invalid, expired, closed, duplicate, credential, and connectivity feedback.
- Roll-number search, roster-based attendance and absences, per-student summaries, and CSV export.
- Transactional seeding for one fictional instructor, a course, and 24 students. The deployment supports additional courses and instructors through data provisioning.

## Project structure

```text
classmark/
  frontend/             React, Vite, Tailwind, React Router, Lucide and Recharts
    tests/api.test.js   API client and network-error tests
  backend/
    src/app.py          Lambda handler, authentication, validation and reporting
    src/store.py        DynamoDB queries, conditional writes and transactions
    tests/test_api.py   Integration tests against AWS DynamoDB Local
    local.py            Local HTTP adapter for the Lambda handler
    seed.py             Fictional roster and faculty account provisioning
  docs/
    architecture.md    Architecture, data model, API and syllabus mapping
    report.pdf          Academic report draft
    evaluation.md      Presentation outline, viva and demonstration checklist
  template.yaml         AWS SAM deployment
```

React runs on your laptop. Its local server forwards `/api` to API Gateway over HTTPS. AWS Lambda runs the Python backend and writes to DynamoDB using a scoped IAM role. See the [architecture and syllabus mapping](docs/architecture.md).

## Run locally

Prerequisites are Node.js 22.12+ (22 LTS recommended), Python 3.13, Java 17+, and [Amazon DynamoDB Local](https://docs.aws.amazon.com/amazondynamodb/latest/developerguide/DynamoDBLocal.DownloadingAndRunning.html). Download and extract the DynamoDB Local archive. Commands below use PowerShell and start from the project root unless stated otherwise.

1. From the **extracted DynamoDB Local directory**, start the database in one terminal. It persists to the specified local folder.

   ```powershell
   New-Item -ItemType Directory -Force .data | Out-Null
   java '-Djava.library.path=./DynamoDBLocal_lib' -jar DynamoDBLocal.jar -sharedDb -port 8001 -dbPath .data
   ```

2. Install Python dependencies and seed the demo. Enter a faculty password of at least 12 characters when prompted. Keep the generated student credential CSV private.

   ```powershell
   python -m venv .venv
   .\.venv\Scripts\python.exe -m pip install -r backend/requirements-dev.txt
   .\.venv\Scripts\python.exe backend/seed.py --local
   .\.venv\Scripts\python.exe backend/local.py
   ```

3. In a third terminal, run the frontend. Sign in with `faculty@classmark.example` and the password you chose. Use the first roll number and credential from `.demo-credentials.csv` for a check-in.

   ```powershell
   Set-Location frontend
   npm.cmd ci
   npm.cmd run dev
   ```

   Open `http://localhost:5173`. For a local phone rehearsal, run `npm.cmd run dev -- --host 0.0.0.0` and open the printed network URL on the faculty computer and phone on the same trusted LAN. Generate the QR after opening the network URL so it contains a reachable address. Use fictional data and credentials for this plain-HTTP rehearsal.

### Configuration

| Name | Purpose |
| --- | --- |
| `TABLE_NAME` | DynamoDB table. Local default is `classmark-local`. SAM supplies the cloud table name. |
| `DYNAMODB_ENDPOINT` | Local override. Default for local tools is `http://127.0.0.1:8001`. Leave unset on AWS. |
| `APP_SECRET` | Stable HMAC key used to derive QR tokens. SAM injects it. Local startup uses a local-only default. |
| `AWS_DEFAULT_REGION`, `AWS_PROFILE` | Region and credential profile for seeding and deployment tools. Lambda uses its execution role. |
| `CLASSMARK_DEMO_PASSWORD` | Optional one-off seed input for automated setup. Interactive use prompts for a password. |
| `CLASSMARK_API_TARGET` | API Gateway origin for the local frontend proxy. Defaults to the local Python API when unset. |

## Test

Run DynamoDB Local on port 8001 first. The backend suite creates and removes its own isolated DynamoDB table.

```powershell
.\.venv\Scripts\python.exe -m unittest discover -s backend/tests -v
Set-Location frontend
npm.cmd test
npm.cmd run build
npm.cmd run preview
```

See [verification results and the live demo checklist](docs/evaluation.md).

## Set up the AWS backend

For an existing CloudFront deployment, use [the Admin portal upgrade guide](docs/admin-setup.md) to update Classmark and create your first administrator.

For an HTTPS site hosted on CloudFront, follow [the AWS CloudShell deployment guide](docs/aws-cloudshell.md). The steps below use the AWS backend with a locally served website.

Install [AWS CLI v2 (2.32.0 or later)](https://docs.aws.amazon.com/cli/latest/userguide/getting-started-install.html) and the [AWS SAM CLI](https://docs.aws.amazon.com/serverless-application-model/latest/developerguide/install-sam-cli.html). Use an authorized identity on your own AWS account. You sign in on your machine. AWS passwords, MFA codes, and access keys stay with you.

### 1. Connect your AWS account from PowerShell

In the project root, authenticate through the AWS browser sign-in. If your account uses IAM Identity Center, use an SSO profile and `aws sso login` in place of the two-profile setup below.

```powershell
aws --version
sam --version
aws configure set region ap-south-1 --profile classmark-signin
aws login --profile classmark-signin
aws configure set region ap-south-1 --profile classmark-demo
aws configure set credential_process 'aws configure export-credentials --profile classmark-signin --format process' --profile classmark-demo
$env:AWS_PROFILE = 'classmark-demo'
$env:AWS_DEFAULT_REGION = 'ap-south-1'
aws sts get-caller-identity
```

The second profile lets tools obtain short-lived credentials from the first. Check that STS reports your intended AWS account. See [AWS console sign-in for the CLI](https://docs.aws.amazon.com/cli/latest/userguide/cli-configure-sign-in.html). Your identity needs permission to deploy a CloudFormation stack with API Gateway, Lambda, DynamoDB, CloudWatch Logs, a scoped IAM execution role, and SAM's artifact bucket. The Free plan eligibility and credit balance are shown in AWS Billing and Cost Management.

### 2. Deploy the backend resources

```powershell
$stack = 'classmark-demo'
sam validate --lint --region ap-south-1
sam build
python -c "import secrets; print(secrets.token_urlsafe(48))"
sam deploy --guided --stack-name $stack --region ap-south-1 --capabilities CAPABILITY_IAM
```

Copy the generated application secret into the `AppSecret` prompt and keep it in a password manager for redeployments. Choose **No** when asked to save parameters to a SAM config file. If asked whether it is okay for the API to have no API Gateway authorizer, answer yes. The Lambda application handles faculty and student sign-ins, bearer tokens, and QR authorization. The stack deploys the API, Lambda, DynamoDB, execution role, and logs. SAM may use a utility S3 bucket for deployment artifacts.

### 3. Seed the cloud table

```powershell
function Get-ClassmarkOutput($name) {
  aws cloudformation describe-stacks --stack-name $stack --query "Stacks[0].Outputs[?OutputKey=='$name'].OutputValue | [0]" --output text
}
$table = Get-ClassmarkOutput AttendanceTable
$apiUrl = Get-ClassmarkOutput ApiUrl
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r backend/requirements-dev.txt
.\.venv\Scripts\python.exe backend/seed.py --table $table --credentials .aws-demo-credentials.csv
curl.exe -i "$apiUrl/api/dashboard"
```

Seed from a fresh terminal with no local DynamoDB overrides. The dashboard smoke request should return HTTP 401 without sign-in. Choose a demo faculty password at the seed prompt. Keep the generated credential CSV private. The default student course ID is `ucs531`. Student portal sign-in uses a roll number and the credential from the same row of the CSV.

### 4. Run the website on your laptop

In the same terminal, the Vite server forwards API traffic to AWS. When opening a new terminal, set `CLASSMARK_API_TARGET` to the stack's `ApiUrl` again.

```powershell
$env:CLASSMARK_API_TARGET = $apiUrl
Set-Location frontend
npm.cmd ci
npm.cmd run build
npm.cmd run preview -- --host 0.0.0.0 --port 4173 --strictPort
```

Open the printed **Network** URL on your laptop before creating a QR, and put the test phone on the same trusted network. For a laptop-only test, open the printed **Local** URL. The local demo website uses HTTP. Use fictional accounts and records, and prefer a trusted hotspot if the campus network isolates devices. The local proxy sends AWS-bound requests over HTTPS. Java and DynamoDB Local are only required for an offline rehearsal.

Faculty sign in with `faculty@classmark.example` and the chosen password. Use **Student sign-in** on the login page for the student portal. A QR check-in works from its own page using the same student credential.

### 5. Verify a correction on AWS

1. Faculty creates and closes a session with one demo student absent.
2. In a separate window or on the phone, sign into the student portal and submit a correction for the absence. Enter an estimate for the remaining classes.
3. Faculty opens **Corrections**, approves the request, and adds a decision note.
4. The student sees **Present**, the before-and-after audit trail, and an updated calculator result. In DynamoDB, inspect the `CORRECTION#` and `AUDIT#` sort keys on the course partition and the `MARK#` partition for the session.
5. Refresh the browser and confirm the decision and attendance persist.

### Configuration, limits and cleanup

- `CLASSMARK_API_TARGET` is the API origin for Vite's proxy. Without it, Vite forwards to the local Python API on port 8000. Leave `VITE_API_URL` blank so the browser requests the same local origin.
- Each student sign-in covers one course enrollment. A verified absence in a completed session can receive one request. Approval records a new mark with source `correction` and preserves the original absence in the audit event. This is an application-level audit trail. Its entries are visible to the requesting student and assigned faculty.
- The 75% calculator counts verified completed sessions. It excludes active sessions and unverified outcomes. Students enter the expected remaining classes themselves.
- If AWS requests fail, confirm the selected account, region, stack output, and cloud seed. Check sanitized Lambda logs in CloudWatch.
- The backend uses usage-based AWS services. Track credits in AWS Billing. When the demo is over and you have exported any needed data, `sam delete --stack-name classmark-demo --region ap-south-1` removes the stack and its attendance records.
