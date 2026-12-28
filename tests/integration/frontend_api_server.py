"""Servidor local de solo lectura para la integración del frontend con FastAPI."""

import os
import secrets
import sys
from pathlib import Path
from typing import Annotated

from fastapi import Depends, HTTPException
from fastapi.security import HTTPAuthorizationCredentials

PROJECT_ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(PROJECT_ROOT))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from local_postgresql import comprobar_conexion_local

comprobar_conexion_local()

PORT = int(os.environ.get("FRONTEND_TEST_API_PORT", "0"))
if not 1 <= PORT <= 65535:
    raise RuntimeError("FRONTEND_TEST_API_PORT debe ser un puerto válido.")

os.environ["FRONTEND_ORIGINS"] = f"http://127.0.0.1:{PORT}"

from app.api.deps import bearer_scheme, usuario_actual
from app.main import app

TEST_ACCESS_TOKEN = "local-frontend-integration-test-token"


def usuario_consultor_de_prueba(
    credentials: Annotated[
        HTTPAuthorizationCredentials | None,
        Depends(bearer_scheme),
    ],
):
    if (
        credentials is None
        or credentials.scheme.lower() != "bearer"
        or not secrets.compare_digest(
            credentials.credentials,
            TEST_ACCESS_TOKEN,
        )
    ):
        raise HTTPException(status_code=401, detail="Token de integración inválido.")
    return {"id": 0, "rol": "consultor"}


app.dependency_overrides[usuario_actual] = usuario_consultor_de_prueba

if __name__ == "__main__":
    import uvicorn

    uvicorn.run(
        app,
        host="127.0.0.1",
        port=PORT,
        log_level="error",
        access_log=False,
    )
