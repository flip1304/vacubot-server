import cv2
import numpy as np
from fastapi import FastAPI, File, UploadFile, Form, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
import uvicorn
import base64
import json
from typing import Optional
from .map_processor import MapProcessor

app = FastAPI(
    title="VacuBot Map Server",
    description="Procesador de mapas de aspiradora Tuya Smart",
    version="1.0.0"
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

processor = MapProcessor()


@app.get("/")
def root():
    return {"status": "VacuBot Map Server activo", "version": "1.0.0"}


@app.get("/health")
def health():
    return {"status": "ok"}


@app.post("/process-map")
async def process_map(
    image: UploadFile = File(..., description="Captura de pantalla del mapa de Tuya Smart"),
    screen_width: int = Form(..., description="Ancho de pantalla del teléfono en píxeles"),
    screen_height: int = Form(..., description="Alto de pantalla del teléfono en píxeles"),
    status_bar_height: Optional[int] = Form(60, description="Alto de la barra de estado en px"),
    nav_bar_height: Optional[int] = Form(120, description="Alto de la barra de navegación en px"),
    map_area_top: Optional[int] = Form(None, description="Coordenada Y superior del mapa (auto si None)"),
    map_area_bottom: Optional[int] = Form(None, description="Coordenada Y inferior del mapa (auto si None)"),
):
    """
    Recibe la captura del mapa de Tuya Smart y devuelve:
    - polygon: lista de puntos [{x, y}] del perímetro del plano
    - base_point: coordenadas del punto 0,0 (base de carga) en el mapa
    - map_bounds: dimensiones del mapa procesado
    - preview_base64: imagen procesada en base64 para previsualización
    """
    if image.content_type not in ["image/jpeg", "image/png", "image/webp"]:
        raise HTTPException(status_code=400, detail="Formato de imagen no soportado. Usa JPEG o PNG.")

    try:
        contents = await image.read()
        img_array = np.frombuffer(contents, dtype=np.uint8)
        img = cv2.imdecode(img_array, cv2.IMREAD_COLOR)

        if img is None:
            raise HTTPException(status_code=400, detail="No se pudo decodificar la imagen.")

        result = processor.process(
            image=img,
            screen_width=screen_width,
            screen_height=screen_height,
            status_bar_height=status_bar_height,
            nav_bar_height=nav_bar_height,
            map_area_top=map_area_top,
            map_area_bottom=map_area_bottom,
        )

        return JSONResponse(content=result)

    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Error procesando el mapa: {str(e)}")


@app.post("/process-map-base64")
async def process_map_base64(body: dict):
    """
    Variante que acepta imagen en base64 (útil para apps móviles que no usan multipart).
    Body: { image_base64, screen_width, screen_height, status_bar_height?, nav_bar_height? }
    """
    try:
        image_data = base64.b64decode(body["image_base64"])
        img_array = np.frombuffer(image_data, dtype=np.uint8)
        img = cv2.imdecode(img_array, cv2.IMREAD_COLOR)

        if img is None:
            raise HTTPException(status_code=400, detail="Imagen base64 inválida.")

        result = processor.process(
            image=img,
            screen_width=body.get("screen_width", img.shape[1]),
            screen_height=body.get("screen_height", img.shape[0]),
            status_bar_height=body.get("status_bar_height", 60),
            nav_bar_height=body.get("nav_bar_height", 120),
            map_area_top=body.get("map_area_top"),
            map_area_bottom=body.get("map_area_bottom"),
        )

        return JSONResponse(content=result)

    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Error: {str(e)}")


if __name__ == "__main__":
    uvicorn.run("app.main:app", host="0.0.0.0", port=8000, reload=True)
