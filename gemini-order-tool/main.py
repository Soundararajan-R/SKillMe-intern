"""Demonstrate an end-to-end Gemini function-calling round trip."""

import json
import os
from pathlib import Path

from dotenv import load_dotenv
from google import genai
from google.genai._interactions_errors import APIError as InteractionsAPIError


ENV_FILE = Path(__file__).with_name(".env")
if ENV_FILE.is_file():
    load_dotenv(ENV_FILE)

MODEL = os.getenv("GEMINI_MODEL", "gemini-3.6-flash")
USER_PROMPT = (
    "For order A123, tell me its shipment status and estimated delivery date, "
    "and identify the customer by name and membership tier. Look up the order "
    "first, then use its customer email to look up the customer before answering."
)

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

TOOLS = [ORDER_STATUS_TOOL, CUSTOMER_TOOL]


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
    print(f"User: {USER_PROMPT}")

    interaction = create_interaction(
        client,
        model=MODEL,
        input=USER_PROMPT,
        tools=TOOLS,
        generation_config={
            "tool_choice": {
                "allowed_tools": {
                    "mode": "any",
                    "tools": ["lookup_order_status"],
                }
            }
        },
    )

    tool_results = {}
    tool_sequence = []
    for turn_number in range(1, 5):
        print(f"\nRaw model response (turn {turn_number}):")
        print(interaction.model_dump_json(indent=2))

        function_calls = [
            step for step in interaction.steps if step.type == "function_call"
        ]
        if not function_calls:
            final_answer = interaction.output_text or ""
            break

        function_results = []
        for function_call in function_calls:
            print("\nExtracted tool call:")
            print(f"  name: {function_call.name}")
            print(f"  arguments: {json.dumps(function_call.arguments)}")

            result = execute_tool(function_call.name, function_call.arguments)
            tool_results[function_call.name] = result
            tool_sequence.append(function_call.name)
            print(f"Local tool result: {json.dumps(result, indent=2)}")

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
    else:
        raise RuntimeError("Stopped after four tool rounds without a final answer.")

    print(f"\nFinal answer: {final_answer}")

    expected_order = lookup_order_status("A123")
    expected_customer = lookup_customer(expected_order["customer_email"])
    if "lookup_order_status" not in tool_sequence or "lookup_customer" not in tool_sequence:
        raise RuntimeError(f"Expected both tools to run; got: {tool_sequence!r}")

    print(f"Tool sequence: {' -> '.join(tool_sequence)}")
    expected_facts = [
        expected_order["status"],
        expected_order["estimated_delivery"],
        expected_customer["name"],
        expected_customer["membership_tier"],
    ]
    missing_facts = [
        fact for fact in expected_facts if fact.casefold() not in final_answer.casefold()
    ]
    if not missing_facts:
        print("Verification: PASS (final answer matches both local tool results).")
    else:
        print(
            "Verification: CHECK (these expected facts were absent from the final "
            f"answer: {', '.join(missing_facts)})."
        )


if __name__ == "__main__":
    main()