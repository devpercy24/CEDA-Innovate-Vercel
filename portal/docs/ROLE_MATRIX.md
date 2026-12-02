# Access-control matrix (enforced by FastAPI)

| Resource/action | Applicant | Evaluator | Adjudicator | Administrator | Consultant |
|---|---|---|---|---|---|
| Public landing / FAQ | Yes | Yes | Yes | Yes | Yes |
| Create Idea 360 draft | Own only | No | No | No | No |
| Complete five-stage intake | Own draft only, in order | No | No | No | No |
| View submitted idea | Own | Assigned | Review-complete / decided | Submitted onward | No |
| View Idea 360 walkthrough | Own | Assigned | Review-complete / decided | Submitted onward | No |
| Add assessment guidance | No | Assigned | Accessible | Accessible | No |
| Upload evidence/attachments | Own submitted idea | Per existing permitted workflow | No | No | No |
| Assign evaluators | No | No | No | Yes | No |
| Score 0–10 criteria | No | Assigned, open evaluation | No | No | No |
| Sign evaluator recommendation | No | Assigned, all criteria scored | No | No | No |
| Approve/reject/award | No | No | Only after review completion | No | No |
| Admin users/criteria/PDF documents | No | No | No | Yes | No |
| Audit event view | No | No | No | Yes | No |
| Reports / CSV | No | No | Yes | Yes | No |
| Consultant chat | Own | No | No | Assign/monitor | Handle assigned |
| Agent task dispatch | No | No | No | Send and monitor | Acknowledge/complete assigned |
| Account password / notifications | Own | Own | Own | Own | Own |

A draft is visible only to its applicant. Hidden navigation alone is **never** treated as authorization; API routes independently check role, assignment, ownership, state and CSRF. Applications use role `'submitter'` in the database for the user-facing **Applicant** role.

**FAQs are presented in the public/applicant help area only.** The `/faq` page is public; staff workspace navigation has no FAQ entry, and the former staff-facing FAQ editor is removed. Authenticated sessions expire after 30 minutes of inactivity.
