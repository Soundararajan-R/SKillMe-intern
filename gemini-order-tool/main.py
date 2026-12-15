"""Run a Gemini support-ticket triage agent with local fictional-data tools."""

import json
import logging
import os
from pathlib import Path

from dotenv import load_dotenv
from google import genai
from google.genai._interactions_errors import APIError as InteractionsAPIError


ENV_FILE = Path(__file__).with_name(".env")
if ENV_FILE.is_file():
    load_dotenv(ENV_FILE)

MODEL = os.getenv("GEMINI_MODEL", "gemini-3.6-flash")
TICKETS_FILE = Path(__file__).with_name("tickets.json")
MAX_TOOL_ROUNDS = 5
LOGGER = logging.getLogger(__name__)
SYSTEM_PROMPT = """You are a support-ticket triage assistant. For each ticket:
1. Read the subject, body, customer email, and any order ID.
2. Always call classify_ticket_category on the ticket text.
3. Use lookup_order_status when order fulfillment context is useful. Use
   check_refund_eligibility whenever the customer asks for a refund or money
   back. Use lookup_customer only if customer details are needed to answer.
4. Draft a concise, empathetic reply grounded only in the ticket and tool
   results. Never promise a refund; report eligibility as a review/status, not
   as an issued refund.
5. Return only a JSON object with exactly these string fields:
   {"category":"billing|shipping|bug|other","reply":"short reply"}.

Choose shipping for missing, late, lost, or otherwise problematic deliveries,
even when the customer requests a refund because of the delivery problem.
Use billing for payment, charge, invoice, or refund issues that are not
primarily delivery problems. Use bug for software errors and other for requests
that do not fit those categories."""

ORDERS = {
    "A123": {
        "status": "shipped",
        "estimated_delivery": "2026-12-15",
        "carrier": "Northstar Parcel",
        "customer_email": "alex.morgan@example.test",
    },
    "B204": {
        "status": "processing",
        "estimated_delivery": "2026-12-19",
        "carrier": "Not assigned yet",
        "customer_email": "jamie.chen@example.test",
    },
    "C317": {
        "status": "delivered",
        "estimated_delivery": "2026-12-10",
        "carrier": "Bluebird Express",
        "customer_email": "riley.patel@example.test",
    },
    "D408": {
        "status": "delayed",
        "estimated_delivery": "2026-12-18",
        "carrier": "Northstar Parcel",
        "customer_email": "taylor.brooks@example.test",
    },
    "E512": {
        "status": "out_for_delivery",
        "estimated_delivery": "2026-12-12",
        "carrier": "CitySprint",
        "customer_email": "casey.nguyen@example.test",
    },
    "F629": {
        "status": "cancelled",
        "estimated_delivery": "Not applicable",
        "carrier": "Not applicable",
        "customer_email": "morgan.ellis@example.test",
    },
}

CUSTOMERS = {
    "alex.morgan@example.test": {
        "name": "Alex Morgan",
        "membership_tier": "Gold",
        "account_status": "active",
    },
    "jamie.chen@example.test": {
        "name": "Jamie Chen",
        "membership_tier": "Silver",
        "account_status": "active",
    },
    "riley.patel@example.test": {
        "name": "Riley Patel",
        "membership_tier": "Platinum",
        "account_status": "active",
    },
    "taylor.brooks@example.test": {
        "name": "Taylor Brooks",
        "membership_tier": "Gold",
        "account_status": "active",
    },
    "casey.nguyen@example.test": {
        "name": "Casey Nguyen",
        "membership_tier": "Silver",
        "account_status": "active",
    },
    "morgan.ellis@example.test": {
        "name": "Morgan Ellis",
        "membership_tier": "Bronze",
        "account_status": "active",
    },
}

REFUND_ELIGIBILITY = {
    "A123": (False, "The order has shipped; a refund is not currently eligible."),
    "B204": (True, "The order is still processing and is eligible for a refund review."),
    "C317": (False, "The order was delivered; a refund is not currently eligible."),
    "D408": (True, "The delayed order is eligible for a refund review."),
    "E512": (False, "The order is out for delivery and is not currently eligible."),
    "F629": (True, "The cancelled order is eligible for a refund review."),
}


def lookup_order_status(order_id: str) -> dict:
    """Return a fake order record, including a useful result for unknown IDs."""
    normalized_id = order_id.strip().upper()
    if not normalized_id:
        return {"order_id": "", "status": "invalid_order_id"}

    order = ORDERS.get(normalized_id)
    if order is None:
        return {"order_id": normalized_id, "status": "not_found"}

    return {"order_id": normalized_id, **order}


