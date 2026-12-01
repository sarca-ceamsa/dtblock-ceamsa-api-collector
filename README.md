# PlatGDIA CEAMSA API Collector DTBlock

Colector que obtiene datos históricos y de proceso de la API REST MAVAL PPA Online (`GetChartData`) y los persiste en MariaDB. Funciona como alternativa o complemento al colector OPC UA directo, y es totalmente compatible con el **Tag Configurator** para la selección de tags.

---

## 🛠️ Instalación y ejecución local

### 1. Entorno virtual e instalación
```bash
python -m venv .venv
source .venv/bin/activate  # En Linux/macOS
# .venv\Scripts\activate   # En Windows PowerShell

pip install -r src/requirements.txt
```

### 2. Ejecutar el colector
```bash
cd src
python collector.py
```
La interfaz web de monitorización y configuración estará disponible en `http://localhost:7700`.

---

## 🐳 Despliegue con Docker

```bash
docker build -t platgdia-ceamsa-api-collector .
docker run -p 7700:7700 -v collector_data:/app/data --env-file .env platgdia-ceamsa-api-collector
```

---

## ⚙️ Variables de entorno

| Variable | Requerida | Descripción | Valor por defecto |
|---|---|---|---|
| `API_BASE_URL` | Sí | URL base de la API MAVAL PPA Online | `http://ppaonline-api.local/MAVAL.PPAONLINE.API` |
| `TAGS_URL` | Sí | URL del `Tags.json` servido por Tag Configurator | `http://tag_configurator:9000/Tags.json` |
| `API_NUM_STEPS` | No | Resolución temporal (`UnMinuto`, `CincoMinutos`, `UnaHora`...) | `UnMinuto` |
| `SCAN_INTERVAL` | No | Segundos entre ciclos de consulta | `60` |
| `LOOKBACK_SEC` | No | Segundos hacia atrás en el primer arranque | `300` |
| `DB_HOST` | Sí | Host de MariaDB | `mariadb` |
| `DB_USER` | Sí | Usuario de MariaDB | `ceamsa_user` |
| `DB_PASSWORD` | Sí | Contraseña de MariaDB | — |
| `DB_NAME` | No | Nombre de la base de datos | `platgdia_ceamsa` |

---

## 🌐 Puerto expuesto

* `7700`: Interfaz Web y endpoints de estado / configuración.

---

## 🔌 Dependencias

* DTBlock `platgdia-ceamsa-mariadb`: Almacenamiento de lecturas en tabla `opcua_data`.
* DTBlock `platgdia-ceamsa-tag-configurator`: Proveedor del listado activo de tags a recolectar.
