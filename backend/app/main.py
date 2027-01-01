from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from app.core.config import settings
from app.modules.auth.router import router as auth_router
from app.modules.teams_titles.router import router as titles_router
from app.modules.academic_years.router import router as years_router
from app.modules.auth.users_router import router as users_router
from app.modules.advisors.router import router as advisors_router

app = FastAPI(title=settings.PROJECT_NAME, openapi_url=f"{settings.API_V1_STR}/openapi.json")

# CORS for React Frontend
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173"],  # Vite default port
    allow_credentials=True,  # CRITICAL for HttpOnly cookies
    allow_methods=["*"],
    allow_headers=["*"],
)

# Include Routers
app.include_router(auth_router, prefix=settings.API_V1_STR)
app.include_router(titles_router, prefix=settings.API_V1_STR)
app.include_router(years_router, prefix=settings.API_V1_STR)
app.include_router(users_router, prefix=settings.API_V1_STR)
app.include_router(advisors_router, prefix=settings.API_V1_STR)


@app.get("/api/v1/health")
async def health_check():
    return {"status": "healthy", "message": "AMU FYP Backend is running."}

from app.modules.submissions.router import router as submissions_router
app.include_router(submissions_router, prefix=settings.API_V1_STR)

from app.modules.defense.router import router as defense_router
app.include_router(defense_router, prefix=settings.API_V1_STR)
