"""
payment_logic.py
-----------------
All money-math and eligibility rules for the collections chatbot.

IMPORTANT DESIGN CHOICE:
This module is 100% deterministic (no LLM calls). In a debt-collection
context, the *numbers* the bot states must always be exactly correct.
The LLM is only ever used downstream to phrase a message describing
the result of these functions -- never to decide or compute the result.
"""

from dataclasses import dataclass, field
from datetime import date, timedelta
from typing import Optional


MIN_TODAY_PAYMENT = 50.0
MID_TIER_CEILING = 100.0 
MID_TIER_MONTHS = 12
HIGH_TIER_MONTHS = 9


@dataclass
class PlanResult:
    status: str  
    payment_today: float = 0.0
    remaining_balance: float = 0.0
    installments: int = 0
    installment_amount: float = 0.0
    last_installment_amount: float = 0.0  
    message_reason: Optional[str] = None


def evaluate_payment(due_amount: float, payment_today: float) -> PlanResult:
    if payment_today is None or payment_today < 0:
        return PlanResult(status="invalid", message_reason="Amount must be a positive number.")

    due_amount = round(due_amount, 2)
    payment_today = round(payment_today, 2)

    if payment_today >= due_amount:
        return PlanResult(
            status="paid_in_full",
            payment_today=due_amount,
            remaining_balance=0.0,
            installments=0,
            installment_amount=0.0,
            last_installment_amount=0.0,
        )

    if payment_today < MIN_TODAY_PAYMENT:
        return PlanResult(
            status="rejected_below_minimum",
            payment_today=payment_today,
            message_reason=f"We're unable to accept a today-payment below ${MIN_TODAY_PAYMENT:.2f}.",
        )

    months = MID_TIER_MONTHS if payment_today < MID_TIER_CEILING else HIGH_TIER_MONTHS
    remaining = round(due_amount - payment_today, 2)

    base_installment = int((remaining / months) * 100) // 1 / 100  # floor to cents
    base_installment = round(base_installment, 2)
    total_from_base = round(base_installment * (months - 1), 2)
    last_installment = round(remaining - total_from_base, 2)

    return PlanResult(
        status="plan_offered",
        payment_today=payment_today,
        remaining_balance=remaining,
        installments=months,
        installment_amount=base_installment,
        last_installment_amount=last_installment,
    )


def build_installment_schedule(plan: PlanResult, start_date: Optional[date] = None) -> list:
    if plan.status != "plan_offered":
        return []

    if start_date is None:
        start_date = date.today()

    schedule = []
    for i in range(1, plan.installments + 1):
        due = start_date + timedelta(days=30 * i)
        amount = plan.installment_amount if i < plan.installments else plan.last_installment_amount
        schedule.append({
            "installment_no": i,
            "due_date": due.isoformat(),
            "amount": round(amount, 2),
        })
    return schedule