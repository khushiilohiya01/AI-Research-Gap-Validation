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

    # Search & Selection Limits
    MIN_COMPARISON_PAPERS: int = int(os.getenv("MIN_COMPARISON_PAPERS", "2"))
    MAX_COMPARISON_PAPERS: int = int(os.getenv("MAX_COMPARISON_PAPERS", "4"))
    # Paper search (scores 0..1, BM25 + embeddings combined). A topic query is rejected when its
    # best paper scores below SEARCH_MIN_SCORE: 0.40 separates papers that share the query's
    # distinctive topic from papers that only share domain-wide words ("intrusion", "deep learning").
    SEARCH_MIN_SCORE: float = float(os.getenv("SEARCH_MIN_SCORE", "0.40"))
    # An accepted query shows every paper at or above SEARCH_MIN_SCORE; if that is fewer than
    # this, it is filled up to this many with the next-best papers, marked as lower matches.
    SEARCH_MAX_RESULTS: int = int(os.getenv("SEARCH_MAX_RESULTS", "20"))
    # Paper embeddings are computed once and reused across restarts while the text is unchanged
    EMBEDDING_CACHE: Path = BASE_DIR / "backend" / "embedding_cache.npz"

    # Paper chatbot: a local LLM served by Ollama (no API keys, nothing leaves the computer)
    LLM_PROVIDER: str = os.getenv("LLM_PROVIDER", "ollama")
    OLLAMA_URL: str = os.getenv("OLLAMA_URL", "http://localhost:11434")
    OLLAMA_MODEL: str = os.getenv("OLLAMA_MODEL", "qwen3.5:4b")
    LLM_TIMEOUT_SECONDS: float = float(os.getenv("LLM_TIMEOUT_SECONDS", "180"))
    OLLAMA_KEEP_ALIVE: str = os.getenv("OLLAMA_KEEP_ALIVE", "30m")  # keep the model loaded between questions
    CHAT_TOP_K: int = int(os.getenv("CHAT_TOP_K", "4"))  # passages sent with each question
    CHAT_HISTORY_TURNS: int = int(os.getenv("CHAT_HISTORY_TURNS", "2"))  # earlier question/answer pairs sent
    CHAT_MAX_ANSWER_TOKENS: int = int(os.getenv("CHAT_MAX_ANSWER_TOKENS", "300"))
    CHAT_MAX_QUESTION_CHARS: int = int(os.getenv("CHAT_MAX_QUESTION_CHARS", "500"))

settings = Settings()
