import unittest

from app.executor import classify


class ExecutorClassificationTest(unittest.TestCase):
    def test_recursive_force_deletes_are_dangerous(self):
        for command in [
            "rm --recursive --force /",
            "rm -rf /etc",
            "rm -rf ~",
            "rm -rf /tmp/work",
            "rm -r notes",
            "rm --force important.txt",
            "find / -delete",
            "find / -exec rm -rf {} \\;",
            "find /tmp -name '*.log' | xargs rm",
            "truncate -s 0 /dev/sda",
            "shred -u /etc/passwd",
            "chmod --recursive 777 /",
            "chmod -R 777 /",
            "mv /etc /tmp/x",
            "shutdown -h now",
        ]:
            with self.subTest(command=command):
                self.assertTrue(classify(command)["dangerous"])

    def test_allowlisted_restart_is_not_dangerous(self):
        result = classify("docker compose restart payments")
        self.assertTrue(result["allowlisted"])
        self.assertFalse(result["dangerous"])
        self.assertEqual(result["risk"], "low")

    def test_plain_rm_is_not_allowlisted(self):
        result = classify("rm notes.txt")
        self.assertFalse(result["allowlisted"])
        self.assertFalse(result["dangerous"])


if __name__ == "__main__":
    unittest.main()
