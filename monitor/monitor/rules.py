import re

import yaml

DEFAULT_LEVELS = ["WARNING", "ERROR", "CRITICAL"]


class Rule:
    def __init__(self, spec):
        self.name = spec["name"]
        self.severity = spec.get("severity", "medium")
        self.levels = set(spec.get("levels") or DEFAULT_LEVELS)
        self.regex = re.compile(spec["regex"])

    def matches(self, entry):
        if entry.get("level") not in self.levels:
            return False
        return bool(self.regex.search(entry.get("msg", "")))


def load_rules(path):
    with open(path, encoding="utf-8") as fh:
        data = yaml.safe_load(fh) or {}
    return [Rule(spec) for spec in data.get("rules", [])]
