"""
Tests básicos del MapProcessor.
Ejecutar con: python -m pytest tests/ -v
"""
import sys
import os
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import numpy as np
import cv2
from app.map_processor import MapProcessor


def make_fake_map(width=1080, height=1920) -> np.ndarray:
    """
    Crea una imagen de prueba que simula la pantalla de Tuya Smart:
    - Fondo negro (como la app)
    - Un rectángulo claro en el centro simulando el plano del hogar
    """
    img = np.zeros((height, width, 3), dtype=np.uint8)

    # Simular el plano del hogar como un polígono irregular claro
    pts = np.array([
        [220, 300], [860, 300], [860, 500],
        [960, 500], [960, 1400], [120, 1400],
        [120, 600], [220, 600]
    ], dtype=np.int32)

    cv2.fillPoly(img, [pts], (180, 180, 180))
    cv2.polylines(img, [pts], True, (220, 220, 220), 3)

    # Simular la base de carga como un punto más brillante
    cv2.circle(img, (540, 1380), 20, (255, 255, 255), -1)

    return img


def test_processor_returns_polygon():
    processor = MapProcessor()
    img = make_fake_map()

    result = processor.process(
        image=img,
        screen_width=1080,
        screen_height=1920,
        status_bar_height=80,
        nav_bar_height=140,
    )

    assert result["success"] is True
    assert len(result["polygon"]) >= 3
    assert "base_point" in result
    assert "preview_base64" in result
    print(f"  Vértices detectados: {result['vertex_count']}")
    print(f"  Base de carga: {result['base_point']}")


def test_polygon_coordinates_normalized():
    processor = MapProcessor()
    img = make_fake_map()

    result = processor.process(img, 1080, 1920)

    for pt in result["polygon"]:
        assert 0.0 <= pt["x"] <= 1.0, f"x fuera de rango: {pt['x']}"
        assert 0.0 <= pt["y"] <= 1.0, f"y fuera de rango: {pt['y']}"

    assert 0.0 <= result["base_point"]["x"] <= 1.0
    assert 0.0 <= result["base_point"]["y"] <= 1.0


def test_preview_is_valid_base64():
    import base64
    processor = MapProcessor()
    img = make_fake_map()
    result = processor.process(img, 1080, 1920)

    decoded = base64.b64decode(result["preview_base64"])
    assert len(decoded) > 1000, "La previsualización parece vacía"


if __name__ == "__main__":
    print("Ejecutando tests del MapProcessor...\n")
    test_processor_returns_polygon()
    print("  test_processor_returns_polygon: OK")
    test_polygon_coordinates_normalized()
    print("  test_polygon_coordinates_normalized: OK")
    test_preview_is_valid_base64()
    print("  test_preview_is_valid_base64: OK")
    print("\nTodos los tests pasaron.")
