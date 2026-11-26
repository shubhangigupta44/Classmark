# Add the Admin portal to an existing CloudFront deployment

The administrator account is separate from faculty and student accounts. After the update and one-time account setup, sign in through **Admin sign-in** on the Classmark login page. Use the three forms to create a faculty account, add a course and assign its owner, or enroll a student in an existing course. The directory below the forms lists existing and newly added faculty, courses, and student enrollments. You can filter enrollments by course.

These steps update the same backend and website you already deployed. Run them in a single CloudShell tab in the region where those stacks were created. The examples use Sydney.

## 1. Upload the updated project

In CloudShell, choose **Actions → Upload file** and upload the updated ZIP. Save the file as `Classmark-UCS531.zip` before uploading. If you saved it under a different name, use that exact filename in the quoted path below. Confirm any CloudShell overwrite prompt concerns the ZIP in your home directory.

```bash
export AWS_REGION=ap-southeast-2 AWS_DEFAULT_REGION=ap-southeast-2 AWS_PAGER=""
BACKEND_STACK=classmark-demo
WEB_STACK=classmark-site
PARAMS="$HOME/.classmark-$AWS_REGION-$BACKEND_STACK.parameters.json"

mkdir -p "$HOME/classmark-cloud-work"
unzip -oq "$HOME/Classmark-UCS531.zip" -d "$HOME/classmark-cloud-work" &&
cd "$HOME/classmark-cloud-work/classmark" &&
test -f backend/bootstrap_admin.py &&
echo "Admin upgrade source ready"
```

## 2. Update the existing backend

Keep the same stack name and the same signing secret. If the signing secret file is missing, stop and check the original CloudShell tab or region.

```bash
test -f "$PARAMS" &&
sam package --template-file template.yaml --resolve-s3 \
  --region "$AWS_REGION" --output-template-file packaged-backend.yaml &&
aws cloudformation deploy --region "$AWS_REGION" \
  --stack-name "$BACKEND_STACK" --template-file packaged-backend.yaml \
  --capabilities CAPABILITY_IAM --parameter-overrides "file://$PARAMS" \
  --no-fail-on-empty-changeset
```

Wait for the stack update to finish. The existing table, account records, course assignments, and attendance remain in the same stack. The template adds table-scoped permission for the admin directory lookup.

## 3. Create your administrator account once

Use an email you can recognize and choose a separate strong password when prompted. The examples use a fictional email. Keep the password private. The bootstrap command rejects an existing admin email and preserves its password.

```bash
stack_output() {
  aws cloudformation describe-stacks --region "$AWS_REGION" \
    --stack-name "$1" --query "Stacks[0].Outputs[?OutputKey=='$2'].OutputValue | [0]" \
    --output text
}

TABLE_NAME=$(stack_output "$BACKEND_STACK" AttendanceTable)
unset DYNAMODB_ENDPOINT
.venv/bin/python backend/bootstrap_admin.py --table "$TABLE_NAME" \
  --email admin@classmark.example --name "Classmark Administrator"
```

If `.venv/bin/python` is missing, run `python3 -m venv .venv` and `.venv/bin/python -m pip install -r backend/requirements-dev.txt`, then repeat the bootstrap command.

## 4. Publish the new website build

```bash
(
  set -e
  cd frontend
  export VITE_API_URL=
  unset CLASSMARK_API_TARGET
  npm ci
  npm run build
)
```

If your earlier deployment needed Node 22, use this block in its place.

```bash
(
  set -e
  cd frontend
  export VITE_API_URL=
  unset CLASSMARK_API_TARGET
  npx --yes --package=node@22 -c 'npm ci && npm run build'
)
```

Publish to your existing website bucket and distribution.

```bash
SITE_BUCKET=$(stack_output "$WEB_STACK" WebsiteBucket) &&
DISTRIBUTION_ID=$(stack_output "$WEB_STACK" DistributionId) &&
SITE_URL=$(stack_output "$WEB_STACK" WebsiteUrl) &&
aws s3 sync frontend/dist/assets/ "s3://$SITE_BUCKET/assets/" \
  --cache-control 'public,max-age=31536000,immutable' --region "$AWS_REGION" &&
aws s3 cp frontend/dist/index.html "s3://$SITE_BUCKET/index.html" \
  --content-type text/html --cache-control 'public,max-age=60' --region "$AWS_REGION" &&
INVALIDATION_ID=$(aws cloudfront create-invalidation --distribution-id "$DISTRIBUTION_ID" \
  --paths '/' '/index.html' --query 'Invalidation.Id' --output text) &&
aws cloudfront wait invalidation-completed --distribution-id "$DISTRIBUTION_ID" --id "$INVALIDATION_ID" &&
printf 'Admin sign-in: %s/#/admin/login\n' "$SITE_URL"
```

## 5. Verify the workflow

1. Open the printed admin URL and sign in with your new administrator email and password.
2. Create a fictional faculty account. Use its email in the **Faculty owner** dropdown when adding a course.
3. Choose the new course in **Student enrollments** and enroll a fictional student. Set and confirm the student access credential.
4. In a separate browser window, sign in as the new faculty member and check that the course appears in **Create session**. Sign in as the new student with the course ID, roll number, and access credential.
5. Enroll the full roster before opening an attendance session. Classmark snapshots the roster at session creation. New enrollments apply to future sessions.

For an entirely new deployment, use the [CloudShell deployment guide](aws-cloudshell.md) to create and publish the stacks, then follow the administrator setup in step 3 above.
