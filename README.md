# VacuBot Map Server

Servidor Python/FastAPI que procesa la captura del mapa de Tuya Smart
y devuelve el polígono del plano junto con la posición de la base de carga (0,0).

---

## Despliegue gratuito en Railway (recomendado)

1. Crear cuenta en https://railway.app
2. Nuevo proyecto → "Deploy from GitHub repo"
3. Conectar este repositorio
4. Railway detecta el `Procfile` automáticamente y despliega
5. En Settings → Networking → Generate Domain (obtienes tu URL pública)

**Variables de entorno en Railway:**
- No son necesarias para el funcionamiento básico
- Opcional: `API_SECRET_TOKEN` para proteger el endpoint

---

## Despliegue gratuito en Render

1. Crear cuenta en https://render.com
2. New → Web Service → conectar repositorio
3. Build Command: `pip install -r requirements.txt`
4. Start Command: `uvicorn app.main:app --host 0.0.0.0 --port $PORT`
5. Render asigna la URL automáticamente

---

## Correr localmente

```bash
# Instalar dependencias
pip install -r requirements.txt

# Iniciar servidor
uvicorn app.main:app --reload --port 8000

# Abrir documentación interactiva
http://localhost:8000/docs
```

---

## Endpoints

### `GET /health`
Verifica que el servidor está activo.

```json
{ "status": "ok" }
```

---

### `POST /process-map`
Recibe la captura de pantalla como `multipart/form-data`.

**Parámetros (form-data):**

| Campo | Tipo | Requerido | Descripción |
|-------|------|-----------|-------------|
| `image` | archivo | ✅ | Captura del mapa (JPEG/PNG) |
| `screen_width` | int | ✅ | Ancho de pantalla del teléfono en px |
| `screen_height` | int | ✅ | Alto de pantalla del teléfono en px |
| `status_bar_height` | int | ❌ | Alto barra de estado (default: 60) |
| `nav_bar_height` | int | ❌ | Alto barra de navegación (default: 120) |
| `map_area_top` | int | ❌ | Y superior del área del mapa (auto si no se envía) |
| `map_area_bottom` | int | ❌ | Y inferior del área del mapa (auto si no se envía) |

**Respuesta exitosa:**

```json
{
  "success": true,
  "polygon": [
    { "x": 0.12, "y": 0.08 },
    { "x": 0.87, "y": 0.08 },
    { "x": 0.87, "y": 0.91 },
    { "x": 0.12, "y": 0.91 }
  ],
  "base_point": { "x": 0.50, "y": 0.88 },
  "map_bounds": {
    "width_px": 1080,
    "height_px": 1420,
    "crop_top": 60
  },
  "polygon_raw_px": [
    { "x": 130, "y": 114 }
  ],
  "base_point_raw_px": { "x": 540, "y": 1250 },
  "preview_base64": "...(imagen JPEG en base64 con polígono dibujado)...",
  "vertex_count": 12
}
```

---

### `POST /process-map-base64`
Variante que acepta JSON con imagen en base64 (más fácil desde Android sin multipart).

**Body JSON:**
```json
{
  "image_base64": "...",
  "screen_width": 1080,
  "screen_height": 2400,
  "status_bar_height": 60,
  "nav_bar_height": 120
}
```

---

## Cómo usar desde la app Android (Kotlin)

```kotlin
// Usando multipart/form-data con OkHttp
val requestBody = MultipartBody.Builder()
    .setType(MultipartBody.FORM)
    .addFormDataPart("image", "map.jpg",
        imageBytes.toRequestBody("image/jpeg".toMediaType()))
    .addFormDataPart("screen_width", screenWidth.toString())
    .addFormDataPart("screen_height", screenHeight.toString())
    .build()

val request = Request.Builder()
    .url("https://tu-servidor.railway.app/process-map")
    .post(requestBody)
    .build()
```

---

## Lógica de detección del punto 0,0 (base de carga)

La aspiradora Tuya, al iniciar el ciclo de mapeo:
1. Sale de la base retrocediendo 15–20 cm
2. Gira 180 grados para comenzar el mapeo

El servidor detecta la base de carga buscando el punto del polígono que esté:
- En el tercio inferior del mapa (mayor coordenada Y)
- Más cercano al centro horizontal

Esto coincide con el comportamiento típico donde la base está contra una pared
y en zona central para tener alcance en ambas direcciones.
