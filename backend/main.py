from contextlib import asynccontextmanager, closing, contextmanager
from io import BytesIO
from pathlib import Path

import psycopg2
from fastapi import FastAPI, HTTPException, Request, Response, UploadFile
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from openpyxl import Workbook
from planning import overview, transition
from psycopg2.extras import RealDictCursor
from pydantic import BaseModel, Field
from sources import gobi, publish, workbook


@contextmanager
def database(year):
    if not 2021 <= year <= 2100:
        raise HTTPException(422, "Ano inválido.")
    with (
        closing(psycopg2.connect("", cursor_factory=RealDictCursor)) as db,
        db,
        db.cursor() as c,
    ):
        c.execute("SELECT pg_advisory_xact_lock(%s)", (year,))
        yield c


@asynccontextmanager
async def startup(app):
    with database(2021) as c:
        c.execute(Path("schema.sql").read_text(encoding="utf8"))
    yield


app = FastAPI(lifespan=startup)


@app.middleware("http")
async def local(request: Request, call_next):
    if request.method != "GET" and request.headers.get("x-nexus") != "desktop":
        return JSONResponse({"detail": "Use o Nexus desktop."}, 403)
    return await call_next(request)


@app.exception_handler(ValueError)
async def invalid(request, exc):
    return JSONResponse({"detail": str(exc)}, 422)


class Command(BaseModel):
    revision: int
    skus: list[str] = Field(default_factory=list)
    values: dict[str, list[float]] = Field(default_factory=dict)
    approve: bool = False


@app.get("/api/cycles/{year}")
def cycle(year: int):
    with database(year) as c:
        return overview(c, year)


@app.post("/api/cycles/{year}")
def advance(year: int, command: Command):
    with database(year) as c:
        transition(c, year, command)
        return overview(c, year)


@app.post("/api/excel/{year}")
def excel(year: int, file: UploadFile):
    content = file.file.read(25 * 1024 * 1024 + 1)
    if len(content) > 25 * 1024 * 1024:
        raise HTTPException(413, "Limite de 25 MiB.")
    try:
        sales, products = workbook(content, year)
    except Exception:  # noqa: BLE001 - reject malformed third-party workbooks before publishing
        raise HTTPException(
            422,
            "Confira a aba Vendas, os cabeçalhos e as quantidades. Use zero para um mês sem vendas.",
        ) from None
    with database(year) as c:
        publish(c, year, sales, products, "Excel")
        return overview(c, year)


@app.post("/api/gobi/{year}/{report}/{month}")
def extract(year: int, report: int, month: int):
    if not 1 <= month <= 12 or not 2021 <= year <= 2100:
        raise HTTPException(422, "Período inválido.")
    try:
        sales, products = gobi(report, year, month)
    except Exception:  # noqa: BLE001 - keep provider diagnostics out of browser responses
        raise HTTPException(
            502,
            "Carga Gobi não concluída. Confira conexão, período e formato. A base anterior foi preservada.",
        ) from None
    with database(year) as c:
        publish(c, year, sales, products, "Gobi")
        return overview(c, year)


@app.get("/modelo.xlsx")
def template():
    book = Workbook()
    sheet = book.active
    sheet.title = "Vendas"
    sheet.append(["SKU", "Produto", "Segmento", "Categoria", *range(1, 13), "Site"])
    for i, name in enumerate(["Arroz integral", "Café torrado", "Aveia em flocos"], 1):
        sheet.append(
            [
                f"EX-{i}",
                name,
                "Exemplo",
                "Mercearia",
                *[i * 100 + m * 5 for m in range(12)],
                50,
            ]
        )
    stream = BytesIO()
    book.save(stream)
    return Response(
        stream.getvalue(),
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": "attachment; filename=modelo.xlsx"},
    )


app.mount("/", StaticFiles(directory="frontend", html=True))
