from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app.config import settings
from app.routers import admin, auth, bids, evaluation, files, questions, stats, tenders

app = FastAPI(
    title="Тендерный сервис",
    description="REST API интернет-сервиса для осуществления тендерных операций компании",
    version="1.0.0",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=[o.strip() for o in settings.cors_origins.split(",") if o.strip()],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

for module in (auth, admin, tenders, bids, evaluation, questions, files, stats):
    app.include_router(module.router)

# Русские тексты для типовых ошибок проверки входных данных (Pydantic)
MESSAGES = {
    "missing": "обязательное поле",
    "string_too_short": "слишком короткое значение (минимум {min_length} симв.)",
    "string_too_long": "слишком длинное значение (максимум {max_length} симв.)",
    "greater_than": "значение должно быть больше {gt}",
    "greater_than_equal": "значение должно быть не меньше {ge}",
    "less_than_equal": "значение должно быть не больше {le}",
    "decimal_parsing": "ожидается число",
    "decimal_max_places": "не более {decimal_places} знаков после запятой",
    "int_parsing": "ожидается целое число",
    "datetime_from_date_parsing": "некорректная дата",
    "enum": "недопустимое значение",
}


@app.exception_handler(RequestValidationError)
async def validation_handler(_: Request, exc: RequestValidationError):
    """Возвращает список ошибок вида «поле: описание» на русском языке."""
    errors = []
    for e in exc.errors():
        field = ".".join(str(x) for x in e["loc"][1:]) or "запрос"
        if e["type"] == "value_error":
            text = str(e.get("ctx", {}).get("error", e["msg"]))
            if field == "email":
                text = "некорректный адрес электронной почты"
        else:
            template = MESSAGES.get(e["type"])
            text = template.format(**e.get("ctx", {})) if template else e["msg"]
        errors.append(f"{field}: {text}")
    return JSONResponse(status_code=422, content={"detail": errors})


@app.get("/api/health", tags=["Служебное"])
async def health():
    return {"status": "ok"}
