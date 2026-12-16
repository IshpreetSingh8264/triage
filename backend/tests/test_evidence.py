import json
import unittest

from app.rca.evidence import evidence_json


class EvidencePackTest(unittest.TestCase):
    def _large_pack(self):
        catalog = {}
        for index in range(40):
            catalog[f"log:{index}"] = {
                "kind": "log",
                "label": f"web error {index} " + "x" * 80,
                "detail": {"msg": "boom " * 40, "trace_id": f"trace{index}"},
            }
        for service in ["web", "gateway", "orders", "payments", "inventory", "postgres", "redis"]:
            catalog[f"svc:{service}"] = {
                "kind": "service",
                "label": service,
                "detail": {"reasons": ["reason " * 40] * 5},
            }
        return {
            "generated_at": "2026-01-01T00:00:00Z",
            "incident": {"title": "x" * 500},
            "suspects": [
                {
                    "service": f"svc{index}",
                    "score": 1.0,
                    "blame": 5.0,
                    "error_lines": 10,
                    "traces_blamed": 3,
                    "max_self_ms": 100.0,
                    "verdict": "root candidate",
                    "reasons": ["reason " * 40] * 5,
                }
                for index in range(10)
            ],
            "error_templates": {
                f"svc{index}": [[f"msg {j} " + "y" * 100, 3] for j in range(5)]
                for index in range(8)
            },
            "runbook_matches": [
                {"doc_id": f"doc{i}", "name": "runbook", "score": 1.0, "text": "z" * 2000}
                for i in range(3)
            ],
            "citation_catalog": catalog,
            "trace_analysis": {"trace_count": 500, "error_traces": 100},
            "topology": {"web": ["gateway"], "gateway": ["orders"]},
        }

    def test_large_pack_is_valid_json_and_keeps_every_citation_id(self):
        evidence = self._large_pack()
        text = evidence_json(evidence)
        parsed = json.loads(text)  # must never be a truncated document
        self.assertEqual(set(parsed["citation_catalog"]), set(evidence["citation_catalog"]))
        self.assertLessEqual(len(text), 16000)

    def test_suspects_and_runbooks_are_kept_when_they_fit(self):
        evidence = self._large_pack()
        evidence["citation_catalog"] = {}
        parsed = json.loads(evidence_json(evidence))
        self.assertEqual(len(parsed["suspects"]), 8)  # capped at 8, not dropped
        self.assertEqual(parsed["suspects"][0]["service"], "svc0")
        self.assertEqual(len(parsed["runbook_matches"]), 3)
        self.assertTrue(parsed["runbook_matches"][0]["text"])

    def test_tight_limit_prefers_catalog_ids_over_prose(self):
        evidence = self._large_pack()
        parsed = json.loads(evidence_json(evidence, limit=1500))
        self.assertEqual(
            set(parsed["citation_catalog"]), set(evidence["citation_catalog"])
        )
        self.assertLessEqual(len(parsed["runbook_matches"]), 3)

    def test_non_finite_floats_become_null(self):
        evidence = {
            "citation_catalog": {
                "log:0": {
                    "kind": "log",
                    "label": "slow call",
                    "detail": {"latency_ms": float("inf"), "other": float("nan")},
                }
            },
            "suspects": [{"service": "web", "score": float("inf"), "reasons": []}],
        }
        text = evidence_json(evidence)
        self.assertNotIn("Infinity", text)
        self.assertNotIn("NaN", text)
        parsed = json.loads(text)
        self.assertIsNone(parsed["citation_catalog"]["log:0"]["detail"]["latency_ms"])
        self.assertIsNone(parsed["citation_catalog"]["log:0"]["detail"]["other"])


if __name__ == "__main__":
    unittest.main()
