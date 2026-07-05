# Healthcare Collections Chatbot

This is a Streamlit-based chatbot built for a healthcare collections scenario. It verifies a customer's identity, informs them about their outstanding balance, helps them choose a payment option, and provides a summary at the end of the conversation. I also added extra features like payment reminders, chat history, and human handoff.

---

# 1. Setup

## Prerequisites

- Python 3.9+
- A free Groq account (for LLM responses)

## Installation

```bash
git clone https://github.com/codewitharyash/healthcare_chatbot.git
cd healthcare_chatbot
python3 -m venv venv
source venv/bin/activate
pip install -r requirements.txt
```

## Get a Free Groq API Key

1. Sign up at https://console.groq.com.
2. Open **API Keys** and create a new key.
3. Copy the generated API key.
4. Paste it into the API Key field in the Streamlit sidebar when running the application.

> The chatbot also works without an API key. In that case, it uses predefined responses instead of LLM-generated responses.

## Run the Project

```bash
streamlit run app.py
```

The application will open at:

```
http://localhost:8501
```

---

# 2. Healthcare Journey

The chatbot follows a fixed flow. Business rules are handled using Python code, while the LLM is only used to make the responses sound more natural.

### Authentication

- Ask for customer's name.
- Ask for date of birth.
- Verify both details.
- After 3 failed attempts, transfer the conversation to a human representative.

### Debt Collection

- Display the outstanding balance (configurable from the sidebar).
- Ask how much the customer can pay today.

### Payment Plan

Based on the amount entered:

- Full payment → Conversation ends successfully.
- Less than **$50** → Ask for another amount (maximum 2 attempts).
- **$50 - $99.99** → Remaining balance is divided into 12 monthly installments.
- **$100 or more** → Remaining balance is divided into 9 monthly installments.

### Closing

- Customer accepts the plan → Payment plan is confirmed.
- Customer rejects the plan → Offer another amount or transfer to a human representative.

### Summary

After the conversation ends, the chatbot generates a downloadable JSON summary containing the conversation details, payment information, reminders, and handoff status.

---

# 3. Extra Features

### Payment Reminders

Once a payment plan is accepted, reminder dates are generated automatically. A **Send Next Reminder** button simulates sending SMS/email reminders, and all reminders are included in the final summary.

### Human Handoff

The customer can request a human representative at any time by typing messages like **"talk to a human"** or **"I want an agent"**. The chatbot also transfers the conversation automatically after repeated authentication failures or repeated invalid payment amounts.

### Automatic Chat Logging

Every completed conversation is automatically saved on the server. Saved chat sessions appear in the sidebar and can be viewed later. This helps with testing, debugging, and keeping a record of previous conversations.

---

# 4. Sample Conversations

Example conversations are available in:

```
sample_conversations.md
```

These include:

- Full payment
- 9-month payment plan
- 12-month payment plan
- Payment below minimum amount
- Human handoff
- Plan rejection

---

# 5. Project Structure

```
healthcare_chatbot/
│
├── app.py
├── payment_logic.py
├── llm_utils.py
├── storage.py
├── requirements.txt
├── README.md
└── sample_conversations.md
```

---

# 6. Limitations

- Amounts written in words (for example, "one hundred dollars") are not supported.
- Payment reminders are simulated and are not connected to a real SMS or email service.
- Date of birth must match the stored customer information.

---

# 7. Note

This project was developed as part of a technical assignment.

I used rule-based logic for authentication, payment calculations, and installment plans to keep the results accurate. The LLM is only used to make the conversation sound more natural. I also added payment reminders, automatic chat logging, and human handoff support to make the chatbot closer to a real-world healthcare collections workflow.
