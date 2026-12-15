import unittest
from types import SimpleNamespace
from unittest.mock import patch

import main


def interaction(interaction_id, *, calls=(), output_text=""):
    return SimpleNamespace(
        id=interaction_id,
        steps=list(calls),
        output_text=output_text,
    )


def function_call(name, arguments, call_id):
    return SimpleNamespace(
        type="function_call",
        name=name,
        arguments=arguments,
        id=call_id,
    )


class TicketToolTests(unittest.TestCase):
    def test_delivery_problem_with_refund_request_is_shipping(self):
        text = "Package missing; tracking is late; please refund me."
        self.assertEqual(main.classify_ticket_category(text), "shipping")
        self.assertEqual(
            main.execute_tool("classify_ticket_category", {"text": text}),
            {"category": "shipping"},
        )

    def test_refund_eligibility_handles_known_and_unknown_orders(self):
        self.assertTrue(main.check_refund_eligibility(" f629 ")["eligible"])
        self.assertFalse(main.check_refund_eligibility("unknown")["eligible"])


class TicketLoopTests(unittest.TestCase):
    @patch("main.create_interaction")
    def test_loop_runs_multiple_tool_rounds_before_final_message(self, create):
        create.side_effect = [
            interaction(
                "first",
                calls=[
                    function_call(
                        "classify_ticket_category",
                        {"text": "My package is missing"},
                        "category-call",
                    )
                ],
            ),
            interaction(
                "second",
                calls=[
                    function_call(
                        "check_refund_eligibility",
                        {"order_id": "A123"},
                        "refund-call",
                    )
                ],
            ),
            interaction(
                "final",
                output_text='{"category":"shipping","reply":"I will check the shipment."}',
            ),
        ]

        result = main.run_ticket(
            SimpleNamespace(),
            {
                "ticket_id": "TK-TEST",
                "subject": "Missing package",
                "body": "Please help",
                "customer_email": "test@example.test",
                "order_id": "A123",
            },
        )

        self.assertEqual(
            result["tools"],
            ["classify_ticket_category", "check_refund_eligibility"],
        )
        self.assertEqual(result["category"], "shipping")
        self.assertEqual(create.call_count, 3)

    @patch("main.create_interaction")
    def test_loop_warns_and_stops_at_tool_call_cap(self, create):
        create.side_effect = [
            interaction(
                str(index),
                calls=[
                    function_call(
                        "classify_ticket_category",
                        {"text": "billing"},
                        f"call-{index}",
                    )
                ],
            )
            for index in range(main.MAX_TOOL_ROUNDS + 1)
        ]
        ticket = {
            "ticket_id": "TK-CAP",
            "subject": "Charge question",
            "body": "I was billed.",
            "customer_email": "test@example.test",
        }

        with self.assertLogs(main.LOGGER, level="WARNING") as logs:
            result = main.run_ticket(SimpleNamespace(), ticket)

        self.assertIsNone(result["category"])
        self.assertIsNone(result["reply"])
        self.assertEqual(len(result["tools"]), main.MAX_TOOL_ROUNDS)
        self.assertIn("round cap", logs.output[0])


if __name__ == "__main__":
    unittest.main()
