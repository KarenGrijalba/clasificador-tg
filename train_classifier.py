"""CLI para analizar umbrales OOF y entrenar el modelo final."""

import argparse
import json

from app.services.entrenamiento_clasificador_service import (
    RUTA_ANALISIS_UMBRAL,
    RUTA_MANIFIESTO_PARTICION,
    analizar_umbral_oof,
    entrenar_artefacto_final,
    guardar_manifiesto_particion,
    obtener_documentos_entrenamiento,
)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("accion", choices=("analizar", "entrenar"))
    parser.add_argument("--semilla", type=int, default=42)
    parser.add_argument("--umbral-revision", type=float)
    argumentos = parser.parse_args()

    documentos = obtener_documentos_entrenamiento()
    if argumentos.accion == "analizar":
        manifiesto = guardar_manifiesto_particion(
            documentos,
            semilla=argumentos.semilla,
        )
        analisis = analizar_umbral_oof(documentos, manifiesto)
        RUTA_ANALISIS_UMBRAL.parent.mkdir(parents=True, exist_ok=True)
        RUTA_ANALISIS_UMBRAL.write_text(
            json.dumps(analisis, ensure_ascii=False, indent=2) + "\n",
            encoding="utf-8",
        )
        print(json.dumps({
            "manifiesto": str(RUTA_MANIFIESTO_PARTICION),
            "analisis": str(RUTA_ANALISIS_UMBRAL),
            "metricas_promedio_por_umbral": (
                analisis["metricas_promedio_por_umbral"]
            ),
        }, ensure_ascii=False, indent=2))
        return

    if argumentos.umbral_revision is None:
        parser.error("--umbral-revision es obligatorio para entrenar")
    manifiesto = json.loads(
        RUTA_MANIFIESTO_PARTICION.read_text(encoding="utf-8")
    )
    resultado = entrenar_artefacto_final(
        documentos,
        manifiesto,
        argumentos.umbral_revision,
    )
    print(json.dumps(resultado, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
