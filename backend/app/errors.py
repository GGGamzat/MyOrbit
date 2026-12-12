from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException


def error_body(code: str, message: str, field: str | None = None) -> dict:
    return {"error": {"code": code, "message": message, "field": field}}


class AppError(Exception):
    """Ошибка бизнес-логики. Роутеры и сервисы бросают её, формат ответа задаёт обработчик ниже."""

    def __init__(self, code: str, message: str, field: str | None = None, status_code: int = 400):
        super().__init__(message)
        self.code = code
        self.message = message
        self.field = field
        self.status_code = status_code


class DomainValueError(ValueError):
    """Ошибка внутри Pydantic-валидатора, которая несёт свой код и поле."""

    def __init__(self, code: str, message: str, field: str | None = None):
        super().__init__(message)
        self.code = code
        self.message = message
        self.field = field


_PYDANTIC_TYPES = {
    "missing": ("field_required", "Обязательное поле не заполнено"),
    "extra_forbidden": ("unknown_field", "Неизвестное поле в запросе"),
    "json_invalid": ("invalid_json", "Тело запроса не является корректным JSON"),
    "model_attributes_type": ("invalid_body", "Тело запроса должно быть JSON-объектом"),
}

_HTTP_ERRORS = {
    404: ("not_found", "Ресурс не найден"),
    405: ("method_not_allowed", "Метод не поддерживается"),
}

_LOC_PREFIXES = {"body", "query", "path", "header", "cookie"}


def _field_from_loc(loc: tuple) -> str | None:
    parts = [p for p in loc if p not in _LOC_PREFIXES]
    if parts and isinstance(parts[0], str):
        return parts[0]
    return None


async def app_error_handler(request: Request, exc: AppError) -> JSONResponse:
    return JSONResponse(status_code=exc.status_code, content=error_body(exc.code, exc.message, exc.field))


async def validation_error_handler(request: Request, exc: RequestValidationError) -> JSONResponse:
    err = exc.errors()[0]  # клиенту достаточно первой ошибки: так проще показывать в UI
    ctx_error = (err.get("ctx") or {}).get("error")
    if isinstance(ctx_error, DomainValueError):
        content = error_body(ctx_error.code, ctx_error.message, ctx_error.field)
    else:
        code, message = _PYDANTIC_TYPES.get(
            err["type"], ("validation_error", "Некорректное значение поля")
        )
        field = None if code == "invalid_json" else _field_from_loc(err["loc"])
        content = error_body(code, message, field)
    return JSONResponse(status_code=422, content=content)


async def http_error_handler(request: Request, exc: StarletteHTTPException) -> JSONResponse:
    code, message = _HTTP_ERRORS.get(exc.status_code, ("http_error", str(exc.detail)))
    return JSONResponse(status_code=exc.status_code, content=error_body(code, message))


def register_exception_handlers(app: FastAPI) -> None:
    app.add_exception_handler(AppError, app_error_handler)
    app.add_exception_handler(RequestValidationError, validation_error_handler)
    app.add_exception_handler(StarletteHTTPException, http_error_handler)