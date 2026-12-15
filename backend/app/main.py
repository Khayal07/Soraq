from fastapi import FastAPI

from app.routers import places

app = FastAPI(title="Soraq API")
app.include_router(places.router)


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}
