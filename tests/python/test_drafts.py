"""Drafts of messages: written from the facts of a result, reworded by a model only when
the rewording says nothing else."""
import importlib.util
import json
import os
import sys
import unittest

ROOT = os.path.join(os.path.dirname(__file__), "..", "..")
sys.path.insert(0, os.path.join(ROOT, "python"))
from decisionclock import drafts, llm  # noqa: E402

spec = importlib.util.spec_from_file_location("llm_mock_server", os.path.join(ROOT, "llm-mock", "server.py"))
mock = importlib.util.module_from_spec(spec)
spec.loader.exec_module(mock)

OFF = llm.settings(environ={})
ON = {"available": True, "provider": "mock", "model": "mock-extractor", "mock": True}
RESULT = {
    "id": 7, "asOf": "2026-12-11",
    "decisions": [
        {"type": "expedite", "group": "decide_today", "decideBy": "2026-12-13", "ordersShownForDecisionOn": "2026-12-11",
         "shipment": {"shipmentId": "SHIP-0042", "supplier": "SUP-0002", "supplierName": "Golden Oven Bakery", "committedArrival": "2026-12-18",
                      "items": [{"item": "ITEM-0007", "name": "Gingerbread tin", "quantity": 240.0}], "expediteDays": 2, "minLeadDays": 1}},
        {"type": "expedite", "group": "no_longer_helps", "decideBy": None,
         "shipment": {"shipmentId": "SHIP-0099", "supplier": "SUP-0003", "committedArrival": "2026-12-12", "items": [], "expediteDays": 2, "minLeadDays": 1}},
        {"type": "reallocate", "group": "can_wait", "decideBy": "2026-12-20", "orderPolicy": "smallest_first"},
    ],
    "notHelpedByAnyAction": [
        {"orderId": "SO-1001", "due": "2026-12-14", "lateProbability": 0.9, "customer": "Maple Street Gifts", "kits": [{"product": "Winter Tea Box", "quantity": 12}]},
        {"orderId": "PLAN|K|2026-12-15", "due": "2026-12-15", "lateProbability": 0.8, "planned": True},
    ],
}


def model(text):
    """A model that answers with the mock's rules, or with a fixed text."""
    def complete(config, system, user):
        return (mock.answer(user)[1] if text is None else text), "ok"
    return complete


class Templates(unittest.TestCase):
    def test_a_supplier_is_asked_for_the_date_the_expedite_assumes(self):
        made = drafts.draft(RESULT, "supplier_expedite", "SHIP-0042", OFF)
        self.assertEqual((made["source"], made["subject"]), ("template", "Earlier delivery of shipment SHIP-0042"))
        # Two days sooner than the 18th; the answer is needed by the last day the action works.
        self.assertIn("shipment SHIP-0042, promised for 18 December 2026: 240 x Gingerbread tin.", made["text"])
        self.assertIn("Could you deliver it by 16 December 2026?", made["text"])
        self.assertIn("Please let us know by 13 December 2026", made["text"])
        self.assertEqual(made["facts"]["supplier"], "Golden Oven Bakery")

    def test_reply_leaves_time_for_the_specific_delivery_even_if_later_requests_still_help(self):
        result = json.loads(json.dumps(RESULT))
        shipment = result["decisions"][0]["shipment"]
        shipment.update(supplierName="Prairie Crunch Snacks", committedArrival="2026-12-14")
        for config in (OFF, ON):
            with self.subTest(provider=config.get("provider")):
                made = drafts.draft(result, "supplier_expedite", shipment["shipmentId"], config, complete=model(None))
                self.assertEqual(made["facts"]["requestedArrival"], "12 December 2026")
                self.assertEqual(made["facts"]["replyBy"], "11 December 2026")
                self.assertIn("by 11 December 2026", made["text"])
                self.assertNotIn("13 December 2026", made["text"])

    def test_the_date_asked_for_is_never_sooner_than_the_lead_time_allows(self):
        result = json.loads(json.dumps(RESULT))
        result["decisions"][0]["shipment"].update(committedArrival="2026-12-13", expediteDays=5, minLeadDays=1)
        self.assertIn("deliver it by 12 December 2026", drafts.draft(result, "supplier_expedite", "SHIP-0042", OFF)["text"])

    def test_reply_deadline_respects_zero_and_multi_day_notice(self):
        result = json.loads(json.dumps(RESULT))
        shipment = result["decisions"][0]["shipment"]
        for lead, wanted, reply in ((0, 12, 12), (2, 13, 11)):
            with self.subTest(lead=lead):
                shipment.update(committedArrival="2026-12-14", minLeadDays=lead)
                facts = drafts.draft(result, "supplier_expedite", shipment["shipmentId"], OFF)["facts"]
                self.assertEqual(facts["requestedArrival"], f"{wanted} December 2026")
                self.assertEqual(facts["replyBy"], f"{reply} December 2026")

    def test_nothing_is_drafted_for_an_action_that_is_not_offered_or_no_longer_helps(self):
        self.assertIsNone(drafts.draft(RESULT, "supplier_expedite", "SHIP-0099", OFF))
        self.assertIsNone(drafts.draft(RESULT, "supplier_expedite", "SHIP-NOPE", OFF))

    def test_a_customer_is_told_the_order_is_likely_late_and_promised_no_date(self):
        made = drafts.draft(RESULT, "customer_delay", "SO-1001", OFF)
        self.assertIn("your order SO-1001 (12 x Winter Tea Box), due to ship on 14 December 2026", made["text"])
        self.assertIn("We do not have a firm new date yet", made["text"])
        self.assertEqual(made["facts"]["customer"], "Maple Street Gifts")
        # Every date in the notice is the due date: none is invented.
        self.assertEqual(llm.claims(made["text"]) - llm.claims(made["facts"]), {"SO-1001"} - llm.claims(made["facts"]))

    def test_planned_demand_has_no_customer_to_write_to(self):
        self.assertIsNone(drafts.draft(RESULT, "customer_delay", "PLAN|K|2026-12-15", OFF))
        self.assertIsNone(drafts.draft(RESULT, "customer_delay", "SO-NOPE", OFF))


