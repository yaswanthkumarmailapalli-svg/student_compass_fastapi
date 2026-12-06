# Verify scholarship email goes to the correct college administrator

## What this build changes

Scholarship email recipients now come only from `colleges.coordinator_email` for the college linked to the selected scholarship application. The browser cannot override the recipient, and the legacy global `COORDINATOR_EMAIL` setting is not used for scholarship messages. The preview displays the exact recipient that the send endpoint will use.

## 1. Confirm the administrator address in MySQL

Run this in MySQL Workbench:

```sql
USE dropout_predictor;

SELECT
    c.id AS college_id,
    c.college_name,
    c.coordinator_name,
    c.coordinator_email,
    a.id AS application_id,
    a.student_identifier,
    a.email_status
FROM colleges AS c
JOIN scholarship_applications AS a ON a.college_id = c.id
ORDER BY a.id;
```

Check `coordinator_email` with the institution. If it is not the correct administrator's address, update it (replace the example values):

```sql
UPDATE colleges
SET coordinator_name = 'Correct Administrator Name',
    coordinator_email = 'correct.admin@college.edu'
WHERE id = 1;
```

Run the SELECT query again and verify the address before sending.

## 2. Configure real Gmail SMTP

Edit `backend/.env` and set your own values:

```env
ENABLE_LIVE_EMAIL=true
SMTP_HOST=smtp.gmail.com
SMTP_PORT=587
SMTP_USER=your-sending-gmail@gmail.com
SMTP_PASSWORD=your_16_character_google_app_password
SMTP_FROM=your-sending-gmail@gmail.com
SMTP_SECURITY=starttls
SMTP_PROVIDER=gmail
```

Use a Google App Password (with 2-Step Verification enabled), not your normal Gmail password. Keep `.env` private; never commit it or share it. Leave `COORDINATOR_EMAIL` unset/blank: the scholarship recipient is read from the selected college record.

## 3. Restart the backend

Stop the running server with Ctrl+C, then start it again using the project's Windows startup instructions. Environment changes are read when the process starts.

## 4. Send a controlled test

Use a pending scholarship application (the existing database may have IDs 2 or 3 pending; confirm first):

```sql
SELECT id, student_identifier, email_status
FROM scholarship_applications
ORDER BY id;
```

In Student Compass, enter the pending application ID and click **Preview Email**. Confirm the displayed `To` address exactly matches the administrator address verified in step 1. Only then click **Send Verification Email**.

Do not use an application already marked `Sent` or `Captured`; this backend intentionally blocks sending it again. Use a pending application for the test.

## 5. Verify the result

Check the API/UI success response and then run:

```sql
SELECT id, student_id, recipient_email, channel, status, created_at
FROM outreach_logs
ORDER BY id DESC
LIMIT 10;

SELECT id, student_identifier, email_status, email_sent_at
FROM scholarship_applications
ORDER BY id;
```

The newest scholarship outreach row must have the correct `recipient_email` and `status = 'Sent'`; the application should show `email_status = 'Sent'` with a timestamp. Also check the recipient's Inbox and Spam/Junk folder.

**Important:** `Sent` means the SMTP server accepted the message. It is not proof that it reached the Inbox or was read. For a final recipient verification, send first to an administrator-controlled mailbox and confirm receipt there.
