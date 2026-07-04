import os
import re
import difflib
from datetime import datetime
from typing import Optional

import requests

GROQ_CHAT_URL = "https://api.groq.com/openai/v1/chat/completions"
DEFAULT_MODEL = "llama-3.1-8b-instant"  # fast + free tier; see README for fallback model

SYSTEM_PERSONA = (
    "You are Yash, a calm, empathetic, professional healthcare billing assistant "
    "working for a medical provider's collections team. You are speaking with a "
    "patient about an outstanding medical balance. Rules you must always follow: "
    "1) Be concise (2-4 sentences max). 2) Be respectful and non-threatening - this "
    "is a healthcare setting, not aggressive debt collection. 3) Never invent any "
    "dollar amount, date, or number - only use the exact numbers given to you in the "
    "task instructions. 4) Do not repeat disclaimers or introduce yourself more than once. "
    "5) Never give medical advice."
)



def extract_amount(text: str) -> Optional[float]:
    if not text:
        return None
    cleaned = text.replace(",", "")
    match = re.search(r"(\d+(\.\d{1,2})?)", cleaned)
    if not match:
        return None
    try:
        return float(match.group(1))
    except ValueError:
        return None


YES_PATTERNS = [r"\byes\b", r"\byeah\b", r"\byep\b", r"\bsure\b", r"\bok(ay)?\b",
                r"\bagreed?\b", r"\baccept(ed)?\b", r"sounds good", r"that works",
                r"\bfine\b", r"\bdeal\b"]
NO_PATTERNS = [r"\bno\b", r"\bnope\b", r"\bnah\b", r"\bcannot\b", r"can'?t\b",
               r"\breject(ed)?\b", r"\bdisagree\b", r"not ok(ay)?\b", r"won'?t\b"]


def extract_yes_no(text: str) -> Optional[str]:
    if not text:
        return None
    t = text.strip().lower()
    if t == "y":
        return "yes"
    if t == "n":
        return "no"
    for pattern in YES_PATTERNS:
        if re.search(pattern, t):
            return "yes"
    for pattern in NO_PATTERNS:
        if re.search(pattern, t):
            return "no"
    return None


ALTERNATIVE_AMOUNT_PATTERNS = [r"\balternative\b", r"\bdifferent amount\b", r"\bpropose\b",
                                r"\btry again\b", r"\breconsider\b", r"\bnew amount\b",
                                r"\bdiscuss\b", r"\bother option\b", r"\banother offer\b"]
DECLINE_PATTERNS = [r"\bno\b", r"\bneither\b", r"\bnone\b", r"\bnothing\b",
                     r"not interested", r"don'?t want", r"\bstop\b", r"\bend\b(?!point)"]


def wants_alternative_amount(text: str) -> bool:
    if not text:
        return False
    t = text.lower()
    return any(re.search(p, t) for p in ALTERNATIVE_AMOUNT_PATTERNS)


def explicitly_declines(text: str) -> bool:
    if not text:
        return False
    t = text.lower()
    return any(re.search(p, t) for p in DECLINE_PATTERNS)


HUMAN_KEYWORDS = ["human", "agent", "representative", "rep", "person", "someone else",
                   "real person", "manager", "supervisor", "speak to someone"]


def wants_human(text: str) -> bool:
    if not text:
        return False
    t = text.lower()
    return any(k in t for k in HUMAN_KEYWORDS)


DATE_FORMATS = ["%Y-%m-%d", "%Y/%m/%d", "%m/%d/%Y", "%d/%m/%Y", "%B %d, %Y", "%b %d, %Y",
                 "%m-%d-%Y", "%d-%m-%Y", "%m/%d/%y"]


def extract_date(text: str):
    if not text:
        return None
    t = text.strip()
    for fmt in DATE_FORMATS:
        try:
            return datetime.strptime(t, fmt).date()
        except ValueError:
            continue
    match = re.search(r"\d{1,4}[/-]\d{1,2}[/-]\d{1,4}", t)
    if match:
        for fmt in ["%m/%d/%Y", "%d/%m/%Y", "%Y-%m-%d", "%Y/%m/%d", "%m/%d/%y"]:
            try:
                return datetime.strptime(match.group(0), fmt).date()
            except ValueError:
                continue
    return None


def names_match(entered: str, on_file: str, threshold: float = 0.82) -> bool:
    if not entered or not on_file:
        return False
    a = entered.strip().lower()
    b = on_file.strip().lower()
    ratio = difflib.SequenceMatcher(None, a, b).ratio()
    return ratio >= threshold

def call_llm(api_key: str, instruction: str, model: str = DEFAULT_MODEL,
             temperature: float = 0.4, max_tokens: int = 180) -> str:
    if not api_key:
        return instruction  

    try:
        resp = requests.post(
            GROQ_CHAT_URL,
            headers={
                "Authorization": f"Bearer {api_key}",
                "Content-Type": "application/json",
            },
            json={
                "model": model,
                "temperature": temperature,
                "max_tokens": max_tokens,
                "messages": [
                    {"role": "system", "content": SYSTEM_PERSONA},
                    {"role": "user", "content": instruction},
                ],
            },
            timeout=15,
        )
        resp.raise_for_status()
        data = resp.json()
        return data["choices"][0]["message"]["content"].strip()
    except Exception:
        return instruction