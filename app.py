import json
import uuid
from datetime import date, datetime

import streamlit as st

from payment_logic import evaluate_payment, build_installment_schedule
from llm_utils import (
    call_llm, extract_amount, extract_yes_no, extract_date,
    wants_human, names_match, wants_alternative_amount, explicitly_declines,
    DEFAULT_MODEL,
)
from storage import save_session, load_session, list_sessions, CHAT_LOG_DIR

st.set_page_config(page_title="Healthcare Collections Assistant", page_icon="🏥", layout="centered")

MAX_AUTH_ATTEMPTS = 3
MAX_LOW_OFFER_ATTEMPTS = 2


def init_state(name: str, dob: date, due_amount: float, api_key: str, model: str):
    st.session_state.session_started = True
    st.session_state.session_id = uuid.uuid4().hex[:12]
    st.session_state.stage = "await_name"
    st.session_state.messages = []
    st.session_state.profile = {"name": name, "dob": dob, "due_amount": float(due_amount)}
    st.session_state.api_key = api_key
    st.session_state.model = model
    st.session_state.auth_attempts = 0
    st.session_state.low_offer_attempts = 0
    st.session_state.authenticated = False
    st.session_state.entered_name = None
    st.session_state.payment_today = None
    st.session_state.plan = None
    st.session_state.schedule = []
    st.session_state.rejected_once = False
    st.session_state.transferred_to_human = False
    st.session_state.transfer_reason = None
    st.session_state.decision = None  # "accepted" / "rejected" / None
    st.session_state.ended = False
    st.session_state.reminders_sent = []
    st.session_state.started_at = datetime.now().isoformat(timespec="seconds")

    bot_say(
        "Greet the patient briefly as Alex from the billing office. "
        "For identity verification, ask them to provide their full name."
    )


def persist_session():
    """Writes the current session's full state to disk as JSON. Called after
    every turn so the server-side copy is always up to date, not just at
    the end of the conversation."""
    if st.session_state.get("session_started"):
        save_session(st.session_state.session_id, build_summary())


def bot_say(instruction: str):
    text = call_llm(st.session_state.api_key, instruction, model=st.session_state.model)
    st.session_state.messages.append({"role": "assistant", "content": text})
    persist_session()


def user_said(text: str):
    st.session_state.messages.append({"role": "user", "content": text})


def transfer_to_human(reason: str):
    st.session_state.transferred_to_human = True
    st.session_state.transfer_reason = reason
    st.session_state.stage = "ended"
    st.session_state.ended = True
    bot_say(
        f"Let the patient know you are transferring them to a human billing "
        f"representative now because: {reason}. Reassure them a representative "
        f"will follow up shortly, and thank them for their time."
    )


