# Nutrition Risk Queue

An MVP clinical-decision-support web app for hospitals, clinics, and nursing
homes. Nurses screen adult patients for malnutrition risk using an
**NRS-2002-style** or **MUST-style** workflow. The app calculates risk
deterministically, creates dietitian referrals automatically, and surfaces a
queue of patients who need nutrition reassessment today.

> ⚠️ **This tool supports nutrition risk screening and does not replace clinical
> judgment or local hospital policy.** It is decision *support*, not a diagnostic
> tool. No AI/LLM is used for scoring — all scoring is deterministic and lives in
> one place (`nrq/scoring.py`).

## Tech stack

- **Backend:** Django 6
- **UI:** Django templates + HTMX + Tailwind CSS — all assets **self-hosted**
  (`nrq/static/`), so the app renders fully offline. The built CSS is committed;
  Node is only needed when changing styles: `npm install && npm run build:css`
  (or `npm run watch:css` during development).
- **DB:** SQLite for local dev; switch to Postgres via `DATABASE_URL`
- **PDF:** ReportLab (pure-Python, no system libraries to install)
- **Auth:** Django auth; roles are auth Groups (Nurse, Dietitian, Admin)
- **Tests:** pytest + pytest-django

## Quick start (Docker)

```bash
docker compose up --build
```

Open http://127.0.0.1:8000/ — migrations run automatically and fake demo data
is seeded on first start (the SQLite DB persists in the `nrq_data` volume).
Sign in with the one-click demo buttons or the credentials below.

## Quick start (local Python)

```bash
# 1. Create a virtualenv and install dependencies
python3 -m venv .venv
source .venv/bin/activate            # Windows: .venv\Scripts\activate
pip install -r requirements.txt

# 2. (optional) configure environment
cp .env.example .env                 # defaults work out of the box (SQLite)

# 3. Migrate and load fake demo data
python manage.py migrate
python manage.py seed_demo

# 4. Run it (single command)
python manage.py runserver
```

Open http://127.0.0.1:8000/ — you land on the **public marketing/demo page**.
The authenticated app lives at `/dashboard/`.

## Demo mode (no setup)

When `DEMO_MODE` is on (default whenever `DEBUG=True`) you get:

- A **"Demo mode"** badge in the top bar.
- **One-click role login** on the landing and sign-in pages — *Continue as
  Nurse / Dietitian / Manager*. These auto-create the demo accounts and
  **auto-seed fake data if the database is empty**, so a demo works without
  running `seed_demo` first.
- A **guided scenario** (`Dashboard → Run demo scenario`) built around patient
  **Maria Gonzalez** (Med-Surg, recent weight loss, reduced intake).

To disable for a production-style run: set `DEMO_MODE=False` in `.env`.

### 5-minute demo script

1. **Landing page** → "View demo dashboard" (signs you in as a nurse).
2. **Dashboard** → point at the value cards + the green insight banner
   ("N patients identified before risk became severe").
3. **Run demo scenario** → open **Maria Gonzalez**.
4. **New screening** (NRS-2002): answer *Yes* to weight loss & reduced intake,
   set moderate scores — watch the **live risk preview** flip to **High** and the
   "referral will be created" note appear.
5. **Calculate Risk** → the result page is the "aha moment": big risk badge,
   score breakdown, and **"Dietitian referral created automatically."**
6. Sign out → **Continue as Dietitian** → **Referral Queue**, filter **High
   risk** / **Overdue**, **Assign me**, open the referral, add a note.
7. **Continue as Manager** → **Reports** (risk distribution, screenings/day,
   reassessment completion) and **Reassessment Today** worklist.
8. On any result → **Export PDF** to show the clinical report.

## Demo credentials

Password for all demo accounts: **`demo12345`**

| Username          | Role       | Can do                                        |
| ----------------- | ---------- | --------------------------------------------- |
| `nurse_demo`      | Nurse      | Create patients, complete screenings          |
| `dietitian_demo`  | Dietitian  | Work the referral queue, notes, tasks         |
| `admin_demo`      | Admin      | Everything + Django admin at `/admin/`        |

`admin_demo` is a superuser, so it can also reach the Django admin and manage
users/groups.

## Common commands

```bash
python manage.py migrate                 # apply migrations
python manage.py makemigrations          # after changing models
python manage.py seed_demo               # (re)load fake demo data
python manage.py createsuperuser         # create your own admin
python manage.py runserver               # run the dev server
python -m pytest nrq/tests               # run the test suite
```

## Switching to Postgres

1. Uncomment `psycopg[binary]` in `requirements.txt` and `pip install -r requirements.txt`.
2. Set `DATABASE_URL` in `.env`, e.g.
   `DATABASE_URL=postgres://user:password@localhost:5432/nrq`
3. `python manage.py migrate`

## Project structure