class Rewording(unittest.TestCase):
    def test_a_rewording_that_keeps_every_fact_is_used(self):
        made = drafts.draft(RESULT, "supplier_expedite", "SHIP-0042", ON, complete=model(None))
        self.assertEqual((made["source"], made["rejected"]), ("model", None))
        self.assertIn("Would it be possible to deliver it by 16 December 2026?", made["text"])
        self.assertTrue(made["mock"])

    def test_a_rewording_that_adds_a_number_or_an_id_is_dropped(self):
        template = drafts.draft(RESULT, "supplier_expedite", "SHIP-0042", OFF)["text"]
        made = drafts.draft(RESULT, "supplier_expedite", "SHIP-0042", ON, tone="firm [mock: wrong]", complete=model(None))
        self.assertEqual((made["source"], made["text"]), ("template", template))
        self.assertEqual(made["rejected"], "adds:15,SHIP-INVENTED-BY-MOCK")

    def test_a_rewording_that_leaves_a_date_out_is_dropped(self):
        made = drafts.draft(RESULT, "supplier_expedite", "SHIP-0042", ON, tone="[mock: drop]", complete=model(None))
        self.assertEqual(made["source"], "template")
        self.assertTrue(made["rejected"].startswith("drops:"), made["rejected"])

    def test_a_changed_date_is_both_an_addition_and_an_omission(self):
        template = drafts.draft(RESULT, "supplier_expedite", "SHIP-0042", OFF)["text"]
        made = drafts.draft(RESULT, "supplier_expedite", "SHIP-0042", ON, complete=model(template.replace("16 December", "15 December")))
        self.assertEqual((made["source"], made["rejected"]), ("template", "adds:15"))

    def test_no_answer_an_empty_one_or_a_very_long_one_leaves_the_template(self):
        for text, why in ((None, None), ("   ", "empty"), ("x" * 3000, "too_long")):
            complete = model(text) if text is not None else (lambda config, system, user: (None, "timeout"))
            made = drafts.draft(RESULT, "customer_delay", "SO-1001", ON, complete=complete)
            self.assertEqual((made["source"], made["rejected"]), ("template", why or "no_answer:timeout"))

    def test_the_model_is_sent_the_draft_and_its_facts_and_nothing_else(self):
        sent = {}

        def complete(config, system, user):
            sent.update(json.loads(user))
            return None, "timeout"
        drafts.draft(RESULT, "customer_delay", "SO-1001", ON, tone="warm " * 100, complete=complete)
        self.assertEqual(sorted(sent), ["draft", "facts", "task", "tone"])
        self.assertEqual(len(sent["tone"]), drafts.MAX_TONE)
        self.assertNotIn("lateProbability", json.dumps(sent))

    def test_the_json_entry_point(self):
        out = json.loads(drafts.draft_json(json.dumps({"result": RESULT, "kind": "customer_delay", "target": "SO-1001", "overrides": {"provider": "disabled"}})))
        self.assertEqual((out["found"], out["source"], out["resultId"]), (True, "template", 7))
        self.assertEqual(json.loads(drafts.draft_json(json.dumps({"result": RESULT, "kind": "customer_delay", "target": "SO-NOPE"}))), {"found": False})


if __name__ == "__main__":
    unittest.main()
