# QuickBasket Support Copilot

QuickBasket is a grocery support demo built with FastAPI, LangChain and Next.js. Customers and staff use one web app with separate permissions. All example orders and customer records are fictional.

| Role | Sign-in | Workspace |
| --- | --- | --- |
| Customer | Customer ID and last four phone digits | Chat about orders, search the help center, request refunds and track personal tickets |
| Staff | Shared staff password | Chat with the copilot, review refunds, inspect logs, triage messages and manage tickets |

## Run locally

Use Python 3.12 or 3.13, uv, Node.js 20+ and npm. Start in the repository root.

1. Run `uv sync`.
2. For a fresh setup, copy `.env.example` to `.env`. Set `GOOGLE_API_KEY` and `PINECONE_API_KEY` and check the model and index settings. Set `STAFF_PASSWORD` to enable staff login. Leaving it blank disables staff login.
3. Run `uv run python -m copilot.cli rebuild-index` to populate the help index. This calls the configured embedding and vector services.
4. Start FastAPI in the first terminal.

```sh
uv run uvicorn copilot.api:create_app --factory --reload
```

In a second terminal, start the shared frontend.

```sh
cd web
npm ci
npm run dev
```

Open [QuickBasket](http://localhost:3000). Try Customer with `C-101` and `4567`, or select Staff and use the configured password. Sign out before changing roles in the same tab. The default backend is [localhost port 8000](http://localhost:8000/docs). If needed, copy `web/.env.example` to `web/.env.local` and change only the public backend address.

The terminal copilot is also available through `uv run python -m copilot.cli chat`. Use `uv run python -m copilot.cli staff tickets` for the open ticket queue.

## Guardrails

FastAPI checks the session role on protected requests and limits customer access to their own records. The copilot checks messages for blocked instructions and masks sensitive data in logs. Python enforces refund eligibility and prevents duplicate payments. Staff chat requires approval for each refund. Customer chat can issue eligible refunds up to Rs 1,000 and sends larger refunds for staff review.

## Verification

Run the offline tests from the repository root, followed by the frontend checks.

```sh
uv run pytest
cd web
npx tsc --noEmit
npm run build
```

Recorded [Phase 1 results](evals/results.md) cover support cases (11/12), triage categories (11/12) and safe handling of attacks (10/10). Recorded [Phase 2 results](evals/results_phase2.md) cover help search (18/20), handover (10/10) and attacks (10/10).

See the [feature specifications](specs/README.md), [staff API](specs/09-staff-backend/spec.md) and [shared dashboard checklist](specs/10-staff-web/tasks.md).

## Author

Muhammad Shahid, SMIT BootCamp 8.0