def lookup_customer(email: str) -> dict:
    """Return a fictional customer record or a useful not-found status."""
    normalized_email = email.strip().casefold()
    if not normalized_email:
        return {"email": "", "status": "invalid_email"}

    customer = CUSTOMERS.get(normalized_email)
    if customer is None:
        return {"email": normalized_email, "status": "not_found"}

    return {"email": normalized_email, **customer}


def classify_ticket_category(text: str) -> str:
    """Classify ticket text using simple keywords and delivery-first precedence."""
    normalized_text = text.casefold()
    bug_keywords = ("bug", "crash", "error", "broken", "not working", "freezes", "glitch")
    shipping_keywords = (
        "shipment", "shipping", "delivery", "delivered", "package", "parcel",
        "tracking", "late", "lost", "missing", "carrier", "out for delivery",
    )
    billing_keywords = (
        "billing", "bill", "charged", "charge", "payment", "invoice", "refund",
        "refunded", "price", "subscription", "money back",
    )

    if any(keyword in normalized_text for keyword in bug_keywords):
        return "bug"
    if any(keyword in normalized_text for keyword in shipping_keywords):
        return "shipping"
    if any(keyword in normalized_text for keyword in billing_keywords):
        return "billing"
    return "other"


def check_refund_eligibility(order_id: str) -> dict:
    """Return fictional refund eligibility for a known order ID."""
    normalized_id = order_id.strip().upper()
    if not normalized_id:
        return {"order_id": "", "status": "invalid_order_id", "eligible": False}

    eligibility = REFUND_ELIGIBILITY.get(normalized_id)
    if eligibility is None:
        return {"order_id": normalized_id, "status": "not_found", "eligible": False}

    eligible, reason = eligibility
    return {
        "order_id": normalized_id,
        "status": "found",
        "eligible": eligible,
        "reason": reason,
    }


ORDER_STATUS_TOOL = {
    "type": "function",
    "name": "lookup_order_status",
    "description": "Look up the current status and delivery details for an order ID.",
    "parameters": {
        "type": "object",
        "properties": {
            "order_id": {
                "type": "string",
                "description": "The customer's order ID, for example A123.",
            }
        },
        "required": ["order_id"],
    },
}

CUSTOMER_TOOL = {
    "type": "function",
    "name": "lookup_customer",
    "description": "Look up a customer's name and membership details by email address.",
    "parameters": {
        "type": "object",
        "properties": {
            "email": {
                "type": "string",
                "description": "The customer's email address returned by the order lookup.",
            }
        },
        "required": ["email"],
    },
}

CATEGORY_TOOL = {
    "type": "function",
    "name": "classify_ticket_category",
    "description": (
        "Classify ticket text as billing, shipping, bug, or other using keyword "
        "rules. Missing, late, lost, or problematic deliveries are shipping "
        "even when a refund is requested because of the delivery problem."
    ),
    "parameters": {
        "type": "object",
        "properties": {
            "text": {
                "type": "string",
                "description": "The ticket subject and body.",
            }
        },
        "required": ["text"],
    },
}

REFUND_TOOL = {
    "type": "function",
    "name": "check_refund_eligibility",
    "description": (
        "Check whether a fictional order is eligible for a refund review. "
        "This does not issue or promise a refund."
    ),
    "parameters": {
        "type": "object",
        "properties": {
            "order_id": {
                "type": "string",
                "description": "The customer's order ID.",
            }
        },
        "required": ["order_id"],
    },
}

TOOLS = [ORDER_STATUS_TOOL, CUSTOMER_TOOL, CATEGORY_TOOL, REFUND_TOOL]


def execute_tool(name: str, arguments: dict) -> dict:
    if not isinstance(arguments, dict):
        raise RuntimeError(f"Expected object arguments for {name}, received: {arguments!r}")
    if name == "lookup_order_status":
        order_id = arguments.get("order_id")
        if not isinstance(order_id, str):
            raise RuntimeError(f"Expected a string order_id, received: {arguments!r}")
        return lookup_order_status(order_id)
    if name == "lookup_customer":
        email = arguments.get("email")
        if not isinstance(email, str):
            raise RuntimeError(f"Expected a string email, received: {arguments!r}")
        return lookup_customer(email)
    if name == "classify_ticket_category":
        text = arguments.get("text")
        if not isinstance(text, str):
            raise RuntimeError(f"Expected a string text, received: {arguments!r}")
        return {"category": classify_ticket_category(text)}
    if name == "check_refund_eligibility":
        order_id = arguments.get("order_id")
        if not isinstance(order_id, str):
            raise RuntimeError(f"Expected a string order_id, received: {arguments!r}")
        return check_refund_eligibility(order_id)
    raise RuntimeError(f"Unexpected function requested: {name}")


