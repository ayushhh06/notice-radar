# Submission answers (AWS Code Quest, Track 2: Notice Radar)

## Project description (bullet points)
- **Problem:** Deadlines and room changes get buried in WhatsApp groups, emails and notice boards, so students miss fees, registrations and exams.
- **Idea:** Paste a notice or upload a screenshot (no private chats are read). Amazon Bedrock reads the deadline, room and who it applies to. A person checks it and approves it before anything is sent.
- **Who it helps:** Students, class representatives, club members and faculty.
- **Main features:**
  - Review and approve before sending, because dates can be misread
  - Email reminders 3 days, 1 day and 3 hours before, only to the branch and year concerned
  - Change alert when a room or deadline moves, with a count of who has pressed "Got it"
  - Shared board that merges duplicate notices, "Only for me" filter, Ask Radar questions, calendar export
  - Sign-in with Cognito, private screenshots, CloudWatch dashboard and alarm
- **AWS services (12):** Lambda, API Gateway, DynamoDB, Bedrock, Cognito, S3, CloudFront, SNS, EventBridge, Parameter Store, CloudWatch, CloudFormation (SAM)
- **AI tools used:** Claude (Anthropic) for code generation and review. Amazon Bedrock (Nova) in the app.
- **Libraries:** boto3, AWS SAM CLI. Frontend has none.
- **Login for evaluation:** admin `judge@noticeradar.app`, student `student@noticeradar.app`, password: (paste the one printed by deploy.sh)
- Sample data only. No real personal, medical or payment data.

## Final checklist (from the handbook)
- [ ] Repository is public, with README and architecture diagram
- [ ] No keys, passwords or .env files in the repository, including old commits
- [ ] Description in bullet points (above), login added
- [ ] Project demo video, 10 minutes at most, link opens in a private window
- [ ] AWS demo video: diagram, one real request through the services, code and console for each. Hide the account ID.
- [ ] Deployed URL works on a phone on mobile data
- [ ] AI tools and libraries listed
- [ ] Submitted before 10:00 pm, 13 December
- [ ] Services left running until the night of 16 December
