import os

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.openapi.utils import get_openapi

from app.core.config import cargar_variables_entorno
from app.api.routers.autenticacion import router as autenticacion_router
from app.api.routers.chatbot import router as chatbot_router
from app.api.routers.categorias import (
    admin_categorias_router,
    categorias_router,
)
from app.api.routers.documentos import router as documentos_router
from app.api.routers.usuarios import router as usuarios_router

cargar_variables_entorno()

app = FastAPI()
app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        origin.strip()
        for origin in os.getenv(
            "FRONTEND_ORIGINS",
            "http://localhost:5173,http://127.0.0.1:5173",
        ).split(",")
        if origin.strip()
    ],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)
app.include_router(categorias_router)
app.include_router(admin_categorias_router)
app.include_router(documentos_router)
app.include_router(chatbot_router)
app.include_router(autenticacion_router)
app.include_router(usuarios_router)


@app.get("/health")
def health_check():
    return {"status": "ok"}


def custom_openapi():
    if app.openapi_schema:
        return app.openapi_schema

    schema = get_openapi(
        title=app.title,
        version=app.version,
        routes=app.routes,
        openapi_version="3.0.3",
    )
    request_schema = schema["paths"]["/documentos"]["post"]["requestBody"][
        "content"
    ]["multipart/form-data"]["schema"]
    component_name = request_schema["$ref"].rsplit("/", 1)[-1]
    file_array = schema["components"]["schemas"][component_name]["properties"][
        "archivo"
    ]
    file_array["items"].pop("contentMediaType", None)
    file_array["items"]["format"] = "binary"

    app.openapi_schema = schema
    return app.openapi_schema


app.openapi = custom_openapi
