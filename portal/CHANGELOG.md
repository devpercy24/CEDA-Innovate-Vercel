# Changelog

## GitHub-ready release — access and notification improvements (2026-11-21)

- Replaced the super-admin's basic role dropdown with accessible responsibility cards, an account identity panel, before/after permission preview and a confirmation step.
- Added an optional, audited reason for role changes. No-op role changes do not generate unnecessary audit entries or end sessions.
- Corrected the unread notification badge to use an accurate database-wide count and a clear red indicator.
- Opening an update now marks it read before following its internal link. Added an **Unread** inbox filter and **Mark all as read** action.
- Verified read notifications remain read after logout/login, and blocked cross-user notification access.
- Added regression tests and step-by-step team installation instructions.
- Preserved the existing CEDA colours, photo-free landing page, dashboards, Idea 360 journey, evaluation process and consultant chat.

No database schema changes are required for this release.
