# NutriSafe Data-Retention, Privacy, and Access-Control Policy

**Effective Date:** 26 December 2026
**Scope:** NutriSafe — Allergy-Aware Nutrition Planning & Professional Review Portal
**Database Principle:** No existing production records are automatically deleted or overwritten.

---

## 1. Data Categories & Retention Windows

| Data Category | Tables | Purpose | Retention Policy |
|---|---|---|---|
| Account & Authentication | `users` | Role-based sign-in and identity | Retained while account is active. On explicit user deactivation/deletion request, account is marked `is_active = false` (and optionally anonymized). |
| Client Profile & Preferences | `client_profiles` | Diet preference, optional biometrics, trainer-managed bounds | Retained while account is active. Anonymizable on explicit user purge request. |
| Allergy Declarations | `allergies` | Safety screening inputs for meal planning | Retained while account is active so plans are screened accurately. Deleted on explicit user purge request (all related plans are invalidated). |
| Daily Food Logs | `food_logs` | Daily nutrition tracking & trainer review | Retained while account is active. **Food logs are analysis inputs only and are never used automatically for AI/ML model training.** Deleted on explicit user purge request. |
| Nutrition Bound History | `nutrition_bound_versions` | Immutable history of trainer-configured limits | Retained indefinitely for professional traceability. |
| AI/ML Meal Plans & Reviews | `meal_plans`, `review_audits` | Drafts, slot replacements, trainer decisions | Retained for safety and academic/professional audit traceability. Retained in anonymized form if a user purges personal fields. |
| Portal Security & Event Audit | `portal_audit_events` | Auth, allergy, bound, assignment, profile, deletion events | Retained for security and compliance auditing (never stores passwords, password hashes, or tokens). |
| Rate-Limit Counters | In-memory only | Brute-force & abuse prevention | Ephemeral sliding window (5–15 minutes); never persisted to disk or database. |

---

## 2. Privacy & Access-Control Rules

1. **Strict Two-Role Model:** Only `client` and `trainer` roles exist. No public trainer or admin self-registration is permitted.
2. **Client Isolation:** Clients may read/write only their own allergies, food logs, profile data, and meal plans.
3. **Trainer Assignment Isolation:** Trainers may access records, nutrition bounds, and meal-plan reviews **only** for clients explicitly assigned to them.
4. **No Self-Approval:** Clients cannot set their own nutrition bounds or approve their own AI/ML meal plans.
5. **Allergy-Safety Limitation Disclosure:** USDA FoodData Central SR Legacy provides nutrient values only and cannot verify allergen absence or cross-contact. Any declared allergy triggers strict `NO_ELIGIBLE_OPTION` blocking.
6. **Nutrition Source Honesty:** User-entered nutrition labels are recorded as `manual_label` with `nutrition_verified = false` and never represented as USDA-verified. Unidentified foods are never assigned invented nutrition values.

---

## 3. User Data Export & Safe Deletion Workflow

- **Data Export (`GET /profile/data-export`):** Authenticated clients can download a JSON copy of their profile, allergies, food logs, meal plans, and review audit history at any time.
- **Account Deactivation / Anonymization (`POST /profile/delete-account`):**
  - Requires **current password re-verification** AND exact confirmation string `"DELETE MY ACCOUNT"`.
  - Sets `is_active = false` and clears HttpOnly auth/CSRF cookies immediately.
  - Only when `purge_personal_data = true` is explicitly selected are allergies, food logs, and identifying profile fields removed/anonymized (`Deleted Client #<id>`).
  - Immutable review and portal audit records are retained without raw personal identifiers for safety accountability.
- **Backups & Production Safety:** No automated background job deletes production database rows. Schema migrations are managed via reviewed, additive, reversible Alembic scripts (`backend/migrate.py`). Always snapshot the production PostgreSQL database before applying structural migrations.

---

## 4. Credential & Secret Handling

- Passwords are hashed exclusively with Argon2 (`pwdlib[argon2]`).
- Access tokens are stored in `HttpOnly`, `Secure` (production) cookies with `X-CSRF-Token` double-submit validation and `Origin`/`Referer` enforcement.
- Database URLs, `JWT_SECRET_KEY`, and passwords are supplied exclusively via environment variables and are never committed to Git or logged by the application.
