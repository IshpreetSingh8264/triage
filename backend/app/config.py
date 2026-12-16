import os

DATA_DIR = os.getenv("DATA_DIR", "/data")
LOG_DIR = os.getenv("LOG_DIR", "/logs")
CONTROL_DIR = os.getenv("CONTROL_DIR", "/control")
FAULT_FILE = os.path.join(CONTROL_DIR, "faults.json")
DB_PATH = os.path.join(DATA_DIR, "app.db")
UPLOAD_DIR = os.path.join(DATA_DIR, "uploads")

LLM_BASE_URL = os.getenv("LLM_BASE_URL", "")
LLM_API_KEY = os.getenv("LLM_API_KEY", "")
LLM_MODEL = os.getenv("LLM_MODEL", "")

DEMO_MODE = os.getenv("DEMO_MODE", "true").lower() == "true"
AGENT_MAX_STEPS = int(os.getenv("AGENT_MAX_STEPS", "8"))
