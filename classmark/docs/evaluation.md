# UCS531 evaluation guide

## Presentation outline

| Slide | Topic | Main point or visual |
| --- | --- | --- |
| 1 | Project title | Classmark, a cloud-based student attendance system using dynamic QR check-in |
| 2 | Problem | Roll calls take class time, and later reconciliation makes records harder to audit |
| 3 | Proposed workflow | Faculty creates a session, students scan and authenticate, faculty reviews the results |
| 4 | Technology choices | React/Vite, Python Lambda, API Gateway HTTP API, DynamoDB, IAM, CloudWatch Logs, AWS SAM |
| 5 | AWS architecture | Walk through the diagram and follow the local frontend's API request to AWS |
| 6 | QR and data integrity | Show server expiry, manual token rotation, and the conditional attendance write |
| 7 | Live demonstration | Project the QR, use a phone to check in, then reopen the link to demonstrate duplicate handling |
| 8 | Verification in the AWS console | Show the deployed stack and find the saved attendance item in DynamoDB |
| 9 | Testing and limitations | Report actual local/cloud results, enrollment scope, rate limits, and credential sharing risk |
| 10 | Conclusion | Explain how managed cloud services support the complete attendance workflow |

## Repeatable demonstration

1. Open the laptop's Classmark Network URL on the faculty computer and keep a phone available. Use a seeded fictional instructor and at least two student credentials from the private seed file.
2. Sign in, create a short UCS531 session, and open the projection screen. Reload it once and verify that the session and active code persist.
3. Scan the QR with the phone camera. Confirm the title and course, enter a seeded roll number and credential, and wait for **Attendance Marked Successfully**.
4. Show the faculty count change. Reopen the same student URL and submit with the same details. The API should return the duplicate message and preserve a single mark.
5. Use **Refresh QR** and retry the original URL. It should display the invalid QR error. Scan the replacement and use the second student's credential if desired.
6. Close the session and reopen the last QR link. It should display the closed message. Create a separate one-minute session for the expiry example and try the URL after its timer reaches zero.
7. Open Attendance records and verify the counts and timestamps. Search the first roll, export CSV, refresh the page, and check that the data remains. Compare that student’s summary with the completed sessions they were enrolled in.
8. In AWS, show the CloudFormation stack’s `ApiUrl`, the HTTP API route and Lambda execution role, and query `MARK#<session-id>` in the stack's DynamoDB table. Confirm its `STUDENT#<roll-number>` item and UTC timestamp. Use a separate faculty account or an unauthenticated browser context to verify isolation.

Run steps 2–7 on the local server as a rehearsal. For the final cloud verification, run all eight steps with the local website configured to use the AWS HTTPS API. Preserve sanitized screenshots or evaluator notes only after the cloud run.

## Viva

| Question | Short answer |
| --- | --- |
| What is cloud computing? | On-demand access to remotely managed computing services such as compute, storage, databases and networking. |
| Why are we using AWS? | One provider gives us a managed gateway, function runtime, key-value database, IAM and HTTPS hosting that we can provision together. |
| What is Lambda? | A managed runtime that executes our Python handler when API Gateway invokes it. |
| What is API Gateway? | A managed HTTP entry point that routes requests to Lambda and returns its response to the browser. |
| What is DynamoDB? | A managed NoSQL database that stores items retrieved by partition and sort key. |
| Why use NoSQL here? | The important reads are known in advance, and a course partition or session-mark partition supports them with straightforward key queries. |
| What is REST? | An HTTP API style that addresses resources with URLs and uses methods and status codes with consistent semantics. |
| What is serverless computing? | The provider manages the execution environment and scaling while the team deploys handlers and pays based on use. |
| What is IAM? | AWS Identity and Access Management defines who or what may perform an AWS service action. The Lambda execution role can access the project's table. |
| How does QR expiry work? | Lambda checks its own time against the stored expiry. Refresh changes the session nonce, which changes the token. Closing changes the session state. |
| How are duplicate submissions prevented? | Session and roll number form the item key. A conditional transaction inserts a mark only if that key is absent and the session and student checks still pass. |
| What is the actual role of the cloud? | It receives API requests, runs validation, and stores attendance durably so faculty can retrieve it across devices. |
| What happens when the frontend submits attendance? | API Gateway invokes Lambda, Lambda checks the QR and student credential, and DynamoDB writes the mark atomically. The browser receives success after the write. |
| What are the limitations of QR attendance? | QR links and credentials can be shared. A classroom needs working network access, a known roster, and a demonstration-specific data retention plan. |

## Correction and calculator demonstration

1. Close a seeded session with a verified absence, sign into the student portal, and run the calculator with a few hypothetical remaining classes.
2. Submit a correction for the absence. In the faculty workspace, open Corrections and review the request with a decision note.
3. Approve the request. The student sees the approved decision, the Absent-to-Present transition and updated attendance counts. In AWS, show the request, audit events and attendance mark in DynamoDB.

## Verification record

See the updated academic report for local verification results. Live AWS verification remains pending account setup and a physical-phone demo.
