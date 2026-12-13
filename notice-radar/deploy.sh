#!/usr/bin/env bash
# One-command deploy. Run in AWS CloudShell (region ap-south-1):  bash deploy.sh
set -euo pipefail
STACK="${1:-notice-radar}"
REGION="${AWS_REGION:-$(aws configure get region)}"

command -v sam >/dev/null || pip install aws-sam-cli --user -q
export PATH="$HOME/.local/bin:$PATH"

# Lambda runs Python 3.12, so sam needs it locally. CloudShell may only have an older Python.
command -v python3.12 >/dev/null || sudo dnf install -y python3.12 >/dev/null 2>&1 || true
sam build || sam build --use-container
sam deploy --stack-name "$STACK" --region "$REGION" --resolve-s3 --capabilities CAPABILITY_IAM \
  --no-confirm-changeset --no-fail-on-empty-changeset

out() { aws cloudformation describe-stacks --stack-name "$STACK" --region "$REGION" \
  --query "Stacks[0].Outputs[?OutputKey=='$1'].OutputValue" --output text; }
API=$(out ApiUrl); CLIENT=$(out ClientId); POOL=$(out UserPoolId); BUCKET=$(out FrontendBucketName); SITE=$(out SiteUrl)

cat > frontend/config.js <<CFG
window.NR_CONFIG = { api: "$API", region: "$REGION", clientId: "$CLIENT" };
CFG
aws s3 sync frontend "s3://$BUCKET" --delete --region "$REGION"

# Demo logins for judges. The password is generated here and printed once, so it never sits in GitHub.
# Delete both users after 16 December.
PASS="${DEMO_PASSWORD:-Radar$(openssl rand -hex 4)9}"
mk() {
  aws cognito-idp admin-create-user --user-pool-id "$POOL" --username "$1" --message-action SUPPRESS \
    --user-attributes Name=email,Value="$1" Name=email_verified,Value=true --region "$REGION" >/dev/null 2>&1 || true
  aws cognito-idp admin-set-user-password --user-pool-id "$POOL" --username "$1" \
    --password "$PASS" --permanent --region "$REGION"
}
mk judge@noticeradar.app
aws cognito-idp admin-add-user-to-group --user-pool-id "$POOL" --username judge@noticeradar.app \
  --group-name admin --region "$REGION"
mk student@noticeradar.app

echo
echo "Live at:  $SITE"
echo "Admin login:   judge@noticeradar.app   / $PASS"
echo "Student login: student@noticeradar.app / $PASS"
echo "Paste these two logins into the submission description. Do not commit them."