def handle_user_input(text: str):
    user_said(text)
    profile = st.session_state.profile
    stage = st.session_state.stage

    if stage != "ended" and wants_human(text):
        transfer_to_human("the customer asked to speak with a human representative")
        return

    if stage == "await_name":
        if names_match(text, profile["name"]):
            st.session_state.entered_name = text.strip()
            st.session_state.stage = "await_dob"
            bot_say(
                "Thank the patient for their name. Now ask them to confirm their "
                "date of birth for verification (any common date format is fine)."
            )
        else:
            st.session_state.auth_attempts += 1
            if st.session_state.auth_attempts >= MAX_AUTH_ATTEMPTS:
                transfer_to_human("identity could not be verified (name mismatch after 3 attempts)")
            else:
                bot_say(
                    "The name provided did not match our records. Politely ask the "
                    "patient to re-enter their full legal name exactly as on file."
                )

    elif stage == "await_dob":
        entered_dob = extract_date(text)
        if entered_dob and entered_dob == profile["dob"]:
            st.session_state.authenticated = True
            st.session_state.stage = "await_amount"
            due = profile["due_amount"]
            bot_say(
                f"The patient is now verified. In one message: (1) let them know "
                f"you're reaching out about an outstanding medical balance of "
                f"exactly ${due:.2f}, and (2) ask whether they are able to pay "
                f"this amount today, and if not, how much they can put toward it today."
            )
        else:
            st.session_state.auth_attempts += 1
            if st.session_state.auth_attempts >= MAX_AUTH_ATTEMPTS:
                transfer_to_human("identity could not be verified (date of birth mismatch after 3 attempts)")
            else:
                bot_say(
                    "The date of birth did not match our records. Politely ask the "
                    "patient to re-enter it, for example as MM/DD/YYYY."
                )

    elif stage == "await_amount":
        amount = extract_amount(text)
        yn = extract_yes_no(text)
        due = profile["due_amount"]

        if amount is None and yn == "no":
            amount = 0.0
        if amount is None and yn == "yes":
            amount = due

        if amount is None:
            bot_say(
                "You couldn't understand a dollar amount in that reply. Ask the "
                "patient to state the exact dollar amount they can pay today, "
                "e.g. '$75'."
            )
            return

        plan = evaluate_payment(due, amount)
        st.session_state.payment_today = amount

        if plan.status == "invalid":
            bot_say("Ask the patient to provide a valid positive dollar amount.")
            return

        if plan.status == "rejected_below_minimum":
            st.session_state.low_offer_attempts += 1
            if st.session_state.low_offer_attempts >= MAX_LOW_OFFER_ATTEMPTS:
                transfer_to_human(
                    "the customer could not meet the $50 minimum today-payment "
                    "after multiple attempts"
                )
            else:
                bot_say(
                    f"The offered amount of ${amount:.2f} is below the $50.00 "
                    f"minimum we can accept today. Politely explain that the minimum "
                    f"today-payment we can accept is $50.00, and ask if they're able "
                    f"to offer at least that much today."
                )
            return

        st.session_state.plan = plan

        if plan.status == "paid_in_full":
            st.session_state.stage = "await_decision"
            bot_say(
                f"Confirm that a payment of ${plan.payment_today:.2f} today would "
                f"settle the balance in full, with no remaining balance and no "
                f"installments. Ask the patient to confirm they'd like to proceed "
                f"with this (yes/no)."
            )
            return

        if plan.status == "plan_offered":
            st.session_state.stage = "await_decision"
            bot_say(
                f"Present this payment plan clearly: a payment of "
                f"${plan.payment_today:.2f} today, then the remaining "
                f"${plan.remaining_balance:.2f} split into {plan.installments} "
                f"monthly installments of ${plan.installment_amount:.2f} each "
                f"(final installment ${plan.last_installment_amount:.2f} to account "
                f"for rounding). Ask the patient if they accept this plan (yes/no)."
            )
            return

    elif stage == "await_decision":
        yn = extract_yes_no(text)
        plan = st.session_state.plan

        if yn == "yes":
            st.session_state.decision = "accepted"
            st.session_state.stage = "ended"
            st.session_state.ended = True
            if plan.status == "plan_offered":
                st.session_state.schedule = build_installment_schedule(plan)
                bot_say(
                    "Thank the patient warmly for agreeing to the payment plan. "
                    "Let them know the first payment is processed today and they "
                    "will receive reminders before each upcoming installment. "
                    "Close the conversation politely."
                )
            else:
                bot_say(
                    "Thank the patient warmly for settling their balance in full "
                    "today. Confirm there is nothing further owed and close the "
                    "conversation politely."
                )
        elif yn == "no":
            st.session_state.rejected_once = True
            st.session_state.stage = "await_reconsider"
            bot_say(
                "The patient declined the offered terms. Ask, politely and "
                "without pressure, whether they'd like to propose a different "
                "today-payment amount, or would prefer to speak with a human "
                "billing representative instead."
            )
        else:
            amount = extract_amount(text)
            if amount is not None:
                handle_user_input_reprocess_amount(amount)
            else:
                bot_say("Ask the patient to clarify with a simple yes or no on the proposed plan.")

    elif stage == "await_reconsider":
        amount = extract_amount(text)
        if amount is not None:
            handle_user_input_reprocess_amount(amount)
        elif wants_alternative_amount(text):
            bot_say(
                "The patient wants to propose a different amount but hasn't "
                "stated a number yet. Ask them to state the exact dollar "
                "amount they'd like to offer today."
            )
        elif explicitly_declines(text):
            st.session_state.decision = "rejected"
            st.session_state.stage = "ended"
            st.session_state.ended = True
            bot_say(
                "The patient does not want to propose a new amount or speak "
                "with a representative. Politely close the conversation, "
                "letting them know the account will remain outstanding and "
                "that a representative may follow up, and thank them for "
                "their time."
            )
        else:
            bot_say(
                "Ask the patient to clarify: either state a specific dollar "
                "amount they'd like to offer today, or say they'd like to "
                "speak with a human representative."
            )

    elif stage == "ended":
        bot_say(
            "The conversation has already ended. Politely let the patient know "
            "this session is closed and, if they need anything further, they "
            "should start a new session or wait for the human representative."
        )


