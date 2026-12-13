# Notice Radar

Important college notices get buried in WhatsApp groups. Notice Radar turns a pasted message or a screenshot into a sorted deadline, shows it to the students it applies to, and reminds them before it is too late.

**Who it helps:** students who miss registration, fee and exam deadlines because the notice was one of 400 unread messages. Clubs and offices get one place to post official notices.

## Built for the track's "take care" notes
- **A person approves before anything is sent.** Radar's reading of a notice is a draft. The poster (or an admin) checks the title, deadline, room and action, fixes anything misread, then approves. Drafts are private and never trigger a reminder.
- **No private chats are read.** Students paste a notice or upload a screenshot themselves.
- **Made-up sample data only.** No real personal, medical or payment data is stored.

## Features
- **Sign-in** with Amazon Cognito. Admins (a Cognito group) can post **official** notices.
- **AI extraction:** paste text or add a screenshot. Bedrock (Nova) finds the title, deadline, category, branch, year and what to do.
- **Review before sending:** new notices wait in "Needs your review". Reminders start only after a person approves.
- **Change alerts:** the poster or an admin can move a deadline or room. Students the notice concerns get an email, the notice shows what changed, and a **Got it** button counts who has seen the update.
- **Shared board with duplicate detection:** the same notice posted by many students is merged and shows "Shared by N students".
- **Ask Radar:** ask "What is due this week?" and get an answer from your own open notices (Bedrock).
- **Radar dial** on each card, "Only for me" filter by branch and year, mark done (saved per user), add to calendar (.ics).
- **Email reminders** 3 days, 1 day and 3 hours before, only to approved notices and only to students they apply to (SNS filter policies).
- **Screenshots stored in S3**, shown through short-lived private links.
- **Monitoring:** CloudWatch dashboard with custom metrics, plus an error alarm.
- **Fallback:** a rule-based parser keeps the app working if Bedrock is unavailable.

## Architecture
```mermaid
flowchart LR
  B[Browser] --> CF[CloudFront] --> S3W[S3 website]
  B -->|HTTPS + Cognito JWT| APIGW[API Gateway] --> L[Lambda app.py]
  L --> BR[Bedrock Nova]
  L --> DDB[(DynamoDB)]
  L --> S3I[S3 screenshots]
  L --> SNS[SNS email, filtered by branch and year]
  L --> SSM[Parameter Store]
  EB[EventBridge every 30 min] --> R[Lambda reminders.py] --> DDB
  R --> SNS
  L --> CW[CloudWatch]
```

Plain-text version:
```
Browser --> CloudFront --> S3 (website)
   |
   | HTTPS + Cognito JWT
   v
API Gateway (HTTP API, JWT authorizer) --> Lambda (app.py)
                                              |-- Bedrock Nova: read notices, answer questions
                                              |-- DynamoDB: notices, users
                                              |-- S3: screenshots (private, presigned links)
                                              |-- SNS: email subscriptions with branch/year filters
                                              |-- Parameter Store: model id
EventBridge (every 30 min) --> Lambda (reminders.py) --> DynamoDB --> SNS --> email
Lambda logs and custom metrics --> CloudWatch dashboard and alarm
Cognito pre-sign-up Lambda: confirms accounts so anyone can try the app
```

## AWS services (12)
Lambda, API Gateway, DynamoDB, Bedrock, Cognito, S3, CloudFront, SNS, EventBridge, Systems Manager Parameter Store, CloudWatch, CloudFormation (SAM)

## Run locally (no AWS needed)
```
python local_server.py
```
Open http://localhost:8000. There is no sign-in locally and the rule-based extractor is used. Run `python test_local.py` for the backend checks.

## Deploy (AWS CloudShell, region ap-south-1)
1. CloudShell > Actions > Upload file > `notice-radar.zip`, then `unzip notice-radar.zip && cd notice-radar`
2. `bash deploy.sh`
3. Open the `Live at` URL it prints

It builds and deploys everything, writes `frontend/config.js`, uploads the website and creates two demo logins.

**Demo logins (for evaluation):** `deploy.sh` creates an admin (`judge@noticeradar.app`) and a student (`student@noticeradar.app`) and prints a generated password at the end. The password is given to judges in the submission description, not stored in this repository. Delete both users after 16 December.

If notices show `extracted_by: rules` instead of `bedrock`, set the Parameter Store value `/noticeradar/model-id` to a model that works in your Bedrock playground, for example `amazon.nova-lite-v1:0`.

## Security and cost
- Private S3 buckets, CloudFront with origin access control, no public data
- The API requires a valid Cognito token; delete is limited to the owner or an admin
- Pay-per-request DynamoDB, no NAT Gateway, no Aurora, no OpenSearch
- Screenshots expire after 60 days

## Tech stack
Python 3.12, boto3, plain HTML/CSS/JS, AWS SAM

## AI tools and libraries used
- Claude (Anthropic) for code generation and review
- Amazon Bedrock (Nova) inside the app
- Libraries: boto3 (AWS SDK for Python), AWS SAM CLI. The frontend is plain HTML, CSS and JavaScript with no libraries.
