# 🏥 Healthcare Collections Chatbot

A locally-runnable Streamlit chat app that simulates a healthcare collections
assistant: it authenticates a patient, discusses an outstanding balance,
negotiates a payment plan under fixed business rules, and closes the
conversation with a structured summary — plus payment reminders and
handoff to a human representative.

---

## 1. Setup

### Prerequisites

- Python 3.9+
- A free [Groq](https://console.groq.com) account (for the LLM)

### Install

```bash
git clone https://github.com/codewitharyash/healthcare_chatbot.git
cd healthcare-collections-bot
python3 -m venv venv
source venv/bin/activate
pip install -r requirements.txt
```

### Get a free Groq API key

1. Go to https://console.groq.com and sign up (free, no credit card required).
2. Click **API Keys** in the left sidebar → **Create API Key**.
3. Copy the key (starts with `gsk_...`).
4. You'll paste this into the app's sidebar when you run it (see below) —
   no `.env` file is required, though you can optionally set it as an
   environment variable and modify the sidebar default if you prefer.

Groq's free tier is generous and very low-latency, which is why it's used
here. The default model is `llama-3.1-8b-instant`. If Groq deprecates that
model (their docs list a shutdown date of **Aug 16, 2026**), switch the
model dropdown in the sidebar to `openai/gpt-oss-20b`, the documented
replacement — no code changes needed.

### Run

```bash
streamlit run app.py
```

This opens the app at `http://localhost:8501`.

> **Note:** The app also works with no API key at all — it falls back to
> plain templated messages instead of LLM-phrased ones, so the full
> business logic (auth, plan rules, reminders, human handoff) can still be
> graded/tested without a key.

---

## 2. The Healthcare Journey Implemented

The conversation is a deterministic state machine (`app.py`). The LLM is
used **only** to phrase each bot message naturally — every dollar amount,
date, and decision is computed by rule-based code (`payment_logic.py`,
`llm_utils.py`), so the numbers the bot states are always exact and
auditable. This separation matters in a billing context: an LLM should
never be the one deciding or inventing a dollar figure.

**Stages:**

1. **Authentication** — asks for full name, then date of birth, and checks
   both against the configured customer profile (fuzzy name match to
   tolerate minor typos). 3 failed attempts → automatic handoff to a human
   representative.
2. **Debt Collection Context** — once verified, the bot states the exact
   outstanding balance (configurable per session in the sidebar) and asks
   what the customer can pay today.
3. **Payment Plan** — the customer's stated amount is parsed and run
   through fixed rules:
   - Pays full amount → paid in full, no installments.
   - Pays **less than $50** → rejected; bot explains the $50 minimum and
     asks for a new amount (2 failed attempts → human handoff).
   - Pays **$50–$99.99** → remainder split into **12** monthly installments.
   - Pays **$100 or more** (but less than the full due) → remainder split
     into **9** monthly installments.
   - Installment rounding is handled so the last installment absorbs any
     remainder — the schedule always sums exactly to the due amount.
4. **Closing** — the customer accepts or rejects the offered plan:
   - **Accept** → plan is finalized, a reminder schedule is generated, and
     the chat closes with a thank-you.
   - **Reject** → customer is asked whether to propose a different amount
     or talk to a human; a second rejection closes the chat as
     "unresolved."
5. **Structured summary** — once the chat ends (any path), a JSON summary
   is displayed and downloadable, containing the full transcript, plan
   details (if any), authentication info, human-handoff info, and the
   reminder log.

**Extra features added beyond the base spec:**

- **Payment reminders** — once a plan is accepted, a reminder schedule
  (one entry per installment, 30 days apart) appears in the sidebar. A
  "Send Next Reminder (simulate)" button demonstrates dispatching a
  reminder (shown as a simulated SMS/email); all sent reminders are logged
  into the final JSON summary. This is built as a clean simulation layer
  so it can be swapped for a real Twilio/SMTP integration without changing
  the scheduling logic.
- **Transfer to a human representative** — the customer can say things
  like "talk to a human" / "I want an agent" at _any_ point in the
  conversation, or click the sidebar button, and the bot immediately hands
  off and closes the session with a clear reason logged in the summary.
  This also happens automatically after repeated failed authentication or
  repeated inability to meet the $50 minimum.

---

## 3. Sample Test Conversations

See [`sample_conversations.md`](sample_conversations.md) for full example
transcripts covering: happy path (12-month plan), happy path (9-month
plan), pay-in-full, below-minimum rejection then human handoff, plan
rejection, and mid-conversation human handoff.

---

## 4. Project Structure

```
healthcare-collections-bot/
├── app.py              # Streamlit UI + conversation state machine
├── payment_logic.py     # Deterministic payment-plan business rules
├── llm_utils.py          # Rule-based parsers + Groq LLM wrapper
├── requirements.txt
├── README.md
└── sample_conversations.md
```

## 5. Design Notes / Limitations

- Amount parsing uses a regex for the first number in the customer's
  reply; it won't understand amounts spelled out in words (e.g. "one
  hundred dollars"). This is called out here rather than silently
  hidden.
- Reminders are simulated in-app rather than sent via a real SMS/email
  provider, since no such credentials are in scope for this assignment.
- Date-of-birth matching requires an exact date match; a few common
  formats (MM/DD/YYYY, DD/MM/YYYY, YYYY-MM-DD, "May 14, 1990", etc.) are
  accepted.