def handle_user_input_reprocess_amount(amount: float):
    due = st.session_state.profile["due_amount"]
    plan = evaluate_payment(due, amount)
    st.session_state.payment_today = amount

    if plan.status == "rejected_below_minimum":
        st.session_state.low_offer_attempts += 1
        if st.session_state.low_offer_attempts >= MAX_LOW_OFFER_ATTEMPTS:
            transfer_to_human("the customer could not meet the $50 minimum today-payment")
        else:
            bot_say(
                f"The new offered amount of ${amount:.2f} is still below the "
                f"$50.00 minimum. Ask if they can offer at least $50.00 today."
            )
        return

    st.session_state.plan = plan
    st.session_state.stage = "await_decision"
    st.session_state.rejected_once = False

    if plan.status == "paid_in_full":
        bot_say(
            f"Confirm a payment of ${plan.payment_today:.2f} today would settle "
            f"the balance in full. Ask the patient to confirm (yes/no)."
        )
    else:
        bot_say(
            f"Present the updated plan: ${plan.payment_today:.2f} today, then "
            f"${plan.remaining_balance:.2f} split into {plan.installments} monthly "
            f"installments of ${plan.installment_amount:.2f} (final installment "
            f"${plan.last_installment_amount:.2f}). Ask if they accept (yes/no)."
        )



def build_summary() -> dict:
    profile = st.session_state.profile
    plan = st.session_state.plan
    plan_dict = None
    if plan is not None:
        plan_dict = {
            "status": plan.status,
            "payment_today": plan.payment_today,
            "remaining_balance": plan.remaining_balance,
            "installments": plan.installments,
            "installment_amount": plan.installment_amount,
            "last_installment_amount": plan.last_installment_amount,
        }

    return {
        "session_id": st.session_state.session_id,
        "session_started_at": st.session_state.started_at,
        "session_ended_at": datetime.now().isoformat(timespec="seconds"),
        "customer_name_on_file": profile["name"],
        "authenticated": st.session_state.authenticated,
        "auth_attempts": st.session_state.auth_attempts,
        "due_amount": profile["due_amount"],
        "payment_today": st.session_state.payment_today,
        "plan": plan_dict,
        "installment_schedule": st.session_state.schedule,
        "decision": st.session_state.decision,
        "transferred_to_human": st.session_state.transferred_to_human,
        "transfer_reason": st.session_state.transfer_reason,
        "reminders_sent": st.session_state.reminders_sent,
        "conversation_transcript": st.session_state.messages,
    }


st.sidebar.title("⚙️ Session Configuration")
st.sidebar.caption("Set these before starting a chat session.")

cfg_name = st.sidebar.text_input("Customer name (on file)", value="Jane Doe")
cfg_dob = st.sidebar.date_input("Date of birth (on file)", value=date(1990, 5, 14),
                                 min_value=date(1900, 1, 1), max_value=date.today())
