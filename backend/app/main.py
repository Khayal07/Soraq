import logging

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse

from app.routers import places, search

# uvicorn only sets up its own loggers, so without this the app's log lines would be lost.
logging.basicConfig(level=logging.INFO, format="%(levelname)s: %(name)s: %(message)s")
logging.getLogger("httpx2").setLevel(logging.WARNING)

app = FastAPI(title="Soraq API")
app.include_router(places.router)
app.include_router(search.router)


@app.exception_handler(RequestValidationError)
async def report_invalid_request(_: Request, error: RequestValidationError) -> JSONResponse:
    """Like FastAPI's own handler, but without repeating the input.

    Input such as NaN can't be written as JSON, which would turn the 422 into a 500.
    """
    fields = ("type", "loc", "msg")
    details = [{field: item[field] for field in fields} for item in error.errors()]
    return JSONResponse({"detail": details}, status_code=422)


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}
