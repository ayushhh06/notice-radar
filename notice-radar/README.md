# Notice Radar — Track 2 (AWS Hackathon)

> **Turn buried deadlines and room changes from group chats, emails, and notice boards into a verified, personalized radar feed with human-approved reminders and read-receipt change alerts.**

Built for **Track 2: Notice Radar**, serving **students, class representatives, club members, and faculty** on a 100% serverless, low-cost AWS architecture.

---

## Table of Contents

- [Core Problem & Track 2 Alignment](#core-problem--track-2-alignment)
- [Architecture Overview](#architecture-overview)
- [AWS Services Used](#aws-services-used)
- [Features: Current Implementation vs. Track 2 Upgrades](#features-current-implementation-vs-track-2-upgrades)
- [Project Structure](#project-structure)
- [API Endpoints](#api-endpoints)
- [Run Locally (No AWS Required)](#run-locally-no-aws-required)
- [Deploy to AWS (One-Command SAM Deploy)](#deploy-to-aws-one-command-sam-deploy)
- [Security, Privacy & Cost Guardrails](#security-privacy--cost-guardrails)
- [3-Minute Hackathon Demo Flow](#3-minute-hackathon-demo-flow)

---

## Core Problem & Track 2 Alignment

Deadlines, room shifts, and registration links get buried inside hundreds of unread group messages, forwarded emails, and physical notice-board photos.

| Track 2 Requirement | How Notice Radar Solves It |
| :--- | :--- |
| **Paste a notice & notify only relevant groups** | Paste text or upload/paste a screenshot; **Amazon Bedrock (Nova)** extracts title, summary, deadline (IST), category, branches, years, and action items. Reminders route only to matching recipients via **SNS filter policies**. |
| **One feed per student (clubs & classes)** | Each student configures their profile and sees one unified feed sorted by urgency dial (`<24h`, `<72h`, `>72h`, undated), plus **Ask Radar** AI Q&A over their open notices. *(Upgrading from branch/year to full club & class channel subscriptions.)* |
| **Change alerts when room or deadline moves + who has seen it** | Deduplication merges duplicate posts (`Seen by N students`). *(Upgrading with `room`/venue tracking, diff-based Change Alerts, and per-user read-receipt rosters.)* |
| **Take care: Human approves before sending** | Rule-based fallback + explicit user review before broadcasting reminders. *(Upgrading to a strict 2-step Draft -> Human Approval workflow orchestrated by **AWS Step Functions**.)* |
| **Take care: Do not read private chats** | **Zero private chat scraping.** Notices enter the system strictly through explicit user paste, screenshot upload, or official admin/rep submission. |

---

## Architecture Overview

```text
Browser (frontend/index.html)
  │
  ├──► Amazon CloudFront (OAC) ──► Amazon S3 (FrontendBucket, private)
  ├──► Amazon Cognito (User Pool + Admin Group)
  │
  └──► Amazon API Gateway (HTTP API + JWT Authorizer)
         │
         └──► AWS Lambda (backend/app.py)
                ├──► Amazon Bedrock (Nova Lite via Converse API)
                │      • Extract structured fields from text & screenshots
                │      • "Ask Radar" grounded Q&A over open notices
                ├──► Amazon DynamoDB
                │      • NoticesTable (notices, deadlines, fingerprints, seen_by)
                │      • UsersTable (branch, year, done IDs, subscription state)
                ├──► Amazon S3 (MediaBucket, private + 60-day lifecycle + presigned URLs)
                ├──► Amazon SNS (ReminderTopic w/ branch & year FilterPolicy)
                └──► SSM Parameter Store (/noticeradar/model-id)

Amazon EventBridge (rate: 30 minutes)
  └──► AWS Lambda (backend/reminders.py) ──► DynamoDB ──► Amazon SNS (72h / 24h / 3h alerts)

Observability: Lambda EMF Logs ──► Amazon CloudWatch (Dashboard + ErrorAlarm)
```

### Target High-End Track 2 Upgrade Architecture

```mermaid
flowchart LR
    U["Student / Class Rep / Club Lead / Faculty"] --> CF["CloudFront + S3"]
    U --> COG["Cognito (Role Groups)"]
    U --> APIGW["API Gateway (HTTP API + JWT)"]
    APIGW --> API["Lambda (API)"]

    API --> BR["Amazon Bedrock (Nova Multimodal + Confidence)"]
    API --> S3M["S3 MediaBucket (Presigned)"]
    API --> DDB[("DynamoDB: Notices, Users, Channels, Receipts")]
    API --> SFN["AWS Step Functions (Human Approval & Lifecycle)"]

    SFN -->|"Approved"| EBS["EventBridge Scheduler (One-shot T-72h/24h/3h)"]
    SFN -->|"Room/Deadline Diff"| SES["Amazon SES (Rich HTML Change Alert)"]
    SFN -->|"Group Fan-out"| SNS["Amazon SNS (FilterPolicy)"]
    EBS --> REM["Lambda (Reminders)"]
    REM --> SES
    REM --> SNS

    API --> CW["CloudWatch Dashboard & Alarms"]
    REM --> CW
```

---

## AWS Services Used

### Deployed in [`template.yaml`](template.yaml) (12 Services)
1. **AWS Lambda** — API handler (`backend/app.py`), scheduled reminder runner (`backend/reminders.py`), and Cognito pre-sign-up auto-confirm trigger (`PreSignUpFunction`).
2. **Amazon API Gateway (HTTP API)** — CORS-enabled endpoints protected by a Cognito JWT authorizer.
3. **Amazon Bedrock** — Multimodal Converse API (`apac.amazon.nova-lite-v1:0` default) for text/image notice extraction and natural-language Q&A.
4. **Amazon DynamoDB** — Pay-per-request `NoticesTable` and `UsersTable`.
5. **Amazon EventBridge** — Scheduled trigger (`rate(30 minutes)`) invoking reminder dispatch.
6. **Amazon S3** — Private `FrontendBucket` and private `MediaBucket` (with 60-day screenshot expiration and SigV4 presigned URLs).
7. **Amazon CloudFront** — HTTPS CDN with Origin Access Control (OAC) over the private frontend bucket.
8. **Amazon Cognito** — Email-based User Pool, password policy, and `admin` group for official notices.
9. **Amazon SNS** — Email notifications using `MessageAttributes` + `FilterPolicy` for `branch` and `year`.
10. **AWS Systems Manager Parameter Store** — `/noticeradar/model-id` to swap Bedrock models without redeploying.
11. **Amazon CloudWatch** — Embedded Metric Format (EMF) custom metrics (`NoticesCreated`, `DuplicateNotices`, `AskQuestions`, `RemindersSent`, `ServerErrors`), dashboard, and error alarm.
12. **AWS SAM / CloudFormation** — Single-template Infrastructure as Code (`template.yaml`).

### Planned Track 2 "Go Further" Upgrades
- **Amazon EventBridge Scheduler** — Replace polling with dynamic one-shot `at(...)` schedules created at approval time for exact T-72h, T-24h, and T-3h reminders (updated automatically if a deadline moves).
- **AWS Step Functions** — Orchestrate `Extract -> Confidence Check -> Wait for Human Approval (waitForTaskToken) -> Schedule & Notify`.
- **Amazon SES** — Send rich HTML **Change Alert** emails highlighting moved rooms/deadlines with a one-click **Mark as Seen** action and `.ics` calendar invite.
- **DynamoDB GSIs & Read-Receipt Modeling** — Add `ChannelsTable` (clubs & classes), `ReceiptsTable` (per-user acknowledgement tracking), and a `status-deadline-index` GSI on `NoticesTable`.

---

## Features: Current Implementation vs. Track 2 Upgrades

### Implemented Today
- **Multimodal AI Extraction (`backend/extractor.py`)**: Paste text or upload/paste a screenshot (`PNG`, `JPEG`, `WEBP`, `GIF`). Bedrock Nova extracts `title`, `summary`, `deadline` (IST `+05:30`), `category`, `branches`, `years`, and `action`.
- **Offline / Resilient Fallback**: Automatic rule-based regex parser when `USE_BEDROCK=0` or Bedrock is unavailable.
- **Smart Deduplication (`Seen by N students`)**: SHA-1 fingerprinting merges duplicate notices pasted by multiple students and increments `seen_by`.
- **Ask Radar (`/ask`)**: Student asks natural-language questions (*"What is due this week?"*) answered strictly from their open, uncompleted notices.
- **Urgency Radar Dials & Calendar Export**: Color-coded urgency rings (`red` <24h, `amber` <72h, `teal` >72h, `grey` missed), per-user **Mark done**, **"Only notices for me"** toggle, and `.ics` download.
- **Role-Based Official Notices**: Cognito `admin` users can publish `Official` notices and moderate any notice.
- **Scheduled Multi-Threshold Reminders (`backend/reminders.py`)**: Fires once at 72h, 24h, and 3h prior to each deadline.

### Roadmap for High-End Track 2 Polish
1. **Human-in-the-Loop Approval Flow**: Split `POST /notices` into `POST /notices/extract` (returns draft + confidence + ambiguous date/room flags) and `POST /notices/{id}/approve` via Step Functions before publishing or scheduling.
2. **Clubs & Classes Feed**: Follow/unfollow specific courses (e.g., `CS301`, `CSE-3A`) and student clubs (e.g., `AWS Cloud Club`, `Robotics`, `Placement Cell`).
3. **Room & Venue Tracking + Change Alerts**: Extract `room`, support `PUT /notices/{id}` to move a room or deadline, append `change_history`, render visual old -> new diffs, and dispatch urgent **SES/SNS Change Alerts**.
4. **Who Has Seen It (Read Receipts)**: Replace the simple duplicate counter with `POST /notices/{id}/seen` and `GET /notices/{id}/receipts` so reps and faculty can see exactly who has acknowledged the latest revision.
5. **Extended Roles & Timeline View**: Support `student`, `class_rep`, `club_lead`, and `faculty` roles plus a weekly timeline view in the frontend.

---

## Project Structure

```text
notice-radar/
├── backend/
│   ├── app.py              # Lambda HTTP router, profile, deduplication, Ask Radar
│   ├── extractor.py        # Bedrock Nova Converse extraction/Q&A + rule-based fallback
│   ├── media.py            # S3 screenshot upload & SigV4 presigned URLs (local folder fallback)
│   ├── metrics.py          # CloudWatch Embedded Metric Format (EMF) emitter
│   ├── reminders.py        # 72h / 24h / 3h reminder dispatcher via SNS
│   ├── store.py            # DynamoDB table wrapper (local JSON fallback)
│   └── requirements.txt    # Runtime dependencies (boto3 provided by Lambda)
├── frontend/
│   ├── index.html          # Single-page app (Cognito auth, Radar dials, Ask Radar, .ics)
│   └── config.js           # Runtime API/Region/Cognito config (written by deploy.sh)
├── template.yaml           # AWS SAM template (12 AWS services)
├── deploy.sh               # One-command build, deploy, S3 sync & demo user setup
├── local_server.py         # Local HTTP server + background reminder loop (no AWS needed)
└── test_local.py           # Backend integration test suite (offline mode)
```

---

## API Endpoints

All routes are served by `backend/app.py` behind API Gateway with a Cognito JWT Authorizer (or local mock user when running `local_server.py`).

| Method | Path | Description |
| :--- | :--- | :--- |
| `GET` | `/health` | Health check (`{"ok": true}`) |
| `GET` | `/me` | Get current user's profile (`email`, `branch`, `year`, `done`, `subscribed`, `admin`) |
| `PUT` | `/me` | Update `branch` and `year` (also updates SNS subscription filter policy if subscribed) |
| `POST` | `/me/done` | Mark or unmark a notice as done for the current user |
| `POST` | `/me/reminders` | Subscribe user's email to the SNS topic with branch/year filter attributes |
| `GET` | `/notices` | List all notices sorted by deadline (`deadline_epoch` ascending, undated last) |
| `POST` | `/notices` | Extract notice from text and/or base64 image, deduplicate, and store |
| `DELETE` | `/notices/{id}` | Delete a notice (restricted to creator or `admin`) |
| `POST` | `/ask` | Ask a question grounded in the user's open, matching notices |

---

## Run Locally (No AWS Required)

1. **Start the local server** (uses rule-based extraction and `local_data/` JSON storage):
   ```bash
   python local_server.py
   ```
   Open [http://localhost:8000](http://localhost:8000).

2. **Run backend tests**:
   ```bash
   python test_local.py
   ```
   Tests cover profile validation, notice extraction, cross-user deduplication, admin vs. owner authorization, per-user done state, Ask Radar filtering, reminder threshold idempotency, and sorting/deletion.

*(To test against real Amazon Bedrock locally, configure AWS credentials and set `USE_BEDROCK=1` before running `local_server.py`.)*

---

## Deploy to AWS (One-Command SAM Deploy)

Recommended region: **`ap-south-1`** via AWS CloudShell.

```bash
bash deploy.sh
```

`deploy.sh` automatically:
1. Installs AWS SAM CLI if missing, runs `sam build` and `sam deploy`.
2. Reads stack outputs (`ApiUrl`, `ClientId`, `UserPoolId`, `FrontendBucketName`, `SiteUrl`) and generates `frontend/config.js`.
3. Syncs `frontend/` to the private S3 bucket served by CloudFront.
4. Provisions two evaluation Cognito accounts (remove/rotate after judging):
   - **Admin**: `judge@noticeradar.app` / `Radar2026demo`
   - **Student**: `student@noticeradar.app` / `Radar2026demo`

> **Tip:** If deployed notices show `extracted_by: rules` instead of `bedrock`, verify Bedrock model access in your region and update `/noticeradar/model-id` in **SSM Parameter Store** (e.g., `amazon.nova-lite-v1:0` or `apac.amazon.nova-lite-v1:0`).

---

## Security, Privacy & Cost Guardrails

- **No Private Chat Access**: Users paste/upload only the notices they intentionally want tracked.
- **Private Storage**: Both `MediaBucket` and `FrontendBucket` block all public access; screenshots use 1-hour SigV4 presigned URLs and auto-expire after 60 days.
- **JWT Auth & Least Privilege**: API Gateway validates Cognito JWTs; `official` flags and global deletions are restricted by Cognito group/ownership checks.
- **Serverless Cost Efficiency**: Pay-per-request DynamoDB, Lambda + HTTP API, no NAT Gateways, no idle RDS/OpenSearch clusters.

---

## 3-Minute Hackathon Demo Flow

1. **Student Feed & Profile (25s)**: Sign in as `student@noticeradar.app`, set Branch/Year (and followed clubs/classes), and show the urgency-sorted Radar Board.
2. **Multimodal Extract + Human Review (45s)**: Paste a messy notice or drop a screenshot (*"End-sem exam form due Friday 5 PM"*). Show Bedrock Nova parsing the fields, human verification before finalizing, and `.ics` calendar export.
3. **Deduplication & Change Alert (45s)**: Paste a differently worded version of the same notice as another student to trigger `"Seen by 2 students"`; demonstrate an admin/rep official notice and room/deadline update alert.
4. **Ask Radar + AWS Console Verification (45s)**: Ask *"What is the most urgent thing I must do?"*, then show the live **CloudWatch Dashboard**, **DynamoDB tables**, and **EventBridge** reminder pipeline.
