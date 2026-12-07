from backend.app.routes.papers import router as papers_router
from backend.app.routes.research import router as research_router
from backend.app.routes.summaries import router as summaries_router
from backend.app.routes.comparisons import router as comparisons_router
from backend.app.routes.chat import router as chat_router
from backend.app.routes.gap_validations import router as gap_validations_router

__all__ = [
    "papers_router",
    "research_router",
    "summaries_router",
    "comparisons_router",
    "chat_router",
    "gap_validations_router"
]
