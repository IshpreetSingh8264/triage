import json
import os

SERVICE_NAME = os.getenv("SERVICE_NAME", "web")
DOWNSTREAMS = json.loads(os.getenv("DOWNSTREAMS", "{}"))
LOG_DIR = os.getenv("LOG_DIR", "/var/log/apps")
FAULT_FILE = os.getenv("FAULT_FILE", "/control/faults.json")
POSTGRES_DSN = os.getenv("POSTGRES_DSN", "")
REDIS_URL = os.getenv("REDIS_URL", "")
PORT = int(os.getenv("PORT", "8000"))
