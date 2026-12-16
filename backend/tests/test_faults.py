import json
import os
import tempfile
import threading
import unittest

from app import faults


class FaultLockTest(unittest.TestCase):
    def setUp(self):
        handle = tempfile.NamedTemporaryFile(suffix=".json", delete=False)
        handle.write(b"{}")
        handle.close()
        self.path = handle.name
        self.original = faults.FAULT_FILE
        faults.FAULT_FILE = self.path

    def tearDown(self):
        faults.FAULT_FILE = self.original
        os.unlink(self.path)

    def test_concurrent_updates_do_not_lose_services(self):
        def worker(index):
            for _ in range(20):
                faults.set_fault(f"svc{index}", "latency", 1)

        threads = [threading.Thread(target=worker, args=(i,)) for i in range(8)]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join()

        with open(self.path) as fh:
            data = json.load(fh)
        self.assertEqual(set(data), {f"svc{i}" for i in range(8)})


if __name__ == "__main__":
    unittest.main()
