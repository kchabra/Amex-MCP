# Amex Gold MCP Server — Product Documentation

**Version:** 1.0  
**Author:** Interview Prototype  
**Date:** March 2026  
**Purpose:** Technical product documentation for the Amex Gold Card MCP Server — a consumer-facing AI tool that connects Claude Desktop to real financial data sources to surface card benefits, credit utilization, spending insights, and MR points intelligence.

---

## Table of Contents

1. [Product Overview](#1-product-overview)
2. [Architecture Overview](#2-architecture-overview)
3. [Data Sources](#3-data-sources)
4. [Authentication & Security](#4-authentication--security)
5. [Tool Catalog — Read Tools (Sync)](#5-tool-catalog--read-tools-sync)
6. [Tool Catalog — Read Tools (Async & Streaming)](#6-tool-catalog--read-tools-async--streaming)
7. [Tool Catalog — Write Tools](#7-tool-catalog--write-tools)
8. [Data Governance & Compliance](#8-data-governance--compliance)
9. [Benefits & Redemption Data](#9-benefits--redemption-data)
10. [Mock Transaction Injection](#10-mock-transaction-injection)
11. [File Structure](#11-file-structure)
12. [Setup & Configuration](#12-setup--configuration)
13. [Demo Scenarios](#13-demo-scenarios)

---

## 1. Product Overview

The **Amex Gold MCP Server** is a Model Context Protocol (MCP) server that gives Claude Desktop access to a cardholder's financial data and Amex Gold card program information. It enables natural language queries like:

- *"Am I making the most of my Gold card this month?"*
- *"I have 52,000 points and want to go to Tokyo — what are my options?"*
- *"I'm thinking about dinner in the West Village tonight"*

The server connects four data sources — Plaid (banking), Google Places (dining), static Amex benefits config, and user-managed MR points state — and exposes them through 15 typed MCP tools with full middleware enforcement.

**Key design principles:**
- Every session requires Plaid OAuth authentication before any tool executes
- All tools return structured JSON with audit metadata on every response
- No financial advice — data surfacing only, per Amex data governance policy
- Write operations use two-phase commit (preview → confirm) to prevent accidental mutations
- PII scrubbing on all transaction data before it reaches the LLM

---

## 2. Architecture Overview

```
Claude Desktop
     │
     │  MCP stdio transport
     ▼
┌─────────────────────────────────────────┐
│           server.py (MCP Server)        │
│                                         │
│  ┌─────────────────────────────────┐    │
│  │     Middleware Layer            │    │
│  │  • Session auth gate            │    │
│  │  • API key validation           │    │
│  │  • Rate limiting (per tier)     │    │
│  │  • Audit meta injection         │    │
│  │  • Compliance disclaimer        │    │
│  └─────────────────────────────────┘    │
│                                         │
│  ┌──────────┐  ┌──────────┐  ┌───────┐ │
│  │  Plaid   │  │ Google   │  │Static │ │
│  │  Client  │  │ Places   │  │Config │ │
│  └──────────┘  └──────────┘  └───────┘ │
│                                         │
│  ┌─────────────────────────────────┐    │
│  │     In-Memory State Store       │    │
│  │  • MR points balance            │    │
│  │  • Credit overrides             │    │
│  │  • Redemption goals             │    │
│  │  • Credit reminders             │    │
│  │  • Commit tokens (write ops)    │    │
│  └─────────────────────────────────┘    │
└─────────────────────────────────────────┘
     │                    │
     ▼                    ▼
Plaid Sandbox API    Google Places API
(transactions,       (restaurant data,
 balances)            ratings, Resy flags)
```

**Transport:** MCP stdio (Claude Desktop spawns the server process directly)  
**Language:** Python 3.11+  
**Framework:** `mcp` SDK + `httpx` for async HTTP  
**Auth:** Plaid OAuth (browser flow) + MCP API key (env var)

---

## 3. Data Sources

### 3.1 Plaid Sandbox
- **What it provides:** Transaction history, account balances, merchant names, transaction categories
- **How it connects:** OAuth flow via Plaid Link (browser-based). User completes Plaid Link → public token exchanged for access token → stored in `.env`
- **Sandbox credentials:** `user_good` / `pass_good` (Plaid test institution)
- **Access token:** `access-sandbox-db566738-30da-4c89-9eee-35776679dbb0`
- **Products used:** `transactions`
- **Date range logic:** Smart start date — if within first 3 days of month, looks back 30 days to ensure data availability. Always extends to end of current month to include mock transactions dated later in the month.

### 3.2 Google Places API
- **What it provides:** Real NYC restaurant data — name, address, rating, price level, phone, website, hours
- **How it connects:** `httpx` async GET to `maps.googleapis.com/maps/api/place/textsearch/json`
- **Neighborhood detection:** Parses query for NYC neighborhood keywords (West Village, Midtown, SoHo, Astoria, Flushing, LIC, etc.) and maps to lat/lng coordinates for location-biased search
- **Resy flagging:** Cross-references restaurant names against a curated list of known Resy partner restaurants
- **Fallback:** If Google Places API is unavailable or returns no results, falls back to a curated mock restaurant dataset covering Manhattan, Brooklyn, and Queens neighborhoods
- **Mock data includes:** Don Angie, Via Carota, Carbone, Le Bernardin, Eleven Madison Park, Lilia, Peter Luger, Casa Enrique, Mu Ramen, Tournesol, and more

### 3.3 Static Benefits Config (`src/config/benefits.py`)
- **What it provides:** Gold card benefit structure — all credit amounts, reset rules, qualifying merchants, points multipliers, other perks
- **Data:** Hardcoded from published Amex program terms
- **Key values:**
  - Annual fee: $325
  - Total annual credit value: $424 ($120 dining + $120 Uber + $100 Resy + $84 Dunkin)
  - Net value after credits: +$99 (credits exceed fee)
  - Welcome offer: 60,000 MR points after $6,000 spend in 6 months

### 3.4 Static MR Redemption Config (`src/config/redemptions.py`)
- **What it provides:** Published CPP (cents-per-point) values for all MR redemption types and all 20 transfer partners
- **Data sourced from:** TPG (September 2025) + published Amex program terms
- **Transfer partners:** 17 airline partners + 3 hotel partners

**Direct Redemption CPP Values:**

| Redemption Type | CPP | Category |
|----------------|-----|----------|
| Merchandise | 0.5¢ | 💀 Worst |
| Statement credit / cover charges | 0.6¢ | ❌ Poor |
| Amex Travel — cruises | 0.5¢–0.7¢ | ❌ Poor |
| Pay with Points (Amazon, Best Buy, Grubhub) | 0.7¢ | 😐 Below Average |
| Amex Travel — hotels | 0.7¢ | 😐 Below Average |
| Amex Travel — car/vacation rentals | 0.7¢ | 😐 Below Average |
| Ticketmaster | ~0.7¢ | 😐 Below Average |
| Charity — JustGiving | 0.7¢ | 😐 Below Average |
| Cash deposit (Amex Business Checking) | 0.8¢ | 😐 Below Average |
| Gift cards (most retailers) | 0.5¢–1.0¢ | 🎲 Variable |
| Gift cards — Home Depot | ~1.0¢ | 👍 Solid |
| Gift cards — Amex Gift Card | ~1.0¢ | 👍 Solid |
| NYC Taxi rides | 1.0¢ | 👍 Solid |
| Charity — Save the Children | 1.0¢ | 👍 Solid |
| Amex Travel — flights | 1.0¢ | 👍 Solid |
| Amex Fine Hotels & Resorts (FHR) | ~1.0¢ + perks | 👍 Solid |
| Airline transfer partners (premium cabins) | 2¢–10¢+ | 🏆 Best |

### 3.5 User-Managed State (`src/data/state.py`)
- **What it provides:** In-memory persistence for data that can't come from Plaid
- **Stored values:**
  - MR points balance (set manually by user via `set_points_balance`)
  - Credit utilization overrides (manual corrections via `log_credit_used`)
  - Redemption goals (set via `set_redemption_goal`)
  - Credit reminders (set via `enroll_credit_reminder`)
  - Two-phase commit tokens (5-minute TTL, consumed on use)
- **Persistence:** In-memory only — resets when server process restarts (new Claude Desktop session)

### 3.6 Mock Transaction Injection (`src/data/plaid_client.py`)
- **Why:** Plaid sandbox data doesn't include Grubhub, Uber Eats, Dunkin', or Resy transactions — the exact merchants needed to demo credit utilization
- **How:** After fetching real Plaid transactions, the client injects curated mock transactions for the current month if those merchants aren't already present
- **Mock transactions injected:**
  - Grubhub ($28.15, $34.82) — triggers dining credit
  - Uber Eats ($42.30) — triggers Uber Cash credit
  - Uber ($5.40, $18.75, $6.33) — triggers Uber Cash credit
  - Dunkin' ($6.47, $5.23) — triggers Dunkin' credit
  - Carbone NYC ($187.50) — triggers Resy credit (Resy partner)
  - Don Angie ($156.40) — dining, Resy partner
  - Via Carota ($124.00) — dining
  - Trader Joe's ($67.21) — groceries (4x)
  - Whole Foods ($89.34) — groceries (4x)
  - United Airlines ($500.00) — flights (3x)
  - Delta Air Lines ($342.00) — flights (3x)
- **Natural amounts:** All mock amounts are realistic (not round numbers) to blend naturally with real Plaid data

---

## 4. Authentication & Security

### 4.1 Session Authentication Gate
- **Mechanism:** Every new Claude Desktop session starts with `SESSION_AUTHENTICATED = False` in middleware
- **Gate:** Every tool except `connect_bank` raises a hard `ValueError` exception if session is not authenticated — Claude cannot bypass this with a soft error
- **Flow:**
  1. User starts new chat → any tool call raises auth exception
  2. Claude calls `connect_bank` → Flask OAuth server launches → browser opens
  3. User completes Plaid Link in browser → Flask writes `.oauth_session` signal file to disk
  4. User tells Claude "I'm done" → Claude calls `connect_bank` again → reads `.oauth_session` → calls `authenticate_session()` → all tools unlock
- **Signal file:** `.oauth_session` — written by Flask process, read by MCP process (cross-process IPC via filesystem). Deleted on startup (fresh session) and after successful auth.
- **Why filesystem IPC:** Flask and MCP server are separate processes. HTTP polling of Flask's in-memory state is unreliable. File on disk is the reliable cross-process signal.

### 4.2 Plaid OAuth Flow (`scripts/oauth_server.py`)
- **Server:** Flask app on `localhost:8765`
- **Routes:**
  - `GET /` — serves branded Plaid Link HTML page
  - `POST /exchange` — receives `public_token` from Plaid JS SDK, exchanges for `access_token`, writes to `.env` and `.oauth_session`
  - `GET /status` — returns auth status (used for debugging)
- **Browser page:** Branded "American Express" styled page with Plaid Link SDK integration. Gold color scheme, bank-level encryption messaging.
- **Sandbox credentials:** `user_good` / `pass_good`
- **Token storage:** `PLAID_ACCESS_TOKEN` written to `.env` file

### 4.3 API Key Validation
- **MCP API key:** `MCP_API_KEY` env var injected by Claude Desktop config
- **Validation:** Checks key is present in env (stdio transport — key is per-server, not per-request)
- **DEV_MODE:** Set `DEV_MODE=true` to skip API key validation during development

### 4.4 Rate Limiting
| Tier | Limit | Tools |
|------|-------|-------|
| `read` | 60/min | Most read tools |
| `sensitive_read` | 10/min | `get_recent_transactions` |
| `write` | 5/min | All write tools |
| `async_read` | 10/min | `analyze_membership_value` |
| `stream` | 10/min | `stream_spending_insights` |

### 4.5 PII Scrubbing
- Account numbers never returned in any tool response
- Transaction IDs anonymized before delivery to LLM
- `scrub_pii()` function applied to all transaction data in `get_recent_transactions`

### 4.6 Audit Metadata
Every tool response includes a `_meta` block:
```json
{
  "_meta": {
    "tool": "get_credit_utilization",
    "access_level": "read",
    "audit_tier": "enhanced",
    "data_source": "plaid_sandbox+mock",
    "timestamp": "2026-03-01T22:00:00Z",
    "compliance_note": "PII scrubbed. Account numbers never returned.",
    "governance": "AMEX DATA GOVERNANCE — NO FINANCIAL ADVICE: ...",
    "server": "amex-gold-mcp-v1"
  }
}
```

---

## 5. Tool Catalog — Read Tools (Sync)

### `get_card_benefits`
**Tier:** read (60/min)  
**Data source:** Static config  
**Call proactively when:** User asks about card value, membership, or what the Gold card offers

Returns the complete Gold card benefits overview:
- Points multipliers (4x dining, 4x groceries, 3x flights, 1x everything else)
- All four annual credits with amounts, qualifying merchants, and how-to-use instructions
- Total annual credit value ($424) vs annual fee ($325) — net positive $99
- Other perks (purchase protection, baggage insurance, trip delay, hotel collection)
- Current welcome offer (60,000 MR points after $6,000 spend in 6 months)

---

### `get_credit_utilization`
**Tier:** read (60/min)  
**Data source:** Plaid transactions + mock injection + manual overrides  
**Call proactively when:** User mentions dining, Uber, Dunkin', Resy, or asks about credits

The core tool. Returns utilization status for all four credits:

| Credit | Amount | Reset | Detection Method |
|--------|--------|-------|-----------------|
| Dining credit | $10/month | Monthly | Auto-detected via Plaid merchant matching (Grubhub, Cheesecake Factory, etc.) |
| Uber Cash | $10/month | Monthly | Auto-detected via Plaid (Uber, Uber Eats) |
| Dunkin' credit | $7/month | Monthly | Auto-detected via Plaid (Dunkin') |
| Resy credit | $50/semi-annual | Jan–Jun, Jul–Dec | Manual override (Resy can't be auto-detected from transaction data alone) |

For each credit, returns:
- `used` / `remaining` / `limit` in dollars
- `utilization_pct` (0–100)
- `progress_bar` (█░ ASCII visualization)
- `days_until_reset`
- `status` (✅ Fully used / ⚠️ Partially used / ❌ Unused — act now!)
- `qualifying_transactions` (list of matching transactions)
- `manually_overridden` flag + override note

---

### `get_spending_summary`
**Tier:** read (60/min)  
**Data source:** Plaid transactions  
**Parameters:** `period` — `current_month` (default), `last_month`, `ytd`

Returns category breakdown with Gold multiplier applied:
- **Dining** — 4x MR points
- **Groceries** — 4x MR points
- **Flights** — 3x MR points
- **Travel** — 3x MR points
- **Other** — 1x MR points

For each category: spend amount, points earned, transaction count, % of total spend, whether 4x is being maximized.

---

### `get_recent_transactions`
**Tier:** sensitive_read (10/min)  
**Data source:** Plaid transactions (PII scrubbed)  
**Parameters:** `limit` (max 50, default 20), `category` filter  
**Call:** Explicit user request ONLY — do not call proactively

Returns sanitized transaction list with:
- Merchant name, amount, date
- Category label (Dining/Groceries/Flights/Travel/Other)
- Points multiplier and estimated points earned
- Credit type flag (which credit this transaction counts toward)
- Full PII scrub applied — account numbers and transaction IDs anonymized

---

### `get_points_estimate`
**Tier:** read (60/min)  
**Data source:** Plaid transactions  
**Call when:** User asks how many points they're earning

Calculates estimated MR points earned for the current month:
- Breakdown by multiplier tier (4x spend, 3x spend, 1x spend)
- Total estimated points
- Note that actual posted points may vary slightly from Amex

---

### `get_nearby_dining`
**Tier:** read (60/min)  
**Data source:** Google Places API (with mock fallback)  
**Parameters:** `query` (required), `max_results` (default 5)  
**Call proactively when:** User mentions dinner, dining, going out, or a neighborhood

Calls Google Places API with neighborhood-aware location biasing. Returns for each restaurant:
- Name, address, rating, price level, phone, website
- `resy_partner` flag (true/false)
- `dining_credit_eligible` flag
- `amex_gold_note` — which credits apply

Also surfaces the user's current credit status:
- Resy credit remaining + days until reset
- Dining credit remaining + qualifying partners

**Neighborhood support:** West Village, East Village, SoHo, Tribeca, Midtown, UES, UWS, Williamsburg, Park Slope, DUMBO, Astoria, Flushing, LIC, Jackson Heights, and more.

---

### `get_redemption_options`
**Tier:** read (60/min)  
**Data source:** Static MR redemption config + user's stored points balance  
**Parameters:** `intent` (optional travel destination or goal), `min_points` (optional filter)  
**Governance:** DATA ONLY — no advisory language, no "you should", no recommendations

Returns published CPP values for all MR redemption types, filtered and sorted by intent:
- Transfer partners ranked by CPP (with intent-based boosting — e.g., "Tokyo" surfaces ANA first)
- Dollar value of user's points at each CPP rate
- Transfer ratio, excise tax flag, transfer time
- Sweet spots for each partner (e.g., ANA business class to Japan)
- Non-transfer options (Amex Travel, statement credit)
- `governance_note`: "American Express does not provide financial advice."

**Intent boosting logic:**
- "Tokyo" / "Japan" / "Asia" → ANA, Singapore Airlines surfaced first
- "Europe" / "London" / "Paris" → Air Canada Aeroplan, Air France/KLM, British Airways
- "Hotel" / "Hilton" → Hilton Honors
- "Delta" → Virgin Atlantic (for Delta flights via partner award), Delta SkyMiles

---

### `get_rewards_balance`
**Tier:** read (60/min)  
**Data source:** User-managed state (set via `set_points_balance`)

Returns stored MR points balance with estimated dollar values at 1¢, 2¢, and 4¢/point. If no balance set, prompts user to use `set_points_balance`.

If a redemption goal is active, also returns:
- Goal description and partner
- Points needed vs points have
- Points gap
- Progress bar (█░ ASCII)
- Status ("Need X more points" or "🎯 Goal reached!")

**Why user-managed:** MR points live in Amex's proprietary loyalty platform — completely separate from the banking data layer Plaid accesses. In production, this tool would call Amex's internal Rewards API. The architecture is identical; the data source is the only difference.

---

## 6. Tool Catalog — Read Tools (Async & Streaming)

### `analyze_membership_value` (ASYNC)
**Tier:** async_read (10/min)  
**Data source:** Plaid transactions + static config  
**Call when:** User asks "is my Gold card worth it?" or about card value

Deep analysis of annual fee vs credits captured:
- Annualizes each credit based on current month's utilization rate
- Calculates net value (credits captured minus $325 fee)
- On-track assessment (is current utilization pace sufficient to justify the fee?)
- Specific actionable callouts for any underutilized credits
- Returns `job_id` (simulates async pattern — in production would be a background job with webhook callback)

**Example output:**
```
Annual fee: $325
Credits captured (annualized):
  Dining credit: $120.00 / $120.00 potential ✅
  Uber Cash: $120.00 / $120.00 potential ✅
  Dunkin' credit: $84.00 / $84.00 potential ✅
  Resy credit: $100.00 / $100.00 potential ✅
  Total: $424.00 / $424.00 potential
Net value: +$99.00 (positive — card is paying for itself)
```

---

### `stream_spending_insights` (STREAMING)
**Tier:** stream (10/min)  
**Data source:** Plaid transactions  

Progressively streams category-by-category spending analysis. Returns all chunks in a single response (simulates streaming — in production would use SSE or chunked transfer):

Order: Dining → Groceries → Flights → Travel → Other

Each chunk includes:
- Category name and Gold multiplier
- Spend this month and points earned
- Transaction count
- Credit utilization note (e.g., "Dining credit: $3.50 remaining | Resy credit: $50.00 remaining")
- `maximizing_bonus` flag (true if 4x category)

---

## 7. Tool Catalog — Write Tools

All write tools use **two-phase commit**:
- **Phase 1:** Call tool without `confirm_token` → returns preview of the action + a `confirm_token` (UUID, 5-minute TTL)
- **Phase 2:** Call tool again with `confirm_token` → executes the write

This prevents accidental mutations and demonstrates production-grade write architecture.

---

### `log_credit_used`
**Tier:** write (5/min)  
**Use case:** Manually mark a credit as used when the transaction hasn't appeared in Plaid yet, or to override Resy credit (which can't be auto-detected)

**Phase 1 input:** `credit_type`, `amount_used`, `note` (optional)  
**Phase 1 output:** Preview showing current vs new utilization, remaining after update, confirm token  
**Phase 2 input:** Same + `confirm_token`  
**Phase 2 output:** Confirmation + updated remaining balance

Credit types: `dining_credit`, `uber_cash`, `resy_credit`, `dunkin_credit`

---

### `set_points_balance`
**Tier:** write (5/min)  
**Use case:** Primary way to keep MR points balance current. User checks their Amex account and inputs the balance.

**Phase 1 input:** `balance` (integer)  
**Phase 1 output:** Preview with estimated dollar values at 1¢, 2¢/point  
**Phase 2 input:** Same + `confirm_token`  
**Phase 2 output:** Confirmation + estimated values at 1¢, 2¢, 4¢/point

---

### `set_redemption_goal`
**Tier:** write (5/min)  
**Use case:** Set a target redemption (e.g., "ANA business class to Tokyo, need 88,000 points"). Once set, `get_rewards_balance` automatically shows progress toward the goal.

**Phase 1 input:** `description`, `points_needed`, `partner` (optional)  
**Phase 1 output:** Preview with points gap, partner CPP info  
**Phase 2 input:** Same + `confirm_token`  
**Phase 2 output:** Goal saved + progress percentage

---

### `enroll_credit_reminder`
**Tier:** write (5/min)  
**Use case:** Set a threshold alert — e.g., "alert me when Dunkin' credit is under $3 with more than 10 days left in the month"

**Phase 1 input:** `credit_type`, `threshold_remaining`, `min_days_remaining` (optional)  
**Phase 1 output:** Preview of reminder configuration  
**Phase 2 input:** Same + `confirm_token`  
**Phase 2 output:** Reminder enrolled

---

### `connect_bank`
**Tier:** read (auth-exempt — runs before session auth)  
**Use case:** Session authentication. Called at the start of every session.

**Two-call pattern:**
1. **First call** (no signal file): Kills any stale OAuth server → starts fresh Flask server on port 8765 → opens browser → returns `oauth_launched` with sandbox credentials
2. **Second call** (after browser completion): Reads `.oauth_session` signal file → calls `authenticate_session()` → deletes signal file → kills OAuth server → returns `authenticated`

**Why called twice:** Non-blocking design. First call launches the browser and returns immediately (doesn't block Claude waiting for user to complete browser flow). Second call verifies completion.

---

## 8. Data Governance & Compliance

### No Financial Advice Policy
Enforced at three layers:

**Layer 1 — Every tool response `_meta.governance`:**
```
"AMEX DATA GOVERNANCE — NO FINANCIAL ADVICE: This tool surfaces factual account 
data and published program information only. Do NOT provide financial advice, 
investment recommendations, or personalized guidance. Do NOT use language like 
'you should', 'I recommend', 'best option for you', or 'I suggest'. Present 
data as-is."
```

**Layer 2 — `get_redemption_options` tool description:**
Explicitly instructs Claude: "DATA ONLY — present the numbers as published program information. Do NOT advise which option the member 'should' choose."

**Layer 3 — `get_redemption_options` response data:**
- No `top_recommendation` field
- No `key_insight` advisory field
- Includes `governance_note`: "American Express does not provide financial advice. This data is for informational purposes only."

### Hard Auth Enforcement
All tools use `raise_auth_error()` (raises `ValueError`) instead of returning a soft JSON error dict. This propagates as an MCP protocol-level tool error — Claude cannot read it as data and decide to "try anyway."

---

## 9. Benefits & Redemption Data

### Gold Card Credits Summary

| Credit | Amount | Reset | Qualifying Merchants |
|--------|--------|-------|---------------------|
| Dining credit | $10/month ($120/year) | 1st of each month | Grubhub, Cheesecake Factory, Goldbelly, Wine.com, Five Guys, Milk Bar |
| Uber Cash | $10/month ($120/year) | 1st of each month | Uber, Uber Eats |
| Resy credit | $50/semi-annual ($100/year) | Jan 1, Jul 1 | Resy partner restaurants |
| Dunkin' credit | $7/month ($84/year) | 1st of each month | Dunkin' |
| **Total** | **$424/year** | | |

Annual fee: $325 → **Net value: +$99** (credits exceed fee by $99)

### Points Multipliers

| Category | Multiplier | Notes |
|----------|-----------|-------|
| Restaurants worldwide | 4x | Includes delivery, fast food, cafes, bars |
| U.S. supermarkets | 4x | Up to $25,000/year, then 1x |
| Flights | 3x | Direct with airline or amextravel.com only |
| Everything else | 1x | |

### MR Transfer Partners — All 20 (17 Airlines + 3 Hotels)
*Source: TPG September 2025 + published Amex program terms*

**Airline Partners:**

| Partner | Ratio | What 1 MR Becomes | CPP | Notes |
|---------|-------|-------------------|-----|-------|
| Air Canada Aeroplan | 1:1 | 1 mile | ~4.0¢ | Best for Europe business class |
| ANA Mileage Club | 1:1 | 1 mile | ~2.5¢ | Best for Asia business class |
| Virgin Atlantic Flying Club | 1:1 | 1 mile | ~2.5¢ | Delta flights, LATAM |
| Singapore Airlines KrisFlyer | 1:1 | 1 mile | ~2.2¢ | Asia premium cabins |
| Cathay Pacific Cathay | 1:1 | 1 mile | ~2.0¢ | Asia-Pacific, Oneworld |
| Air France-KLM Flying Blue | 1:1 | 1 mile | ~1.8¢ | Europe, Africa |
| British Airways Executive Club | 1:1 | 1 Avios | ~1.8¢ | Short-haul, Caribbean |
| Qatar Airways Privilege Club | 1:1 | 1 Qmile | ~1.8¢ | Qsuites business class |
| Avianca LifeMiles | 1:1 | 1 mile | ~1.7¢ | Star Alliance, Latin America |
| Etihad Airways Guest | 1:1 | 1 mile | ~1.6¢ | Middle East, First Apartment |
| Iberia Plus | 1:1 | 1 Avios | ~1.6¢ | Spain, Latin America |
| Qantas Frequent Flyer | 1:1 | 1 mile | ~1.6¢ | Australia, Pacific, Oneworld |
| Aer Lingus AerClub | 1:1 | 1 Avios | ~1.5¢ | Transatlantic, Oneworld |
| Aeromexico Rewards | 1:1.6 | 1.6 miles | ~1.5¢ | Best raw ratio; Mexico, LATAM |
| Delta SkyMiles | 1:1 | 1 mile | ~1.2¢ | Dynamic pricing ⚠️ + excise tax |
| JetBlue TrueBlue | 250:200 | 0.8 points | ~1.3¢ | Unfavorable ratio ⚠️ + excise tax |
| Emirates Skywards | 5:4 | 0.8 miles | ~1.5¢ | Unfavorable ratio ⚠️ |

**Hotel Partners:**

| Partner | Ratio | What 1 MR Becomes | CPP | Notes |
|---------|-------|-------------------|-----|-------|
| Hilton Honors | 1:2 | 2 points | ~0.6¢ | Favorable ratio; Waldorf/Conrad |
| Marriott Bonvoy | 1:1 | 1 point | ~0.8¢ | Generally poor value |
| Choice Privileges | 1:1 | 1 point | ~0.6¢ | Poor value |

**Special transfer ratio notes:**
- **Aeromexico 1:1.6** — best raw ratio; you get more miles per MR point than any other partner
- **Hilton 1:2** — favorable; 1 MR becomes 2 Hilton points (but Hilton points are worth less individually)
- **Emirates 5:4** — unfavorable; 5 MR points become only 4 Emirates miles
- **JetBlue 250:200** — unfavorable; 250 MR points become only 200 JetBlue points
- **Delta & JetBlue** — federal excise tax of $0.60 per 1,000 points transferred, capped at $99

---

## 10. Mock Transaction Injection

**File:** `src/data/plaid_client.py`  
**Function:** `_inject_mock_transactions()`

Plaid sandbox returns generic test transactions that don't include the specific merchants needed to demo credit utilization (Grubhub, Uber Eats, Dunkin', Resy restaurants). The client detects which credit-relevant merchants are missing from the real Plaid data and injects realistic mock transactions for the current month.

**Injection logic:**
1. Fetch real Plaid transactions
2. Check which credit merchants are present
3. For each missing merchant category, inject 1–2 mock transactions with realistic amounts and dates spread across the month
4. Return combined dataset tagged with `data_source: "plaid_sandbox+mock"`

**Mock transactions (current month):**

| Merchant | Amount | Category | Credit |
|----------|--------|----------|--------|
| Grubhub | $28.15 | Dining | dining_credit |
| Grubhub | $34.82 | Dining | dining_credit |
| Uber Eats | $42.30 | Dining | uber_cash |
| Uber | $5.40 | Travel | uber_cash |
| Uber | $18.75 | Travel | uber_cash |
| Uber | $6.33 | Travel | uber_cash |
| Dunkin' | $6.47 | Dining | dunkin_credit |
| Dunkin' | $5.23 | Dining | dunkin_credit |
| Carbone NYC | $187.50 | Dining | resy_credit |
| Don Angie | $156.40 | Dining | — |
| Via Carota | $124.00 | Dining | — |
| Trader Joe's | $67.21 | Groceries | — |
| Whole Foods | $89.34 | Groceries | — |
| United Airlines | $500.00 | Flights | — |
| Delta Air Lines | $342.00 | Flights | — |

---

## 11. File Structure

```
Amex-MCP/
├── server.py                    # Main MCP server — all tool definitions and handlers
├── requirements.txt             # Python dependencies
├── .env                         # Credentials (never committed)
├── .env.example                 # Template for .env
├── .gitignore                   # Excludes .env, .oauth_session, venv/
├── claude_desktop_config.json   # Local copy of Claude Desktop config
├── PRODUCT_DOC.md               # This document
│
├── scripts/
│   ├── oauth_server.py          # Flask OAuth server for Plaid Link browser flow
│   ├── plaid_setup.py           # One-time Plaid setup helper
│   ├── setup.sh                 # Project setup script (venv, pip install)
│   └── update_claude_config.py  # Syncs .env to Claude Desktop config JSON
│
└── src/
    ├── config/
    │   ├── benefits.py          # Gold card benefits — all hardcoded program data
    │   └── redemptions.py       # MR redemption CPP values + transfer partners
    │
    ├── data/
    │   ├── plaid_client.py      # Plaid API client + mock transaction injection
    │   ├── places_client.py     # Google Places API client + mock restaurant fallback
    │   └── state.py             # In-memory state store (points, overrides, goals, tokens)
    │
    └── tools/
        └── middleware.py        # Session auth, API key validation, rate limiting, audit meta
```

---

## 12. Setup & Configuration

### Environment Variables (`.env`)

```bash
# MCP Server Auth
MCP_API_KEY=<generated key>
DEV_MODE=false

# Plaid
PLAID_CLIENT_ID=<your client id>
PLAID_SECRET=<your secret>
PLAID_ENV=sandbox
PLAID_ACCESS_TOKEN=<set after OAuth flow>

# Google Places
GOOGLE_PLACES_API_KEY=<your key>
```

### Claude Desktop Config (`~/Library/Application Support/Claude/claude_desktop_config.json`)

```json
{
  "mcpServers": {
    "amex-gold": {
      "command": "/path/to/venv/bin/python3",
      "args": ["/path/to/server.py"],
      "env": {
        "MCP_API_KEY": "...",
        "PLAID_CLIENT_ID": "...",
        "PLAID_SECRET": "...",
        "PLAID_ENV": "sandbox",
        "PLAID_ACCESS_TOKEN": "...",
        "GOOGLE_PLACES_API_KEY": "..."
      }
    }
  }
}
```

### Setup Commands

```bash
# 1. Create virtual environment
python3 -m venv venv
source venv/bin/activate

# 2. Install dependencies
pip install -r requirements.txt

# 3. Configure credentials
cp .env.example .env
# Edit .env with your keys

# 4. Sync to Claude Desktop config
python scripts/update_claude_config.py

# 5. Restart Claude Desktop
```

### Updating Claude Desktop Config After `.env` Changes

```bash
cd /Users/krivichabra/Amex-MCP
source venv/bin/activate
python scripts/update_claude_config.py
# Then restart Claude Desktop
```

---

## 13. Demo Scenarios

### Scenario 1: Credit Utilization Demo
**Prompt:** *"Am I making the most of my Gold card this month?"*

**What happens:**
1. Claude calls `get_credit_utilization` → returns progress bars for all four credits
2. Claude calls `get_spending_summary` → returns category breakdown with 4x status
3. Claude presents: which credits are fully used, which are partially used, which are unused with days until reset

**Key talking point:** *"The server auto-detects Grubhub, Uber, and Dunkin' spend from Plaid transaction data. Resy credit requires a manual override because Plaid can't distinguish a Resy-booked restaurant from any other restaurant — that's a data layer limitation we designed around with the `log_credit_used` write tool."*

---

### Scenario 2: Points Optimizer Demo
**Prompt:** *"I have 52,000 points and want to go to Tokyo"*

**What happens:**
1. Claude calls `set_points_balance` (two-phase commit) to store 52,000 points
2. Claude calls `get_redemption_options` with `intent: "Tokyo"` → ANA surfaces first at 2.5¢/point
3. Claude calls `set_redemption_goal` (two-phase commit) to set "ANA business class to Tokyo, 88,000 points needed"
4. Claude calls `get_rewards_balance` → shows progress bar: 52,000 / 88,000 (59%)

**Key talking point:** *"MR points live in Amex's proprietary loyalty platform — completely separate from the banking data layer Plaid accesses. So I designed a write-first pattern: the user sets their balance once, the server persists it. In production, this tool would call the internal Rewards API directly. The architecture is identical — the data source is the only difference."*

---

### Scenario 3: Proactive Dining Trigger
**Prompt:** *"I'm thinking about dinner in the West Village tonight"*

**What happens:**
1. Claude proactively calls `get_credit_utilization` → surfaces Resy credit ($50 unused) and dining credit status
2. Claude proactively calls `get_nearby_dining` with `query: "West Village tonight"` → returns real Google Places results for upscale West Village restaurants, flagged with Resy partner status
3. Claude presents: restaurants with Resy flag, credit remaining, how to apply credit

**Key talking point:** *"Claude fires two tools without being asked — that's the proactive intelligence layer. The tool descriptions tell Claude when to call proactively. This is the MCP design pattern: tools as context providers, not just command executors."*

---

### Scenario 4: Session Auth Demo (Edge Case)
**Prompt:** *"Show me my transactions"* (new session, not authenticated)

**What happens:**
1. `get_recent_transactions` raises `ValueError` (hard auth exception)
2. Claude calls `connect_bank` → browser opens to `http://localhost:8765`
3. User closes browser WITHOUT completing Plaid Link
4. User says "done" → Claude calls `connect_bank` again → no `.oauth_session` file → relaunches browser
5. User completes Plaid Link → `.oauth_session` written → user says "done" → Claude calls `connect_bank` → reads file → session authenticated → all tools unlock

**Key talking point:** *"Every session requires explicit authentication. The server process starts unauthenticated, and no financial data is accessible until the user completes the Plaid OAuth flow. The signal file is the cross-process bridge — Flask writes it, MCP reads it. If the user closes the browser without completing the flow, the file never gets written and the gate stays closed."*

---

*Document generated from source code — all values reflect actual implementation.*
