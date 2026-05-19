# GLPI Cargador Masivo v7 — NOC Internal Tool

## Estructura del proyecto

```
glpi-cargador/
├── backend/
│   ├── main.py           # FastAPI server — endpoints REST
│   ├── glpi_client.py    # Toda la lógica de API GLPI
│   ├── excel_parser.py   # Lectura de Excel + extracción de colores
│   └── config.py         # Carga/guarda config.json
├── frontend/
│   ├── index.html        # UI principal
│   ├── app.js            # Lógica frontend (sin credenciales)
│   └── style.css         # Estilos
├── config.json           # ← EDITAR: URL GLPI + App Token + Entidades
├── requirements.txt
└── start.bat             # Doble clic para arrancar en Windows
```

## Requisitos

- Python 3.10 o superior
- Acceso a red hacia el servidor GLPI

## Instalación y uso

1. Edita `config.json` con la URL y App Token de tu GLPI:
   ```json
   {
     "glpi_url": "http://tu-servidor/glpi",
     "app_token": "TU_APP_TOKEN_AQUI",
     "entities": [...]
   }
   ```

2. Haz doble clic en `start.bat`

3. El navegador abre automáticamente en `http://localhost:8000`

## Cambios en v7

### ✅ Nuevas funcionalidades
- **Serial XTAM VIDEO**: Antes de crear cada ticket, el backend consulta el ticket más reciente del mismo sitio y extrae el campo Serial XTAM VIDEO, que se incluye en el nuevo ticket para que no se pierda.
- **Título en formato correcto**: El título de cada ticket ahora sigue el formato `NOMBRE SITIO // PREDIAGNOSTICO` (tal como se ve en GLPI).
- **Arquitectura Python + FastAPI**: El backend maneja toda la comunicación con GLPI. El frontend solo hace llamadas a `/api/*`.
- **Sin credenciales en el HTML**: El App Token vive en `config.json` en el servidor, nunca se expone al navegador.

### 🏗️ Arquitectura
- `GET /api/config` — devuelve entidades (nunca el app_token)
- `POST /api/connect` — inicia sesión en GLPI
- `GET /api/locations/{entity_id}` — descarga ubicaciones
- `POST /api/parse-excel` — procesa el Excel con openpyxl
- `POST /api/fetch-xtam-serials` — consulta serial XTAM del ticket anterior
- `POST /api/check-duplicates` — verifica duplicados en GLPI
- `POST /api/create-tickets` — crea los tickets

## Nota sobre Serial XTAM VIDEO

El campo `plugin_fields_fieldsticket_serialxtamvideofield` es el nombre que se intenta.
Si el campo tiene un nombre diferente en tu instalación de GLPI, puedes ajustarlo en
`backend/glpi_client.py` buscando la línea que contiene `serialxtamvideofield`.

Para descubrir el nombre exacto del campo, revisa la respuesta de:
```
GET /apirest.php/Ticket/{id_de_un_ticket_con_serial}
```
con el App Token y Session Token en los headers.
