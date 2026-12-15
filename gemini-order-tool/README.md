# Gemini Support Ticket Triage

This example runs a Gemini support triage agent over 12 fictional tickets in
`tickets.json`. Each ticket includes a subject, body, customer email, and an
order ID when relevant. The data uses reserved `.test` email addresses.

## Setup

Create a Gemini API key in [Google AI Studio](https://aistudio.google.com/apikey),
then configure it in a `.env` file in this directory:

```dotenv
GEMINI_API_KEY=your_api_key
GEMINI_MODEL=gemini-3.6-flash
```

Install dependencies and run the agent:

```powershell
python -m pip install -r requirements.txt
python main.py
```

The script prints each ticket's suggested category, tool-call sequence, and
short drafted reply. It makes live Gemini API requests; the ticket data and tool
records are fictional and local. Keep `.env` private.

## Tools

- `classify_ticket_category(text)` returns `billing`, `shipping`, `bug`, or
  `other` using simple keyword rules.
- `check_refund_eligibility(order_id)` returns a fictional eligibility result;
  it does not issue or promise a refund.
- `lookup_order_status(order_id)` returns the example order's status and
  delivery details.
- `lookup_customer(email)` returns fictional customer profile details.

The agent always classifies each ticket. It checks refund eligibility when a
refund is requested and consults order status or customer data when useful.
Unknown identifiers return an explicit not-found status.

## Multi-round tool-calling loop

`run_ticket` sends the ticket and system prompt to Gemini, executes every
function call in the response, and sends the results back with the prior
interaction ID. It repeats until the model returns a final JSON category and
reply. The loop allows at most five tool-call rounds per ticket. If another
tool call is requested beyond that cap, it logs a warning and marks the result
incomplete instead of inventing a reply.

Manual review of the sample cases highlighted an ambiguity in tickets that
request a refund because a package is missing. The system prompt and classifier
tool description now explicitly prefer `shipping` for delivery problems, even
when the customer mentions a refund; the keyword classifier applies the same
precedence. This behavior is covered in `test_main.py`.

Run the local tests without calling Gemini:

```powershell
python -m unittest
```