cfg_due = st.sidebar.number_input("Outstanding due amount ($)", min_value=0.0, value=250.0, step=10.0)

st.sidebar.divider()
st.sidebar.subheader("LLM Provider (Groq)")
cfg_key = st.sidebar.text_input(
    "Groq API key", type="password",
    help="Get a free key at https://console.groq.com/keys. Leave blank to run in "
         "template-only mode (business logic still fully works, messages are plainer).",
)
cfg_model = st.sidebar.selectbox(
    "Model",
    options=[DEFAULT_MODEL, "openai/gpt-oss-20b", "llama-3.3-70b-versatile", "openai/gpt-oss-120b"],
    index=0,
)

if st.sidebar.button("🔄 Start / Restart Session", type="primary", use_container_width=True):
    init_state(cfg_name, cfg_dob, cfg_due, cfg_key, cfg_model)

st.sidebar.divider()

with st.sidebar.expander(f"🗂️ Saved sessions (server: `{CHAT_LOG_DIR}/`)"):
    saved = list_sessions()
    if not saved:
        st.caption("No sessions saved yet — one file is written per session, "
                    "updated after every turn.")
    else:
        st.caption(f"{len(saved)} session file(s) on this server.")
        options = [s["session_id"] for s in saved]
        current = st.session_state.get("session_id")
        default_idx = options.index(current) if current in options else 0
        chosen = st.selectbox("View a saved session", options, index=default_idx,
                               key="past_session_picker")
        if st.button("Load", use_container_width=True, key="load_past_session_btn"):
            st.session_state["_viewing_saved"] = load_session(chosen)
        if st.session_state.get("_viewing_saved"):
            st.json(st.session_state["_viewing_saved"])

st.sidebar.divider()

if st.session_state.get("session_started") and not st.session_state.get("ended", True):
    if st.sidebar.button("🧑‍💼 Request Human Representative", use_container_width=True):
        transfer_to_human("the customer clicked 'Request Human Representative'")

if st.session_state.get("schedule"):
    st.sidebar.subheader("📅 Reminder Schedule")
    for item in st.session_state.schedule:
        st.sidebar.text(f"#{item['installment_no']}: {item['due_date']} — ${item['amount']:.2f}")
    if st.sidebar.button("🔔 Send Next Reminder (simulate)", use_container_width=True):
        already_sent = len(st.session_state.reminders_sent)
        if already_sent < len(st.session_state.schedule):
            item = st.session_state.schedule[already_sent]
            reminder_text = (
                f"[Simulated SMS/Email to {st.session_state.profile['name']}] "
                f"Reminder: your installment #{item['installment_no']} of "
                f"${item['amount']:.2f} is due on {item['due_date']}."
            )
            st.session_state.reminders_sent.append({
                "sent_at": datetime.now().isoformat(timespec="seconds"),
                "installment_no": item["installment_no"],
                "content": reminder_text,
            })
            persist_session()
            st.sidebar.success("Reminder sent (simulated).")
        else:
            st.sidebar.info("All reminders already sent.")

st.title("🏥 Healthcare Collections Assistant")

if not st.session_state.get("session_started"):
    st.info(
        "Configure the customer name, date of birth, and due amount in the "
        "sidebar, then click **Start / Restart Session** to begin."
    )
    st.stop()

for msg in st.session_state.messages:
    with st.chat_message(msg["role"]):
        st.write(msg["content"].replace("$", "\\$"))

if not st.session_state.ended:
    user_text = st.chat_input("Type your reply...")
    if user_text:
        handle_user_input(user_text)
        st.rerun()
else:
    st.success("✅ Session ended. Structured summary below.")
    summary = build_summary()
    st.json(summary)
    st.download_button(
        "⬇️ Download summary as JSON",
        data=json.dumps(summary, indent=2, default=str),
        file_name="chat_summary.json",
        mime="application/json",
        use_container_width=True,
    )