import unittest

from app.diagnose import _normalize
from app.rca.topology import load_topology


class DiagnoseGuardTest(unittest.TestCase):
    def _evidence(self, suspects):
        return {
            "suspects": suspects,
            "loudest": {"service": "web", "error_lines": 10},
            "confidence": {"score": 0.8, "factors": {}},
            "citation_catalog": {},
            "error_templates": {},
        }

    def test_llm_cannot_override_a_clear_span_signal(self):
        evidence = self._evidence(
            [
                {"service": "gateway", "score": 1.0, "blame": 5, "reasons": []},
                {"service": "orders", "score": 0.4, "blame": 2, "reasons": []},
            ]
        )
        result = _normalize(
            {"root_cause_service": "web", "confidence": 0.9, "evidence": []},
            evidence,
            load_topology(),
            "llm",
        )
        self.assertEqual(result["root_cause_service"], "gateway")
        self.assertEqual(result["llm_override_rejected"], "web")
        self.assertTrue(any("span evidence" in caveat for caveat in result["caveats"]))

    def test_llm_may_choose_between_equally_supported_suspects(self):
        evidence = self._evidence(
            [
                {"service": "payments", "score": 1.0, "blame": 5, "reasons": []},
                {"service": "inventory", "score": 1.0, "blame": 5, "reasons": []},
            ]
        )
        result = _normalize(
            {"root_cause_service": "inventory", "confidence": 0.8, "evidence": []},
            evidence,
            load_topology(),
            "llm",
        )
        self.assertEqual(result["root_cause_service"], "inventory")
        self.assertIsNone(result["llm_override_rejected"])


if __name__ == "__main__":
    unittest.main()
