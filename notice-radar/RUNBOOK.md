# Runbook: deploy and submit (every command, and where to run it)

Three places are used. Each command below says which one.

| Place | What it is |
|---|---|
| **PowerShell** | Windows PowerShell on your laptop |
| **CloudShell** | The `>_` terminal inside the AWS console, in your browser |
| **Browser** | GitHub, the AWS console, the submission form |

## 1. Put the code on GitHub (PowerShell)

Create the repo first in the Browser: github.com > New repository > name `notice-radar` > Public > leave "Add a README" unticked > Create.

```powershell
cd "C:\Users\KIIT\Downloads\notice-radar (1)"
git init
git add .
git status
git commit -m "Notice Radar: AWS Code Quest Track 2"
git branch -M main
git remote add origin https://github.com/YOUR_USERNAME/notice-radar.git
git push -u origin main
```

If git asks who you are:

```powershell
git config --global user.name "Your Name"
git config --global user.email "you@example.com"
```

`git status` must not list `local_data`, `.env` or `samconfig.toml`. Open the repo in a private window to check it is public.

## 2. Make the zip for AWS (PowerShell)

```powershell
cd "C:\Users\KIIT\Downloads"
Compress-Archive -Path "notice-radar (1)" -DestinationPath notice-radar.zip -Force
```

(If you already have `notice-radar.zip` from Claude, skip this and use that one.)

## 3. Deploy (CloudShell)

1. Browser: sign in to the AWS console and switch the region (top right) to **Asia Pacific (Mumbai) ap-south-1**.
2. Click the `>_` CloudShell icon. Wait for the prompt.
3. Actions > Upload file > choose `notice-radar.zip`. Wait for it to finish.
4. Run:

```bash
ls
unzip -o notice-radar.zip
cd notice-radar
ls
bash deploy.sh
```

The second `ls` must show `deploy.sh` and `template.yaml`. If it shows only another `notice-radar` folder, run `cd notice-radar` once more.

5. After 5 to 10 minutes it prints `Live at:` and two logins. **Copy them now.** The password is shown once.

Lost the password? Set a new one:

```bash
POOL=$(aws cloudformation describe-stacks --stack-name notice-radar --region ap-south-1 --query "Stacks[0].Outputs[?OutputKey=='UserPoolId'].OutputValue" --output text)
aws cognito-idp admin-set-user-password --user-pool-id $POOL --username judge@noticeradar.app --password "Radar2026x9" --permanent --region ap-south-1
aws cognito-idp admin-set-user-password --user-pool-id $POOL --username student@noticeradar.app --password "Radar2026x9" --permanent --region ap-south-1
```

## 4. Test it works (Browser)

1. Open the `Live at` URL. Sign in as the admin.
2. Click **Try a sample** > **Find the deadline**. It appears under "Needs your review". Check it, then **Approve and start reminders**.
3. Click **Turn on reminders**, then open the email from AWS and confirm it. No confirmation, no reminders.
4. On the card, click **Move or edit**, change the room, save. You get a change alert email. Click **Got it**.
5. Open the card's "Original text" or look for the tag `bedrock`. If notices were read by `rules`, fix Bedrock:
   - AWS console > Systems Manager > Parameter Store > `/noticeradar/model-id` > Edit > `amazon.nova-lite-v1:0` > Save.
   - Add another notice and check again.
6. Open the URL on your phone using mobile data.

## 5. If deploy fails (CloudShell)

```bash
aws cloudformation describe-stack-events --stack-name notice-radar --region ap-south-1 --max-items 10 --query "StackEvents[?contains(ResourceStatus,'FAILED')].[LogicalResourceId,ResourceStatusReason]" --output table
```

Fix the reason shown, then clean up and retry:

```bash
aws cloudformation delete-stack --stack-name notice-radar --region ap-south-1
aws cloudformation wait stack-delete-complete --stack-name notice-radar --region ap-south-1
bash deploy.sh
```

| Message | Meaning |
|---|---|
| `Unable to locate credentials` | You are not in CloudShell |
| `AccessDenied` on Bedrock | Allow the Nova model in Bedrock, or leave it: the app still works in rules mode |
| `Resource ... already exists` (`/noticeradar/model-id`) | Delete the old parameter in Parameter Store, then retry |

## 6. Videos (Browser and your screen recorder)

- **Project demo, 10 minutes at most:** sign in, paste a notice, review and approve, filter "Only for me", Ask Radar, move a room, show the change alert and "Got it".
- **AWS demo, 10 minutes at most:** show the architecture diagram in the README, then follow one request: browser > API Gateway > Lambda > Bedrock > DynamoDB, with the code and the console for each. Also show Cognito, S3, SNS, EventBridge, CloudWatch and Parameter Store doing a real job. Hide the account ID.
- Upload as unlisted YouTube or Drive "anyone with the link". Open each link in a private window.

## 7. Submit before 10:00 pm (Browser)

Open the form (link or QR shared at 1:30 pm) and paste from `SUBMISSION.md`: repo URL, description bullets with the two logins and the generated password, both video links, the `Live at` URL, and the AI tools list.

## 8. Until the night of 16 December

Do not delete or stop anything. After results, remove it all:

```bash
aws cloudformation delete-stack --stack-name notice-radar --region ap-south-1
```

(Run in CloudShell. Empty the two S3 buckets first if the delete fails.)
