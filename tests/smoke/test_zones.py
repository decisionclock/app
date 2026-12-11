"""Zone humidity through SCO and the REST API, checked against the dataset files."""
import csv
import os
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.join(HERE, "..", "..")
sys.path[:0] = [HERE, os.path.join(ROOT, "python")]
from decisionclock import zones  # noqa: E402
from test_sco_api import api, call  # noqa: E402

DATASET = os.path.join(ROOT, "data", "synthetic", "zone-humidity")


def lots():
    with open(os.path.join(ROOT, "data", "contest", "productInventory.csv"), newline="", encoding="utf-8-sig") as f:
        return [{"id": r["id"], "item": r["ProductId"], "quantity": float(r["Quantity"]), "expiry": r["ExpirationDate"][:10]}
                for r in csv.DictReader(f) if r["LocationId"] == "LOC-WARE-001"]


class ZoneHumidity(unittest.TestCase):
    def test_api_matches_an_assessment_made_straight_from_the_files(self):
        status, body = api("humidity/zones")
        self.assertEqual(status, 200)
        data = zones.read_dataset(DATASET)
        want = zones.assess(data["zones"], data["readings"], data["itemZones"], lots(), "2026-12-11T08:00")
        self.assertEqual(body["zones"], want)

    def test_the_dock_is_flagged_and_everything_is_labelled_synthetic(self):
        _, body = api("humidity/zones")
        self.assertEqual([(z["zoneId"], z["status"]) for z in body["zones"]],
                         [("ZONE-DOCK", "inspect"), ("ZONE-AMBIENT", "ok"), ("ZONE-COOL", "ok")])
        self.assertTrue(body["synthetic"])
        self.assertEqual(body["dataset"]["seed"], 20261211)
        self.assertGreater(body["zones"][0]["exposedUnits"], 0)

    def test_dataset_is_readable_through_the_native_sco_data_api(self):
        for path, count in (("storagezones", 3), ("storagezoneitems", 16)):
            status, text = call("scdata/v1/%s?pageSize=100" % path)
            self.assertEqual(status, 200, path)
            self.assertEqual(text.count('"uid"'), count, path)
        status, text = call("scdata/v1/zonehumidityreadings?pageSize=500")
        self.assertEqual((status, text.count('"uid"')), (200, 243))


if __name__ == "__main__":
    unittest.main()
