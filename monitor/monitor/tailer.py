import json
import os

OFFSETS_FILE = "offsets.json"


class LogTailer:
    def __init__(self, log_dir, state_dir):
        self.log_dir = log_dir
        self.state_path = os.path.join(state_dir, OFFSETS_FILE)
        self.offsets = self._load()

    def _load(self):
        try:
            with open(self.state_path, encoding="utf-8") as fh:
                return json.load(fh)
        except (OSError, ValueError):
            return {}

    def _save(self):
        os.makedirs(os.path.dirname(self.state_path), exist_ok=True)
        tmp = self.state_path + ".tmp"
        with open(tmp, "w", encoding="utf-8") as fh:
            json.dump(self.offsets, fh)
        os.replace(tmp, self.state_path)

    def read_new(self):
        entries = []
        try:
            names = sorted(os.listdir(self.log_dir))
        except OSError:
            return entries

        for name in names:
            if not name.endswith(".jsonl"):
                continue
            path = os.path.join(self.log_dir, name)
            offset = self.offsets.get(name, 0)
            try:
                size = os.path.getsize(path)
                if size < offset:
                    offset = 0
                with open(path, encoding="utf-8", errors="replace") as fh:
                    fh.seek(offset)
                    for line in fh:
                        if not line.endswith("\n"):
                            break
                        offset += len(line.encode("utf-8"))
                        try:
                            entries.append(json.loads(line))
                        except ValueError:
                            continue
                    self.offsets[name] = offset
            except OSError:
                continue

        self._save()
        return entries
