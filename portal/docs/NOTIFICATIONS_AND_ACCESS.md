# Account governance and notification lifecycle

## Super administrator access

The administration screen offers a searchable account directory. Selecting **Manage** opens a dialog showing the person's name, email, current role, verification state and account status. For the super administrator, roles are presented as selectable responsibility cards. The manager displays a before/after preview and requires a second confirmation before submitting.

Server-side checks always take priority over what appears on screen:

- Only the super administrator can change staff roles. The protected super-admin account cannot be reassigned or disabled.
- Accounts must be verified before promotion to staff roles.
- Evaluators with live assignments must have their cases reassigned before being moved to another role.
- Changes are saved to the audit table, optionally with a short reason, and terminate the affected user's active sessions.
- Account enabling/disabling is distinct from changing a role, and requires confirmation.

The underlying role names are `submitter`, `evaluator`, `adjudicator`, `agent` and `admin`. These are displayed with user-friendly labels such as Applicant and Consultant. Role change requests continue to use `POST /admin/users/{id}/role`, with CSRF and role checks.

## Notifications

Unread status belongs to the **notification record in the database**, specifically `notifications.read_at`. It is not reconstructed from browser cookies, device storage or fresh login sessions.

- A newly created notification has `read_at = NULL`; the top-right notification badge counts these records and uses a red background.
- Visiting `/notifications` lists recent updates **without automatically marking them read**.
- Clicking an update submits `POST /notifications/{id}/open`, marks only the user's own update read, and redirects to its internal portal location.
- `POST /notifications/{id}/read` provides a standalone Mark read action. `POST /notifications/read-all` marks the user's unread updates read in a single action.
- A read item remains visible in **All updates** but not in **Unread**, and is excluded from the unread badge on future sign-ins or devices.
- The badge uses `GET /api/v1/notifications/unread-count`, which counts every unread notification in the database, not only a paginated subset. This GET poll does not renew idle login sessions.
- Opening a notification cannot redirect to an external website. Read and open actions enforce ownership.

The notifications table already contains `read_at`, so this release **requires no additional MySQL migration**.

## Verification

Use `python -m pytest -q` from the repository root. `tests/test_notifications_and_access.py` covers unread persistence across logins, user ownership, external-link rejection, role manager rendering and audited role changes. These tests run against a temporary SQLite database and do not modify a real MySQL installation. Test again using your own MySQL Server before production launch.
