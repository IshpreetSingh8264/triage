import unittest

from app.rca.traces import analyze


class TracesTest(unittest.TestCase):
    def test_no_failure_signal_means_no_top_suspect(self):
        entries = [
            {
                "ts": "2026-01-01T00:00:00+00:00",
                "level": "INFO",
                "service": "web",
                "msg": "checkout completed",
                "trace_id": "t1",
                "span_id": "a",
                "latency_ms": 4.0,
            }
        ]
        report = analyze(entries)
        self.assertIsNone(report["top_suspect"])

    def test_all_traces_in_the_window_are_analyzed(self):
        entries = []
        for index in range(400):
            trace = f"t{index}"
            entries.append(
                {
                    "ts": f"2026-01-01T00:{index // 60:02d}:{index % 60:02d}+00:00",
                    "level": "INFO",
                    "service": "web",
                    "msg": "downstream ok: gateway",
                    "trace_id": trace,
                    "span_id": "a",
                    "downstream": "gateway",
                    "latency_ms": 3.0,
                }
            )
        entries.append(
            {
                "ts": "2026-01-01T01:00:00+00:00",
                "level": "ERROR",
                "service": "payments",
                "msg": "database error: connection refused",
                "trace_id": "old-but-first",
                "span_id": "b",
            }
        )
        report = analyze(entries)
        self.assertEqual(report["trace_count"], 401)
        self.assertEqual(report["error_traces"], 1)
        self.assertEqual(report["top_suspect"], "payments")


if __name__ == "__main__":
    unittest.main()
