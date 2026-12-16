import unittest

from app.rca.topology import blast_radius, dependents_of


class TopologyTest(unittest.TestCase):
    def test_cycle_does_not_duplicate_root(self):
        topology = {
            "nodes": {
                "a": {"depends_on": ["b"]},
                "b": {"depends_on": ["a"]},
            }
        }
        self.assertEqual(dependents_of(topology, "a"), ["b"])
        self.assertNotIn("a", blast_radius(topology, "a")["affected_services"])

    def test_diamond_is_deduplicated(self):
        topology = {
            "nodes": {
                "web": {"depends_on": ["gateway"]},
                "gateway": {"depends_on": ["orders", "inventory"]},
                "orders": {"depends_on": ["payments"]},
                "inventory": {"depends_on": ["payments"]},
                "payments": {"depends_on": []},
            }
        }
        self.assertEqual(
            dependents_of(topology, "payments"), ["orders", "inventory", "gateway", "web"]
        )


if __name__ == "__main__":
    unittest.main()