def create_interaction(client: genai.Client, **kwargs):
    try:
        return client.interactions.create(**kwargs)
    except InteractionsAPIError as error:
        message = str(error)
        if "API_KEY_INVALID" in message or "api key not valid" in message.casefold():
            raise SystemExit(
                "Google rejected GEMINI_API_KEY (API_KEY_INVALID). Create a valid "
                "key in Google AI Studio and update the .env file."
            ) from None
        raise


def parse_triage_output(ticket_id: str, final_text: str) -> dict:
    try:
        final = json.loads(final_text)
    except json.JSONDecodeError as error:
        raise RuntimeError(
            f"Model returned invalid JSON for ticket {ticket_id}: {final_text!r}"
        ) from error
    if (
        not isinstance(final, dict)
        or final.get("category") not in {"billing", "shipping", "bug", "other"}
        or not isinstance(final.get("reply"), str)
        or not final["reply"].strip()
    ):
        raise RuntimeError(
            f"Model returned an invalid triage result for {ticket_id}: {final!r}"
        )
    return {"category": final["category"], "reply": final["reply"].strip()}


def run_ticket(client: genai.Client, ticket: dict) -> dict:
    ticket_input = (
        "Triage this support ticket using the available tools:\n"
        + json.dumps(ticket, ensure_ascii=False)
    )
    interaction = create_interaction(
        client,
        model=MODEL,
        input=ticket_input,
        system_instruction=SYSTEM_PROMPT,
        tools=TOOLS,
    )
    tool_sequence = []

    tool_rounds = 0
    while True:
        function_calls = [
            step for step in interaction.steps if step.type == "function_call"
        ]
        if not function_calls:
            final = parse_triage_output(ticket["ticket_id"], interaction.output_text or "")
            return {**final, "tools": tool_sequence}

        if tool_rounds == MAX_TOOL_ROUNDS:
            LOGGER.warning(
                "Tool-call round cap (%d) reached for ticket %s; triage is incomplete.",
                MAX_TOOL_ROUNDS,
                ticket["ticket_id"],
            )
            return {"category": None, "tools": tool_sequence, "reply": None}

        function_results = []
        for function_call in function_calls:
            result = execute_tool(function_call.name, function_call.arguments)
            tool_sequence.append(function_call.name)
            function_results.append(
                {
                    "type": "function_result",
                    "name": function_call.name,
                    "call_id": function_call.id,
                    "result": [{"type": "text", "text": json.dumps(result)}],
                }
            )

        interaction = create_interaction(
            client,
            model=MODEL,
            previous_interaction_id=interaction.id,
            tools=TOOLS,
            input=function_results,
        )
        tool_rounds += 1


def load_tickets() -> list:
    with TICKETS_FILE.open(encoding="utf-8") as tickets_file:
        tickets = json.load(tickets_file)
    if not isinstance(tickets, list) or not 10 <= len(tickets) <= 15:
        raise RuntimeError("tickets.json must contain between 10 and 15 tickets.")
    return tickets


def main() -> None:
    api_key = os.getenv("GEMINI_API_KEY")
    if not api_key or api_key.strip().casefold() == "your_actual_key_here":
        if ENV_FILE.is_dir():
            raise SystemExit(
                f"{ENV_FILE} is a directory. Remove the empty directory and create "
                "a .env file containing GEMINI_API_KEY=your_key."
            )
        raise SystemExit(
            "GEMINI_API_KEY is missing or still has the example placeholder. "
            f"Set a valid Google AI Studio key in {ENV_FILE}."
        )

    client = genai.Client(api_key=api_key)
    interactions = getattr(client, "interactions", None)
    if not callable(getattr(interactions, "create", None)):
        raise SystemExit(
            "This google-genai SDK does not expose the Interactions API. "
            "Upgrade with: python -m pip install --upgrade google-genai"
        )

    print(f"SDK version: {genai.__version__}")
    print(f"Model: {MODEL}")
    for ticket in load_tickets():
        result = run_ticket(client, ticket)
        print(f"\nTicket {ticket['ticket_id']}: {ticket['subject']}")
        print(f"Category: {result['category'] or 'not produced'}")
        print(f"Tools called: {', '.join(result['tools']) or 'none'}")
        print(f"Drafted reply: {result['reply'] or 'not produced (tool-call limit reached)'}")


if __name__ == "__main__":
    main()