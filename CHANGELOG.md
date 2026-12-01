# Changelog

Todos los cambios relevantes de este DTBlock se documentan en este fichero siguiendo [Keep a Changelog](https://keepachangelog.com/es-ES/1.1.0/) y [Versionado Semántico](https://semver.org/lang/es/).

## [1.0.0] - 2026-12-01

### Añadido
- Plantilla de variables de entorno `.env.example` y exclusión de `.env` en `.gitignore`.
- Documentación de interfaces REST en `docs/openapi.yaml` y esquema JSON en `docs/schemas/collector_config.schema.json`.
- Ejemplos de configuración en `examples/`.
- Pipeline de validación CI en `.github/workflows/ci.yml`.
- Plantilla común de incidencias en `.github/ISSUE_TEMPLATE/bug_report.md`.

### Cambiado
- Sustitución de etiqueta `:latest` por `:1.0.0` en `manifest.json`.
- Ejecución del contenedor con usuario no-root (`appuser`) en `Dockerfile`.
- Eliminación de IP interna y credenciales por defecto en `manifest.json` y `src/collector.py`.

### Eliminado
- Eliminado fichero `.env` del control de versiones.
