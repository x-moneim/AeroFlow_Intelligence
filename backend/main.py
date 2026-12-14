import logging

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from pydantic import ValidationError

from errors import ApiError
from models import ErrorResponse
from routes import http, live

logger = logging.getLogger(__name__)

app = FastAPI(title="AeroFlow Intelligence API", version="1.0.0")
app.include_router(http.router)
app.include_router(live.router)
generate_openapi = app.openapi


def public_openapi() -> dict:
    if app.openapi_schema is None:
        schema = generate_openapi()
        for path in schema["paths"].values():
            for operation in path.values():
                if isinstance(operation, dict):
                    operation.get("responses", {}).pop("422", None)
        schema["components"]["schemas"].pop("HTTPValidationError", None)
        schema["components"]["schemas"].pop("ValidationError", None)
        schema["x-websocket"] = {
            "path": live.LIVE_PATH,
            "description": "Full radar snapshot on connect and after published updates.",
            "message": {"$ref": "#/components/schemas/RadarResponse"},
        }
    return app.openapi_schema


app.openapi = public_openapi


@app.exception_handler(ApiError)
async def api_error(request: Request, error: ApiError) -> JSONResponse:
    return JSONResponse(ErrorResponse(detail=str(error)).model_dump(), status_code=error.status_code)


@app.exception_handler(RequestValidationError)
async def invalid_request(request: Request, error: RequestValidationError) -> JSONResponse:
    field = error.errors()[0]
    name = str(field["loc"][-1])
    return JSONResponse(ErrorResponse(detail=f"Invalid {name} ({field['msg']})").model_dump(), status_code=400)


@app.exception_handler(ValidationError)
async def invalid_published_data(request: Request, error: ValidationError) -> JSONResponse:
    logger.error("Invalid published data for %s (%s validation errors)", request.url.path, error.error_count())
    return JSONResponse(ErrorResponse(detail="Invalid published data").model_dump(), status_code=503)
