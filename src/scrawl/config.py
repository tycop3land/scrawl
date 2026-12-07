from pathlib import Path
from dotenv import load_dotenv
import os

load_dotenv()

PROJECT_ROOT = Path(__file__).parent.parent.parent

ANTHROPIC_API_KEY = os.getenv("ANTHROPIC_API_KEY", "")
NEON_DATABASE_URL = os.environ["NEON_DATABASE_URL"]
GOOGLE_CREDENTIALS_PATH = Path(os.getenv("GOOGLE_CREDENTIALS_PATH", PROJECT_ROOT / "credentials.json"))
GOOGLE_TOKEN_PATH = Path(os.getenv("GOOGLE_TOKEN_PATH", PROJECT_ROOT / "token.json"))
GOODNOTES_FOLDER_NAME = os.getenv("GOODNOTES_FOLDER_NAME", "GoodNotes 5")

_subfolder_ids = os.getenv("GOODNOTES_SUBFOLDER_IDS", "")
GOODNOTES_SUBFOLDER_IDS: list[str] = [s.strip() for s in _subfolder_ids.split(",") if s.strip()]

DRIVE_SCOPES = ["https://www.googleapis.com/auth/drive.readonly"]

EMBEDDING_MODEL = "all-MiniLM-L6-v2"
EMBEDDING_DIMENSION = 384

TRANSCRIPTION_MODEL = "claude-haiku-4-5-20251001"
QA_MODEL = "claude-sonnet-4-6"

RAG_TOP_K = 5
