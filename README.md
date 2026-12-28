# FlowOps

Back-office automations demo for Bottega: mock shop / CRM / helpdesk / accounting APIs, six versioned workflows, and an ops dashboard.

In production I'd run these in n8n queue mode; this repo is the mock systems + equivalent automation logic so the demo works offline.

## Challenges and fixes

After the first version, the project went through a round of review, fixes and testing. The commit history shows each step.

| Problem | Fix |
|---|---|
| Keys and demo passwords were in the source code | They come from `.env`, and the app won't start without a strong secret key |
| Login attempts were not limited | 5 failures per 15 minutes are allowed for each address and email |
| Public webhooks were not authenticated | They require an HMAC-SHA256 signature, and bodies over 1 MB are rejected |
| Invoice decisions were not restricted by role | Only approvers and admins can approve or reject |
| File reads needed to be confined | They cannot leave the storage folder |
| An order could count as paid without saying so | The payload must say so explicitly |
| A public webhook could trigger the demo failure switch | It no longer can |
| `run.sh` did not find its `.env` file, so the API failed to start | It finds the file, and works on Windows (Git Bash) |

**Testing**

- 29 automated backend tests pass, including new ones for these fixes.
- The app was started from a clean copy, then checked for page loading, login, rejected wrong passwords and API responses.
- GitHub Actions runs linting, tests, dependency audits and a secret scan on every push.

## Run

```bash
./run.sh
```

- API: http://127.0.0.1:8105/docs  
- UI:  http://127.0.0.1:5205  

`run.sh` creates a `.env` on first start with random secrets and demo data enabled. Demo users are `ops@bottega.local` (can run workflows) and `approver@bottega.local` (can approve invoices); both use `FLOWOPS_DEMO_PASSWORD` from that file.

## Webhooks

`POST /workflows/webhooks/leads` and `/workflows/webhooks/orders` are public endpoints, so they require a signature: send `X-Signature: sha256=<hex>` where the digest is HMAC-SHA256 of the raw body keyed with `FLOWOPS_WEBHOOK_SECRET`. Bodies over 1 MB are rejected. An order counts as paid only when the payload has `"payment_ok": true`.

## Roles

Any signed-in user can read runs and trigger workflows. Approving or rejecting an invoice needs the `approver` (or `admin`) role.

## Layout

| Path | Role |
|------|------|
| `backend/flowops/` | FastAPI app, mocks, runner |
| `workflows/*.json` | Versioned workflow definitions |
| `outbox/` | Email stand-in (Mailpit substitute) |
| `files/` | Object-store stand-in (MinIO substitute) |
| `alerts/` | E1 failure alert files |
| `frontend/` | Ops dashboard (React) |

## Workflows

- **W1** Invoice — ingest → extract → validate → dup check → approval if >1000 → accounting  
- **W2** Leads — webhook → dedupe → score → CRM → round-robin → alert ≥70  
- **W3** Nurture — daily step for consented contacts; unsubscribe stops  
- **W4** Support — classify → FAQ draft if conf≥0.85 else human queue; SLA escalate  
- **W5** Orders — payment → stock → ship → invoice email; retries → dead-letter  
- **W6** Reporting — KPI snapshot + digest email  
- **E1** Failed runs → `run_logs` + `alerts/` file  

## Tests

```bash
source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env   # fill in the two secrets
cd backend && PYTHONPATH=. pytest ../tests -q
```

## Development

```bash
make install   # Python dev tools and frontend dependencies
make check     # ruff, tests, bandit, pip-audit, frontend lint and build
```

CI runs the same checks on every push and pull request, plus a secret scan with gitleaks. To run the linters before each commit: `pip install pre-commit && pre-commit install`.
