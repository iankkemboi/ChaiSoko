from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.config import settings
from app.routes import auth, users, scrape_jobs, businesses, contacts, pipeline, dashboard

app = FastAPI(title="Chai Soko API", version="1.0.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=[settings.FRONTEND_URL, "http://localhost:3000"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(auth.router)
app.include_router(users.router)
app.include_router(scrape_jobs.router)
app.include_router(businesses.router)
app.include_router(contacts.router)
app.include_router(pipeline.router)
app.include_router(dashboard.router)


@app.get("/")
def root():
    return {"message": "Chai Soko API", "version": "1.0.0"}


@app.get("/health")
def health():
    return {"status": "ok"}
