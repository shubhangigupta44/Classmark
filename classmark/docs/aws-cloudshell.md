# Deploy Classmark from AWS CloudShell

This procedure publishes the React website at an HTTPS CloudFront URL. CloudFront retrieves the compiled site from a private S3 bucket and sends same-origin `/api/*` calls to API Gateway, Lambda, and DynamoDB. The backend and website use separate CloudFormation stacks.

## 1. Open CloudShell and upload the project

1. Sign into your AWS account in the browser. In **AWS Settings → Project → Additional Info**, confirm your project's assigned AWS Region. Use **Sydney (`ap-southeast-2`)** if it matches the region shown there. AWS's newer signup flow assigns India-based projects to Sydney.
2. Select the same region in the console and open **CloudShell** using the terminal icon in the top bar. Use the standard CloudShell environment.
3. In CloudShell choose **Actions → Upload file** and upload the updated `Classmark-UCS531.zip`. Run these blocks in the same CloudShell Bash tab, in order. If a command fails, resolve that error before continuing.

```bash
export AWS_REGION=ap-southeast-2 AWS_DEFAULT_REGION=ap-southeast-2 AWS_PAGER=""
BACKEND_STACK=classmark-demo
WEB_STACK=classmark-site
aws sts get-caller-identity
sam --version
node --version
python3 --version

mkdir -p ~/classmark-cloud-work
unzip -oq ~/Classmark-UCS531.zip -d ~/classmark-cloud-work
cd ~/classmark-cloud-work/classmark
test -f template.yaml && test -f cloudfront.yaml && test -f frontend/package-lock.json
```