```
config/            Django project (settings, urls, wsgi)
  settings.py      Env-driven; SQLite default, DATABASE_URL -> Postgres
nrq/               The application
  models.py        Patient, Screening, Referral, FollowUpTask, ClinicalNote
  scoring.py       *** Centralized deterministic scoring (NRS-2002 + MUST) ***
  services.py      Applies a ScoringResult: creates referrals / tasks
  queries.py       Queue filters, reassessment, dashboard, alerts
  export.py        PDF (ReportLab) + JSON (EHR placeholder) export
  forms.py         Patient + screening + referral + task forms
  views.py         All views (dashboard, patients, screening, queue, tasks)
  permissions.py   Role helpers + role_required decorator
  context_processors.py  Sidebar counts, role flags, disclaimer
  templatetags/    nav_link, risk_badge helpers
  templates/       base + page templates + HTMX partials
  management/commands/seed_demo.py   Fake demo data
  tests/           pytest suite
```

## Scoring logic (single source of truth: `nrq/scoring.py`)

**NRS-2002-style**
- Pre-screen: BMI < 20.5, weight loss (3 mo), reduced intake (1 wk), severely
  ill — each yes/no/unknown.
- All four "no" → **low risk**, re-screen in 7 days, no referral.
- Otherwise: `total = nutritional impairment (0–3) + disease severity (0–3) +
  age adjustment (+1 if ≥ 70)`.
  - `0–2` → low/moderate, no referral, re-screen in 7 days.
  - `≥ 3` → **high risk**, automatic dietitian referral, reassess in 1 day.

**MUST-style**
- BMI score: `> 20 → 0`, `18.5–20 → 1`, `< 18.5 → 2`.
- Weight-loss score: `< 5% → 0`, `5–10% → 1`, `> 10% → 2`.
- Acute-disease score (no intake > 5 days): `yes → 2`, `no → 0`.
- `total` → `0 = low`, `1 = medium` (reassessment task in 3 days),
  `≥ 2 = high` (automatic referral + reassess tomorrow).

## Features

- Patient registry with search
- Two screening workflows with dynamic (HTMX) form sections
- Risk result page with score breakdown, badge, recommended action
- Dietitian referral queue with filters (open / high / medium / ward / today /
  overdue / closed) and HTMX actions (assign-to-self, status, notes, close)
- Follow-up tasks + "Reassessment Today" (due today / overdue / high-priority)
- Dashboard cards + recent high-risk / open referrals / reassessment lists
- In-app alert banners (high risk, overdue referral, reassessment due, not
  screened within 7 days of admission)
- PDF export and JSON export (HL7/FHIR placeholder) for a screening
- Seed command with **fake** demo patients only (no real patient data)

## Acceptance criteria — how to verify

1. Run locally → `python manage.py runserver`.
2. Log in as `nurse_demo`, `dietitian_demo`, `admin_demo`.
3. As nurse: Patients → New Patient → save.
4. New Screening → NRS-2002 (answer yes / high scores) → high-risk result.
5. New Screening → MUST (low BMI, >10% loss, acute yes) → high-risk result.
6. High-risk patient appears in the Referral Queue automatically.
7. Dashboard shows high-risk and reassessment counts.
8. "Reassessment Today" lists due/overdue patients.
9. Result page → Export PDF and Export JSON.
10. `python -m pytest nrq/tests` → all pass.

## Assumptions made about clinical scoring

- NRS-2002 categories `0–2` are presented as a single **Low** badge ("low/
  moderate") since the spec groups them with no automatic referral.
- "Unknown" pre-screen answers are treated like "yes" — they move the patient
  into full scoring (conservative / safety-first).
- MUST BMI band boundaries use `> 20`, `>= 18.5`, else; weight-loss bands use
  `< 5`, `<= 10`, else — matching the spec's inclusive ranges.
- MUST **low** risk gets a routine 7-day re-screen date so it still shows up in
  reassessment workflows (the spec only specifies medium/high explicitly).
- Height is entered in **cm**, weight in **kg**; BMI is computed for you.

## Product gaps before selling to real hospitals

- **Compliance:** no HIPAA/BAA, encryption-at-rest, or formal audit log yet —
  do **not** put real PHI in this build. (UI carefully says "supports clinical
  workflow", never claims compliance or device certification.)
- **Real EHR integration:** JSON export is an HL7/FHIR *placeholder*, not a
  validated resource.
- **Auth hardening:** SSO/SCIM, password policies, session controls.
- **Multi-tenancy & billing:** single-tenant; pricing page is pitch-only (no
  billing implemented).
- **Clinical validation:** scoring thresholds need local clinical-governance
  sign-off; "unknown" pre-screen answers are treated conservatively as "yes".
- **Scale/ops:** pagination on long tables, background jobs for email/SMS
  reminders, monitoring, backups.
- **Accessibility & i18n:** WCAG audit and translations not done.

## Notes for maintainers (this redesign)

- All scoring stays in `nrq/scoring.py` (deterministic, unit-tested). UI never
  re-implements scoring; the screening wizard's live preview *mirrors* it for UX
  only — the saved result is always computed server-side.
- Shared UI: `_head.html` holds meta + self-hosted asset tags only; the Tailwind
  theme lives in `tailwind.config.js` and component classes in
  `static_src/input.css` (rebuild with `npm run build:css`). Reusable partials:
  `_stat_card`, `_referral_row`, `_yesno`, `_kv`, etc.
- Gotcha: `{% block %}` tags inside an `{% include %}`d template are never
  overridden by child templates — `title`/`head_extra` blocks therefore live in
  `base.html`, not `_head.html`.
- Demo data/users live in `nrq/demo.py`; the `seed_demo` command and the
  in-app one-click demo both call it.
```
