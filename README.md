# FlowOps

Back-office automations demo for Bottega: mock shop / CRM / helpdesk / accounting APIs, six versioned workflows, and an ops dashboard.

In production I'd run these in n8n queue mode; this repo is the mock systems + equivalent automation logic so the demo works offline.

## Run

```bash
./run.sh
```

- API: http://127.0.0.1:8105/docs  
- UI:  http://127.0.0.1:5205  

Login: `ops@bottega.local` / `password123`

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
cd backend && PYTHONPATH=. pytest ../tests -q
```

## About the code

This project was made with AI assistance. All fixing and code review was done by me ([BlackMirza01](https://github.com/BlackMirza01)).