If AWS Settings shows a different assigned region, change both region values in the first command and open CloudShell in that region. CloudShell uses your console sign-in. An authorized AWS identity needs permission to create resources for CloudFormation, IAM, Lambda, API Gateway, DynamoDB, CloudWatch Logs, S3, and CloudFront. [AWS project regions](https://docs.aws.amazon.com/accounts/latest/reference/project-regions.html) · [CloudShell upload](https://docs.aws.amazon.com/cloudshell/latest/userguide/getting-started.html#upload-file) · [Supported AWS services](https://docs.aws.amazon.com/accounts/latest/reference/supported-services-sign-up-new.html)

## 2. Deploy the backend stack

If you already deployed this Classmark backend in the same region, set `BACKEND_STACK` to the existing stack name and skip the deployment commands below. Use that stack's outputs in step 3. Reusing it preserves your existing table and credentials.

For a new deployment, the first block validates and packages the Lambda code. SAM creates or reuses a utility S3 bucket to store that package. CloudFormation creates the regional resources and the Lambda execution role.

```bash
sam validate --lint --template-file template.yaml --region "$AWS_REGION" &&
sam package --template-file template.yaml --resolve-s3 \
  --region "$AWS_REGION" --output-template-file packaged-backend.yaml
```

Generate the application's signing secret once in a private parameter file. Keep that file for future updates to this stack.

```bash
PARAMS="$HOME/.classmark-$AWS_REGION-$BACKEND_STACK.parameters.json"
(
  umask 077
  python3 - "$PARAMS" <<'PY'
import json
import secrets
import sys
from pathlib import Path

params = Path(sys.argv[1])
try:
    with params.open("x", encoding="utf-8") as fp:
        json.dump(["AppSecret=" + secrets.token_urlsafe(48)], fp)
except FileExistsError:
    with params.open(encoding="utf-8") as fp:
        current = json.load(fp)
    if not isinstance(current, list) or len(current) != 1 or not current[0].startswith("AppSecret="):
        raise SystemExit("Existing parameter file is invalid. Check the private file before deploying.")
PY
) && aws cloudformation deploy \
  --stack-name "$BACKEND_STACK" --template-file packaged-backend.yaml \
  --capabilities CAPABILITY_IAM --parameter-overrides "file://$PARAMS" \
  --no-fail-on-empty-changeset --region "$AWS_REGION"
```

## 3. Read the API URL and seed the demo table

```bash
stack_output() {
  aws cloudformation describe-stacks --region "$AWS_REGION" \
    --stack-name "$1" --query "Stacks[0].Outputs[?OutputKey=='$2'].OutputValue | [0]" \
    --output text
}

API_URL=$(stack_output "$BACKEND_STACK" ApiUrl)
TABLE_NAME=$(stack_output "$BACKEND_STACK" AttendanceTable)
API_DOMAIN="${API_URL#https://}"

printf 'Backend API: %s\nAttendance table: %s\n' "$API_URL" "$TABLE_NAME"
curl -sS -i "$API_URL/api/dashboard"
```

The API URL should start with `https://` and the table name should be present. The unauthenticated request should return **HTTP 401 with JSON**. That confirms the API route is reachable and rejects unsigned dashboard requests.

For a fresh table, run the seed command once. Choose a demo faculty password of 12 or more characters when prompted. This creates one fictional instructor and 24 fictional student enrollments. If your existing table is already seeded, use your existing demo credentials and skip this block.

```bash
python3 -m venv .venv
.venv/bin/python -m pip install -r backend/requirements-dev.txt
unset DYNAMODB_ENDPOINT CLASSMARK_DEMO_PASSWORD
DEMO_CSV="$HOME/.classmark-$AWS_REGION-$BACKEND_STACK-demo-credentials.csv"
(umask 077; .venv/bin/python backend/seed.py --table "$TABLE_NAME" --credentials "$DEMO_CSV")
```

For the browser demo, use `faculty@classmark.example` and the password you chose. For student login, use course ID `ucs531` and the roll number and access credential from the same row of the CSV. To see the first fictional student's row privately in CloudShell, run `sed -n '2p' "$DEMO_CSV"`. The file belongs in your CloudShell home directory, outside the frontend build and S3 uploads.

## 4. Create the CloudFront website stack

```bash
aws cloudformation deploy \
  --stack-name "$WEB_STACK" --template-file cloudfront.yaml \
  --parameter-overrides "ApiDomain=$API_DOMAIN" \
  --no-fail-on-empty-changeset --region "$AWS_REGION"

SITE_BUCKET=$(stack_output "$WEB_STACK" WebsiteBucket)
DISTRIBUTION_ID=$(stack_output "$WEB_STACK" DistributionId)
SITE_URL=$(stack_output "$WEB_STACK" WebsiteUrl)

printf 'Website bucket: %s\nDistribution: %s\nWebsite: %s\n' \
  "$SITE_BUCKET" "$DISTRIBUTION_ID" "$SITE_URL"
```

The stack uses CloudFront's default certificate and a private S3 REST origin with Origin Access Control. The site handles React links through URL fragments such as `/#/student/login`. API requests use the same domain with caching disabled. The origin request policy forwards bearer tokens, QR headers, and query parameters to API Gateway. [CloudFront private S3 origin](https://docs.aws.amazon.com/AmazonCloudFront/latest/DeveloperGuide/private-content-restricting-access-to-s3.html) · [API origin policy](https://docs.aws.amazon.com/AmazonCloudFront/latest/DeveloperGuide/using-managed-origin-request-policies.html#managed-origin-request-policies-all-viewer-except-host-header)

## 5. Build React and publish it

Run the first block from the project root. The blank Vite API URL makes the browser use `/api` on the CloudFront hostname.

```bash
(
  set -e
  cd frontend
  export VITE_API_URL=
  unset CLASSMARK_API_TARGET
  npm ci
  npm test
  npm run build
)
test -f frontend/dist/index.html && test -d frontend/dist/assets
```

If the installed Node.js is too old for Vite, use this build block in its place.

```bash
(
  set -e
  cd frontend
  export VITE_API_URL=
  unset CLASSMARK_API_TARGET
  npx --yes --package=node@22 -c 'node --version && npm ci && npm test && npm run build'
)
```

Publish hashed JavaScript and CSS before the HTML that references them. Refresh the two HTML paths in CloudFront.

```bash
aws s3 sync frontend/dist/assets/ "s3://$SITE_BUCKET/assets/" \
  --cache-control 'public,max-age=31536000,immutable' --region "$AWS_REGION" &&
aws s3 cp frontend/dist/index.html "s3://$SITE_BUCKET/index.html" \
  --content-type text/html --cache-control 'public,max-age=60' --region "$AWS_REGION" &&
aws cloudfront wait distribution-deployed --id "$DISTRIBUTION_ID" &&
INVALIDATION_ID=$(aws cloudfront create-invalidation --distribution-id "$DISTRIBUTION_ID" \
  --paths '/' '/index.html' --query 'Invalidation.Id' --output text) &&
aws cloudfront wait invalidation-completed --distribution-id "$DISTRIBUTION_ID" --id "$INVALIDATION_ID" &&
printf 'Open this URL: %s\n' "$SITE_URL"
```

## 6. Verify the live site

```bash
curl -sS -I "$SITE_URL/"
curl -sS -i "$SITE_URL/api/dashboard"
```

The website should return **HTTP 200** and the dashboard API should return **HTTP 401 with JSON**. In a browser, sign into the faculty portal, open a timed session, and scan the QR using a phone. The QR should open your `cloudfront.net` hostname. Confirm that a valid student check-in succeeds and a repeat submission is rejected. Close the session, submit a correction as an absent student, and approve it as faculty. Check the audit trail and the recalculated 75% target. In **DynamoDB → Explore table items**, inspect the matching mark and audit records in the table from step 3.

## Troubleshooting

- **Access denied for Mumbai or another region.** Check the assigned region in AWS Settings and run CloudShell in that region. Check which identity CloudShell is using before changing permissions.
- **Deployment rolls back.** Open **CloudFormation → Stacks → Events**, or run `aws cloudformation describe-stack-events --stack-name "$WEB_STACK" --region "$AWS_REGION" --query 'StackEvents[?ResourceStatusReason!=null].[LogicalResourceId,ResourceStatus,ResourceStatusReason]' --output table`. For the backend, substitute `"$BACKEND_STACK"`.
- **Website returns 403.** Confirm the stack completed and `aws s3api head-object --bucket "$SITE_BUCKET" --key index.html --region "$AWS_REGION"` can find the upload. Check the distribution's default root object, its S3 origin access control, and invalidation status.
- **CloudFront API returns 502 or 403.** Compare against `curl -sS -i "$API_URL/api/dashboard"`. If the direct request gives 401 but CloudFront fails, verify the API origin domain and the `/api/*` behavior in the website stack.
- **Old version after publishing.** Wait for the invalidation and reload the browser. For subsequent frontend changes, repeat step 5. For backend updates, keep the existing signing secret and redeploy the same backend stack.

CloudFormation and CloudFront requests create resources in your account. Monitor Free Tier credits and usage in AWS Billing. When the demo is over, export records you want to keep. If you decide to remove the deployment, empty only its website bucket, then delete `classmark-site` first and `classmark-demo` second. Deleting the backend removes the attendance table. Keep SAM's managed artifact bucket if other projects use it. [AWS Free Tier plans](https://docs.aws.amazon.com/awsaccountbilling/latest/aboutv2/free-tier-plans.html)
