#!/usr/bin/env bash
# One-command deploy. Run in AWS CloudShell (region ap-south-1):  bash deploy.sh
set -euo pipefail
STACK="${1:-notice-radar}"
REGION="${AWS_REGION:-$(aws configure get region)}"

command -v sam >/dev/null || pip install aws-sam-cli --user -q
export PATH="$HOME/.local/bin:$PATH"

sam build
sam deploy --stack-name "$STACK" --region "$REGION" --resolve-s3 --capabilities CAPABILITY_IAM \
  --no-confirm-changeset --no-fail-on-empty-changeset

out() { aws cloudformation describe-stacks --stack-name "$STACK" --region "$REGION" \
  --query "Stacks[0].Outputs[?OutputKey=='$1'].OutputValue" --output text; }
API=$(out ApiUrl); CLIENT=$(out ClientId); POOL=$(out UserPoolId); BUCKET=$(out FrontendBucketName); SITE=$(out SiteUrl)

cat > frontend/config.js <<CFG
window.NR_CONFIG = { api: "$API", region: "$REGION", clientId: "$CLIENT" };
CFG
aws s3 sync frontend "s3://$BUCKET" --delete --region "$REGION"

# Demo logins for judges (change or delete after 16 December)
mk() {
  aws cognito-idp admin-create-user --user-pool-id "$POOL" --username "$1" --message-action SUPPRESS \
    --user-attributes Name=email,Value="$1" Name=email_verified,Value=true --region "$REGION" >/dev/null 2>&1 || true
  aws cognito-idp admin-set-user-password --user-pool-id "$POOL" --username "$1" \
    --password "Radar2026demo" --permanent --region "$REGION"
}
mk judge@noticeradar.app
aws cognito-idp admin-add-user-to-group --user-pool-id "$POOL" --username judge@noticeradar.app \
  --group-name admin --region "$REGION"
mk student@noticeradar.app

echo
echo "Live at:  $SITE"
echo "Admin login:   judge@noticeradar.app   / Radar2026demo"
echo "Student login: student@noticeradar.app / Radar2026demo"
