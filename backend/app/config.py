import os
from pathlib import Path
from dotenv import load_dotenv

# Load .env if present
load_dotenv()

class Settings:
    PROJECT_NAME: str = "AI Research Gap Validation System"
    API_V1_STR: str = "/api"
    
    # Base directories
    BASE_DIR: Path = Path(__file__).resolve().parent.parent.parent
    DATA_INPUT_DIR: Path = BASE_DIR / "data" / "input"
    DB_PATH: Path = BASE_DIR / "backend" / "research_gap.db"
    
    # Database URL
    DATABASE_URL: str = os.getenv("DATABASE_URL", f"sqlite:///{DB_PATH.as_posix()}")
    
    # Model & Retrieval Configuration
    GEMINI_API_KEY: str | None = os.getenv("GEMINI_API_KEY", None)
    OPENAI_API_KEY: str | None = os.getenv("OPENAI_API_KEY", None)
    DEFAULT_LLM_PROVIDER: str = os.getenv("DEFAULT_LLM_PROVIDER", "auto")    
    # Search & Selection Limits
    MIN_COMPARISON_PAPERS: int = int(os.getenv("MIN_COMPARISON_PAPERS", "2"))
    MAX_COMPARISON_PAPERS: int = int(os.getenv("MAX_COMPARISON_PAPERS", "4"))
    RELEVANCE_THRESHOLD: float = float(os.getenv("RELEVANCE_THRESHOLD", "0.12"))

settings = Settings()
