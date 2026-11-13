from fastapi import FastAPI
from fastapi.openapi.utils import get_openapi

from app.api.routers.documentos import router as documentos_router
from app.api.routers.experimentos import router as experimentos_router

app = FastAPI()
app.include_router(documentos_router)
app.include_router(experimentos_router)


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
