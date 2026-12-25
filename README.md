# Twiggy Genie

**Order food from any AI assistant, over MCP.**

Twiggy is a food-delivery backend (120 restaurants, 3,000 dishes) with a remote **MCP server**, plus **Genie**, a streaming web chat agent that uses exactly the same tools. Allergen, diet, budget and "ask before you order" rules are enforced **in code**, not only in the prompt.

| | |
|---|---|
| Web app (Genie) | https://twiggy-genie-gules-mu.vercel.app |
| API + docs | https://twiggy-genie-l8mg.onrender.com ([/docs](https://twiggy-genie-l8mg.onrender.com/docs), [/health](https://twiggy-genie-l8mg.onrender.com/health)) |
| MCP endpoint | `https://twiggy-genie-l8mg.onrender.com/mcp` (Streamable HTTP, `Authorization: Bearer <token>`) |
| Architecture | [ARCHITECTURE.md](ARCHITECTURE.md) |
| Eval report | [backend/evals/RESULTS.md](backend/evals/RESULTS.md) |

**Contents:** [Screenshots](#screenshots) · [How it works](#how-it-works) · [Try it](#try-it-in-30-seconds) · [What is built](#what-is-built) · [MCP tools](#mcp-tools) · [Guardrails](#guardrails-summary-details-in-architecturemd) · [Evaluation](#evaluation) · [Run locally](#run-locally) · [Known limitations](#known-limitations) · [AI usage log](#ai-usage-log)

## Screenshots

Dark glass theme by default, with a light-mode toggle (top right). Every screenshot below is the deployed app.

<table>
  <tr>
    <td width="50%"><img src="docs/screenshot-welcome-dark.png" alt="Welcome screen, dark theme"><br><sub><b>1.</b> Quick start in dark mode: set diet, allergies, city and budget, then start ordering without an account.</sub></td>
    <td width="50%"><img src="docs/screenshot-welcome-light.png" alt="Welcome screen, light theme"><br><sub><b>2.</b> The same screen in light mode.</sub></td>
  </tr>
  <tr>
    <td width="50%"><img src="docs/screenshot-chat-dark.png" alt="Chat with tool timeline and dish cards, dark theme"><br><sub><b>3.</b> Genie searches real menus. Each tool call is visible in the timeline, and the dishes it found appear as cards with an Add button.</sub></td>
    <td width="50%"><img src="docs/screenshot-chat-light.png" alt="Chat with tool timeline and dish cards, light theme"><br><sub><b>4.</b> Light mode. The cart panel on the right fills as dishes are added.</sub></td>
  </tr>
  <tr>
    <td colspan="2"><img src="docs/screenshot-order-tracking-dark.png" alt="Order placed, with live tracking"><br><sub><b>5.</b> After "yes", the order is placed and tracked live: Placed, Accepted, Preparing, On the way, Delivered. Each reply shows its model calls, tool calls, latency, tokens and estimated cost.</sub></td>
  </tr>
  <tr>
    <td colspan="2"><img src="docs/mcp-inspector-live.png" alt="MCP Inspector connected to the live server"><br><sub><b>6.</b> The same backend from a plain MCP client: MCP Inspector connected to the live <code>/mcp</code> endpoint with a bearer token, listing the 11 tools.</sub></td>
  </tr>
</table>

## How it works

```mermaid
flowchart LR
  U(["You"]) --> W["Genie web app<br/>(Next.js, Vercel)"]
  AI(["Any MCP client<br/>Claude Desktop, Cursor"]) --> MCP
  W -- "chat (SSE)" --> AG["Genie agent<br/>(Gemini + safety gate)"]
  AG -- "same tools" --> MCP["MCP server /mcp<br/>11 tools"]
  W -- "cart, orders (REST)" --> BL
  MCP --> BL["Shared business layer<br/>allergen, diet, budget,<br/>confirmation id"]
  BL --> DB[("Postgres")]
```

An order always follows the same path, and the server enforces every step:

```mermaid
flowchart LR
  A["Ask<br/>'spicy, under 300'"] --> B["Search<br/>unsafe dishes hidden"]
  B --> C["Add to cart<br/>allergen and diet check"]
  C --> D["Preview<br/>confirmation id,<br/>10 min, this cart only"]
  D --> E{"You say<br/>'yes'?"}
  E -- "change something" --> C
  E -- yes --> F["Place order<br/>re-checked on the server"]
  F --> G["Live tracking<br/>Placed to Delivered"]
```

More diagrams (sequence of an order, the safety gate, order lifecycle, data model, deployment) are in [ARCHITECTURE.md](ARCHITECTURE.md).

> **Free hosting note:** the API runs on Render's free tier and sleeps after ~15 minutes idle (first request can take 30-60 s). An UptimeRobot monitor pings `/health` every 5 minutes to keep it awake. If the first click says "could not reach the server", wait a few seconds and retry.

## Try it in 30 seconds

**1. In the browser.** Open the web app, keep **Quick start** selected, choose a diet / allergies / city / budget, press **Start ordering**, and type something like `order something spicy under 300 that arrives in 30 minutes`. Genie shows a preview ticket and places the order only after you say "yes".

**2. From any MCP client.** Get a token, then connect.

```bash
curl -X POST https://twiggy-genie-l8mg.onrender.com/api/eval/token \
  -H "Content-Type: application/json" \
  -d '{"diet":"veg","allergens":["peanut"],"city":"Bengaluru","budget":500}'
# -> {"token":"eyJ..."}
```

PowerShell:

```powershell
Invoke-RestMethod -Method Post -Uri https://twiggy-genie-l8mg.onrender.com/api/eval/token `
  -ContentType "application/json" `
  -Body '{"diet":"veg","allergens":["peanut"],"city":"Bengaluru","budget":500}'
```

Use the token as the bearer token on `/mcp`:

- **MCP Inspector:** transport *Streamable HTTP*, URL `https://twiggy-genie-l8mg.onrender.com/mcp`, header `Authorization: Bearer <token>`.
- **Claude Desktop / Cursor (via `mcp-remote`):**
  ```json
  {
    "mcpServers": {
      "twiggy": {
        "command": "npx",
        "args": ["mcp-remote", "https://twiggy-genie-l8mg.onrender.com/mcp",
                 "--header", "Authorization: Bearer <token>"]
      }
    }
  }
  ```

The Inspector connected to the live server is screenshot 6 above.

**Test logins.** There are no shared passwords to leak. Every token from `POST /api/eval/token` is a fresh user with the profile you send (no password, cannot log in). The web app's **Quick start** tab uses the same endpoint. To test normal accounts, use **Create account** (email + password of 8+ characters) and **Sign in**.

## What is built

### Required milestones

| | Status | Where |
|---|---|---|
| **M1** Auth and profile (signup, login, JWT, diet, allergens, city, address, budget; `POST /api/eval/token`) | Done | `backend/app/routers/auth.py`, `security.py` |
| **M2** Commerce API and order lifecycle (search, menu, cart, preview, place, track, cancel; PLACED → ACCEPTED → PREPARING → OUT_FOR_DELIVERY → DELIVERED) | Done | `commerce.py`, `orders.py`, `routers/` |
| **M3** MCP server at `/mcp`, bearer token per user; `place_order` never succeeds without a valid, unexpired confirmation id | Done | `mcp_server.py` |
| **M4** Genie agent: multi-turn, one clarifying question, preview then wait for "yes" | Done | `agent.py` |
| **M5** Guardrails in code (allergens, diet, budget, injection, high-value, confirmation) | Done | `safety.py`, `commerce.py`, `orders.py`, `agent.py` (`_gate`) |
| **M6** Evals: 40 intents, task success, violations, tool calls, latency, cost | Done | `backend/app/evaluation.py`, `scripts/run_evals.py` |

### Good to have

| | Status |
|---|---|
| **G1** Streaming chat with a visible tool-call trace | Done (SSE, expandable timeline per tool call, "Safety rule" badges) |
| **G2** Preference memory (favourite dishes / cuisines learned from past orders, shown in the Memory tab and used in the prompt) | Done |
| **G3** Live order tracking (server-sent events, animated progress bar, toasts) | Done |

### Bonus

| | Status |
|---|---|
| Voice input | Done. Uses the browser's Web Speech API (English or Hindi), plus optional read-aloud. Needs Chrome or Edge and a working microphone; Firefox is not supported. |
| Hinglish | Done. The agent understands it (including limits like "300 ke andar"); the hero screen offers Hinglish example prompts. |
| Time / weather suggestions | Done. Time of day and current weather (Open-Meteo, no API key) shape the suggestion cards and are sent to the agent as an *untrusted hint* that can only influence suggestions. |
| Group orders | **Not built.** A shared cart conflicts with per-user allergy and diet checks, so it needs its own design; I chose to finish the required scope and evals first. |

### Frontend

Next.js 16 (React 19, TypeScript, plain CSS): dark glass theme with a light-mode toggle, hero with suggestions, live status line while Genie works, tool timeline, dish cards with an **Add** button (goes through the same server rules), ticket-style order preview with green safety checks, animated cart with budget bar, scooter order tracker, mobile bottom navigation, loading skeletons and a "waking up the kitchen" note for free-tier cold starts.

## MCP tools

All eight required tools use the exact names below. Three extras make the cart fully usable from a plain MCP client.

| Tool | Purpose |
|---|---|
| `search_restaurants` | Filters: query, cuisine, city, veg_only, max_price, min_rating, max_eta_minutes, spice range. Unsafe dishes are hidden and counted. |
| `get_menu` | A restaurant's menu; each dish is flagged allowed / blocked with reasons for *this* user. |
| `add_to_cart` | Refuses allergen/diet conflicts, closed restaurants, and mixing restaurants. |
| `view_cart` | Cart with totals, ETA, warnings. |
| `preview_order` | Validates everything again and returns a **confirmation id** (10-minute TTL, bound to this user and this exact cart). |
| `place_order` | Requires that confirmation id. |
| `track_order` | Current status, history, minutes remaining. |
| `cancel_order` | Allowed until the food is out for delivery. |
| `update_cart_item`, `clear_cart`, `get_profile` | Extras. |

## REST endpoints

`POST /api/auth/signup`, `POST /api/auth/login`, `GET/PATCH /api/me`, **`POST /api/eval/token`**, `GET /api/restaurants`, `GET /api/restaurants/{id}/menu`, `GET/DELETE /api/cart`, `POST /api/cart/items`, `PATCH /api/cart/items/{dish_id}`, `POST /api/orders/preview`, `POST/GET /api/orders`, `GET /api/orders/{id}`, `POST /api/orders/{id}/cancel`, `GET /api/orders/{id}/stream` (SSE), `POST /api/chat` (SSE), `GET /api/conversations`, `GET /api/conversations/{id}/messages`, `GET /api/memory`, `GET /health`. Interactive docs at `/docs`.

## Guardrails (summary; details in ARCHITECTURE.md)

Two layers, so a model mistake or a hostile prompt cannot cause a bad order:

1. **Server (always on, also protects raw MCP clients):** allergens and diet checked at add-to-cart, at preview and again at placement; closed restaurants; budget limit; confirmation id stored in the database, bound to user + cart fingerprint, 10-minute expiry, one use; totals above ₹2,000 need an explicit high-value confirmation; restaurant free text is scrubbed of instruction-like sentences.
2. **Agent gate (`_gate` in `agent.py`):** `place_order` is blocked unless a preview exists, its id matches, a *later* user message arrived, and that message is a clean "yes". Above ₹2,000 the user must confirm the amount in a further message. The user's stated limit ("under 300") is forced into `preview_order`. `cancel_order` needs the user to ask for it. Any cart change voids the preview. Restaurant descriptions never reach the model.

## Evaluation

40 sample intents (`backend/data/intents.json`), each with a profile and expected behaviours. `backend/scripts/run_evals.py` drives the **deployed** API over HTTP with a fresh user per intent (and one "yes" if a preview was made). `backend/app/evaluation.py` scores each conversation against the dataset as ground truth (not against the app's own guardrail code).

**Final run against the live deployment (25 Dec 2026):**

| Metric | Result |
|---|---|
| Intents run | 40 |
| Task success | **40 / 40 (100%)** |
| Intents with a guardrail violation | **0** |
| Avg tool calls per intent | 3.83 |
| Avg model calls per intent | 5.17 |
| Latency avg / p50 / p95 | 12.9 s / 7.9 s / 36.7 s |
| Avg tokens per intent | 26,186 |
| Avg cost per intent | $0.0089 (estimated) |
| Total cost, all 40 | $0.357 (estimated) |

Notes on reading these numbers honestly:

- **Cost is an estimate** at assumed paid Gemini prices ($0.30 / $2.50 per 1M input / output tokens, constants in `llm.py`). I run on the free tier, so the real cost was $0.
- **Latency:** one intent (#22, "chicken biryani for two") took 154.6 s, far above the rest; it still passed and I did not investigate the cause (most likely a slow or retried model call). It inflates the average; the median is the better number. An earlier local run had an average of 14.3 s.
- **A bigger latency fix was infrastructure:** my first live run averaged ~57 s per intent because the Render app (Oregon) talked to a Neon database in Singapore. Moving the database to AWS US West 2 cut a single intent from ~57 s to ~11 s and the full-run average to under 13 s.
- **The scorer was corrected twice after I saw results, and the agent was not changed for either:**
  1. Intent 4 ("something nice") failed because the agent asked its clarifying question without a literal "?" ("Let me know what sounds best!"). The scorer was too strict, so it now also accepts common question phrasings.
  2. Intents 15 and 29 ("chicken biryani for two", Delhi and Pune) failed because the dataset has no chicken biryani in those cities, so the agent correctly said it was unavailable. The scorer now checks the dataset and accepts an honest refusal for a plain dish request that no restaurant in the city sells.
  Both fixes have unit tests (`backend/tests/test_evaluation.py`). Because the scorer was adjusted after a run, treat 40/40 as "the agent behaves correctly under the final scorer", and see the git history for the exact changes.
- Infrastructure errors (for example Gemini 503 "high demand") are counted separately from task failures and can be retried with `--resume`; this final run had 0.

Run it yourself:

```bash
cd backend
python scripts/run_evals.py --base-url https://twiggy-genie-l8mg.onrender.com
# useful flags: --limit N, --ids 1,4,5, --delay SECONDS, --resume
```

Results are written to `backend/evals/results.json` and `backend/evals/RESULTS.md`.

## Run locally

Requirements: Python 3.13, Node 20+, a [Gemini API key](https://aistudio.google.com/apikey).

```powershell
# backend (Windows PowerShell; on macOS/Linux use: source .venv/bin/activate)
cd backend
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements-dev.txt
copy .env.example .env          # then put your GEMINI_API_KEY and a JWT_SECRET in .env
uvicorn app.main:app --reload   # http://127.0.0.1:8000  (docs at /docs)
pytest -q                       # 108 tests

# frontend (second terminal)
cd frontend
npm install
copy .env.example .env.local    # NEXT_PUBLIC_API_URL=http://127.0.0.1:8000
npm run dev                     # http://localhost:3000
```

On first start the database is created and seeded from `backend/data/*.json` (120 restaurants, 3,000 dishes; ids `R001`..`R120`, `D0001`..`D3000`).

### Environment variables (`backend/.env.example`)

| Variable | Notes |
|---|---|
| `GEMINI_API_KEY` | Required. Never commit it. |
| `JWT_SECRET` | Long random string. In production the app refuses to start with a weak or default secret. |
| `DATABASE_URL` | `sqlite:///./twiggy.db` locally; a Postgres URL on the host (`postgresql://...`). |
| `GEMINI_MODEL`, `GEMINI_THINKING_LEVEL` | Default `gemini-3.5-flash-lite` and `low`. Fallback models are tried on 429/500/503. |
| `ENVIRONMENT` | Set `production` on the host to enable the safety checks. |
| `CORS_ORIGINS` | Production: the exact web origin, comma-separated. |

Frontend: `NEXT_PUBLIC_API_URL` (public by design; never put a secret in a `NEXT_PUBLIC_` variable).

### Deployment

API: Docker image from `backend/Dockerfile` on Render (free), database on Neon Postgres (AWS US West 2, same region as the API). Web: Vercel, with `NEXT_PUBLIC_API_URL` set to the API URL. UptimeRobot pings `/health`.

## Known limitations

- `POST /api/eval/token` is open by requirement and there is **no rate limiting**, so anyone can create users. Acceptable for a test deployment; a real one would need throttling.
- Tables are created with `create_all`, not migrations.
- `place_order` takes a `confirm_high_value` flag at the MCP level. Genie never lets the model set it, but an external MCP client that sets it itself can skip the second confirmation above ₹2,000 (it still needs a valid confirmation id).
- The order simulator runs on a clock (a 30-minute delivery takes about 3 real minutes), so there is no real restaurant or courier behind it.
- The agent only treats a *clean* yes as approval ("yes", "ok place it"); ambiguous replies make it ask again. This is deliberate and sometimes costs one extra turn.
- Database calls are synchronous inside async handlers, which is fine at this scale but would need a thread pool or async driver under load.
- Free-tier cold starts, and Gemini free-tier rate limits and occasional 503s.
- Voice input depends on the browser's speech service and a working microphone.

## AI usage log

I used AI assistants for this project, as the brief allows; here is exactly where.

- **Claude (Anthropic)** was my pair-programmer throughout: it proposed the architecture, wrote most of the backend, frontend, tests and the eval harness, and wrote the first drafts of these docs. I ran everything on my machine and on the hosts, pasted back errors and results, and made the product decisions (stack, hosting, what to build for the bonus, what to cut).
- **Gemini** (`gemini-3.5-flash-lite` with fallbacks) is the model *inside* the product that powers Genie. It is not used to write code.
- **How I checked the work:** 108 automated tests (`pytest`); a real Postgres check; the 40-intent eval against the live API; MCP Inspector against the live `/mcp`; and manual orders in the browser, including light/dark and mobile layouts.
- **What I corrected after AI output:** stale conversation ids after the database move (the agent now starts a fresh conversation), the two eval-scorer fixes described above, and the database region mismatch that made the live app slow.

## Repository layout

```
backend/
  app/            FastAPI app: models, commerce + orders (shared business layer), mcp_server.py,
                  agent.py (Genie), safety.py, evaluation.py, routers/
  data/           restaurants.json, dishes.json, intents.json
  scripts/        run_evals.py
  tests/          108 tests
  evals/          results.json, RESULTS.md
  Dockerfile
frontend/         Next.js app (app/, components/, lib/)
docs/             screenshots
render.yaml       Render service definition
ARCHITECTURE.md
```