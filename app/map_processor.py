import cv2
import numpy as np
import base64
from typing import Optional
import math


class MapProcessor:
    """
    Procesa la captura de pantalla del mapa de Tuya Smart y extrae:
    1. El polígono del plano (perímetro del hogar)
    2. El punto base de carga (0,0) calculado desde el inicio del ciclo
    """

    def process(
        self,
        image: np.ndarray,
        screen_width: int,
        screen_height: int,
        status_bar_height: int = 60,
        nav_bar_height: int = 120,
        map_area_top: Optional[int] = None,
        map_area_bottom: Optional[int] = None,
    ) -> dict:

        # 1. Recortar la región del mapa
        cropped = self._crop_map_region(
            image, screen_width, screen_height,
            status_bar_height, nav_bar_height,
            map_area_top, map_area_bottom
        )

        # 2. Preprocesar para detección de bordes
        preprocessed = self._preprocess(cropped)

        # 3. Detectar bordes con Canny
        edges = self._detect_edges(preprocessed)

        # 4. Encontrar el contorno principal del plano
        polygon = self._find_floor_polygon(edges, cropped)

        # 5. Calcular el punto base de carga (0,0)
        base_point = self._calculate_base_point(polygon, cropped)

        # 6. Normalizar coordenadas del polígono al rango [0,1]
        norm_polygon = self._normalize_polygon(polygon, cropped.shape)

        # 7. Generar imagen de previsualización
        preview = self._generate_preview(cropped, polygon, base_point)
        preview_b64 = self._to_base64(preview)

        map_h, map_w = cropped.shape[:2]

        return {
            "success": True,
            "polygon": norm_polygon,
            "base_point": {
                "x": round(base_point[0] / map_w, 4),
                "y": round(base_point[1] / map_h, 4),
            },
            "map_bounds": {
                "width_px": map_w,
                "height_px": map_h,
                "crop_top": map_area_top or status_bar_height,
            },
            "polygon_raw_px": [{"x": int(p[0]), "y": int(p[1])} for p in polygon],
            "base_point_raw_px": {"x": int(base_point[0]), "y": int(base_point[1])},
            "preview_base64": preview_b64,
            "vertex_count": len(polygon),
        }

    def _crop_map_region(
        self, img, screen_w, screen_h,
        status_bar_h, nav_bar_h,
        map_top, map_bottom
    ) -> np.ndarray:
        """
        Recorta la región exacta donde está el mapa, eliminando
        barras de estado, navegación y controles de Tuya Smart.
        """
        img_h, img_w = img.shape[:2]

        # Calcular factor de escala si la imagen tiene diferente resolución a la pantalla
        scale_x = img_w / screen_w
        scale_y = img_h / screen_h

        top = int((map_top if map_top else status_bar_h) * scale_y)
        bottom = int((map_bottom if map_bottom else screen_h - nav_bar_h) * scale_y)
        bottom = min(bottom, img_h)

        return img[top:bottom, 0:img_w]

    def _preprocess(self, img: np.ndarray) -> np.ndarray:
        """
        Preprocesa la imagen para mejorar la detección del mapa.
        El mapa de Tuya tiene fondo oscuro con el plano en color claro/gris.
        """
        gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)

        # Aumentar contraste
        clahe = cv2.createCLAHE(clipLimit=2.0, tileGridSize=(8, 8))
        enhanced = clahe.apply(gray)

        # Suavizar ruido
        blurred = cv2.GaussianBlur(enhanced, (5, 5), 0)

        return blurred

    def _detect_edges(self, gray: np.ndarray) -> np.ndarray:
        """
        Detecta los bordes del plano usando Canny con umbrales adaptativos.
        """
        median_val = float(np.median(gray))
        sigma = 0.33
        lower = int(max(0, (1.0 - sigma) * median_val))
        upper = int(min(255, (1.0 + sigma) * median_val))

        edges = cv2.Canny(gray, lower, upper)

        # Dilatar para cerrar pequeños huecos en los bordes
        kernel = cv2.getStructuringElement(cv2.MORPH_RECT, (3, 3))
        edges = cv2.dilate(edges, kernel, iterations=2)
        edges = cv2.erode(edges, kernel, iterations=1)

        return edges

    def _find_floor_polygon(self, edges: np.ndarray, original: np.ndarray) -> list:
        """
        Encuentra el contorno principal del plano y lo simplifica con
        el algoritmo Douglas-Peucker para obtener un polígono limpio.
        """
        contours, _ = cv2.findContours(edges, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)

        if not contours:
            h, w = original.shape[:2]
            return [(0, 0), (w, 0), (w, h), (0, h)]

        # Tomar el contorno de mayor área (el plano del hogar)
        main_contour = max(contours, key=cv2.contourArea)

        # Simplificar con Douglas-Peucker
        perimeter = cv2.arcLength(main_contour, True)
        epsilon = 0.008 * perimeter
        approx = cv2.approxPolyDP(main_contour, epsilon, True)

        polygon = [(int(pt[0][0]), int(pt[0][1])) for pt in approx]

        # Si quedaron muy pocos puntos, bajar epsilon
        if len(polygon) < 4:
            epsilon = 0.003 * perimeter
            approx = cv2.approxPolyDP(main_contour, epsilon, True)
            polygon = [(int(pt[0][0]), int(pt[0][1])) for pt in approx]

        return polygon

    def _calculate_base_point(self, polygon: list, img: np.ndarray) -> tuple:
        """
        Calcula la posición de la base de carga (punto 0,0).

        La aspiradora Tuya al iniciar:
          1. Sale de la base retrocediendo 15-20 cm
          2. Gira 180 grados

        Esto significa que la base de carga está cerca del punto donde
        la aspiradora empieza a mapear, típicamente en el borde inferior
        del mapa, hacia el centro.

        Estrategia: buscar el punto más bajo del polígono (mayor Y)
        que esté cerca del centro horizontal, ya que las bases de carga
        suelen estar contra una pared y en zona central accesible.
        """
        if not polygon:
            h, w = img.shape[:2]
            return (w // 2, h - 20)

        img_h, img_w = img.shape[:2]
        center_x = img_w // 2

        # Filtrar puntos en el tercio inferior del mapa
        lower_third_y = img_h * 0.6
        lower_points = [(x, y) for x, y in polygon if y > lower_third_y]

        if lower_points:
            # Entre los puntos inferiores, tomar el más cercano al centro
            base = min(lower_points, key=lambda p: abs(p[0] - center_x))
        else:
            # Fallback: punto más bajo del polígono
            base = max(polygon, key=lambda p: p[1])

        return base

    def _normalize_polygon(self, polygon: list, shape: tuple) -> list:
        """
        Normaliza las coordenadas del polígono al rango [0, 1]
        para que sean independientes de la resolución.
        """
        h, w = shape[:2]
        return [
            {"x": round(x / w, 4), "y": round(y / h, 4)}
            for x, y in polygon
        ]

    def _generate_preview(
        self, img: np.ndarray, polygon: list, base_point: tuple
    ) -> np.ndarray:
        """
        Genera una imagen de previsualización con el polígono y la base marcados.
        """
        preview = img.copy()

        if polygon and len(polygon) >= 3:
            pts = np.array(polygon, dtype=np.int32)
            # Dibujar polígono en verde
            cv2.polylines(preview, [pts], isClosed=True, color=(0, 220, 120), thickness=2)
            # Relleno semitransparente
            overlay = preview.copy()
            cv2.fillPoly(overlay, [pts], color=(0, 180, 100))
            cv2.addWeighted(overlay, 0.15, preview, 0.85, 0, preview)

        # Marcar base de carga
        bx, by = int(base_point[0]), int(base_point[1])
        cv2.circle(preview, (bx, by), 14, (255, 255, 255), -1)
        cv2.circle(preview, (bx, by), 14, (0, 150, 80), 2)
        cv2.circle(preview, (bx, by), 6, (0, 200, 100), -1)

        # Etiqueta "BASE 0,0"
        cv2.putText(
            preview, "BASE 0,0",
            (bx + 18, by + 5),
            cv2.FONT_HERSHEY_SIMPLEX, 0.45,
            (0, 220, 120), 1, cv2.LINE_AA
        )

        return preview

    def _to_base64(self, img: np.ndarray) -> str:
        """Convierte imagen OpenCV a string base64 (JPEG)."""
        _, buffer = cv2.imencode(".jpg", img, [cv2.IMWRITE_JPEG_QUALITY, 85])
        return base64.b64encode(buffer).decode("utf-8")
