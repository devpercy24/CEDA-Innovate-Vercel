# CEDA Innovate · Requirements and test status

Source: attached 13-page **Citizen Entrepreneurial Development Agency Innovation Portal Hackathon** brief, especially pages 2, 5–8. The table distinguishes implemented software from operational services that cannot be verified on the developer's local machine.

| Brief requirement | Included functionality | What still needs verification |
|---|---|---|
| Page 2, clear mandatory submission interface | **Implemented**: Idea 360 five sequential validated stages; draft ownership and final confirmation | Manual testing with diverse applicants and mobile screen readers |
| Pages 2, 6, configurable team evaluations | **Implemented**: administrator assignments, weighted criteria, **single-form slider scorecard**, score lock, per-evaluator recommendations, completed-team gate | Staff usability test; live multi-user concurrency |
| Pages 2, 7, transparent status, feedback, approval and award | **Implemented**: status transitions, audit events, applicant tracking, notifications, human adjudication and revision cycle | Email alert delivery requires SMTP |
| Pages 2, 7, role access and intellectual property privacy | **Implemented**: server ownership/assignment checks; super-admin boundary; HttpOnly cookies; CSRF; private file access | Independent penetration test and privacy review |
| Page 6, analytics | **Implemented**: reporting dashboard, review duration, participation counts, CSV export and chat volume | Review information quality and statistical definitions |
| Page 5, public browser access and responsive layout | **Implemented**: existing Figma-inspired responsive web screens, CSS design token enhancements | Physical Safari/iOS/Android, Firefox and Edge tests |
| Page 5, applicant registration and identity verification | **Implemented**: self-registration, email verification token, admin invitations and activation | Real SMTP service, sender domain and deliverability |
| Page 5, passwords/reset | **Implemented**: 12+ character complexity, reset link, first-login change, session invalidation, rate limiting | Email provider and full account-recovery drill |
| Pages 5–6, admin content/document management | **Implemented**: publish/remove PDF forms, private applicant uploads (PDF, DOCX, PNG, JPEG) | Malware scanning pipeline in public hosting |
| Page 6, multi-agent live chat and support hours | **Implemented**: FIFO chat queue, automated basic FAQ notices, agent assignment, consultant tasks, 09:00–16:00 weekday rule, activity counts | Botswana public holiday calendar and actual staffing |
| Page 6, relevant FAQs and authority contacts | **Implemented**: FAQ content editor, public help centre and editable authority contacts | Populate contacts from verified regulator sources; CEDA ownership review |
| Page 6, free alert subscriptions | **Implemented**: in-app notifications and email preference controls | SMTP for email; SMS gateway if desired |
| Page 7, speed, auditing, privacy and scalability | **Implemented code**: fast browser UI, separate services, SQL models, audit logs and guarded routes | Automated performance/penetration/load tests, backups, DPIA and data-retention policy |
| Page 7, innovation beyond baseline | **Implemented**: evidence-sensitive sector playbooks, financial scenarios, funding gaps and optional consent-gated external model research | Provider/model setup and accuracy evaluation with domain experts |
| Page 5, 24/7 cloud hosting, cloud vendor/region/storage costs | **Not supplied in the ZIP**: FastAPI works locally | Select supplier, host region/cost, deploy HTTPS, health checks and availability monitoring |
| Page 8, demonstration/technical documentation/video/source | **Provided**: source code, schema, README, tests, running instructions and the tests and run guide | Team must create real public demo URL, walkthrough video, technical document (max 10 pages) and final submission package |
| Page 8, Botswana Data Protection Act 2024 | **Partially implemented**: data-access protection, optional AI consent, privacy policy text | Lawful-basis assessment, retention schedule, DPIA, vendor agreements and legal assurance |

**Important:** This is a build artifact, not a claim of completed regulatory certification, model training, real-time worldwide data feeds, cloud deployment, or successful delivery of emails/SMS without configuration. The project keeps the CEDA-directed visual language but is not represented as an officially commissioned public CEDA service until authorised.
