# Server-rendered HTML templates

Templates inherit from `base.html` (public), `auth_base.html` (authentication) or `app_base.html` (signed-in workspaces).

- `landing.html`: original photography-free CEDA landing layout and idea tracker.
- `register.html`, `login.html`, `forgot.html`, `reset.html`, `resend_verification.html`: account entry and recovery.
- `dashboard.html`, `*_dashboard.html`: applicant, evaluator, adjudicator, administrator and consultant role-specific workspaces.
- `journey_intro.html`, `journey_step.html`, `idea_detail.html`, `assessment.html`: the five-stage Idea 360 workflow and report views.
- `admin.html`, `audit.html`, `reports.html`: administration, score/workflow oversight, audit history and reporting.
- `chat.html`, `chat_room.html`, `notifications.html`, `profile.html`, `password.html`: support and account management.
- `faq.html`, `policy.html`, `message.html`: public supporting pages.

Do not link to applicant actions from staff dashboards; server-side role checks are authoritative.
