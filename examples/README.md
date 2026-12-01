# Ejemplos de uso - dtblock-ceamsa-api-collector

Este directorio contiene ejemplos de configuración para el colector en el puerto `7700`.

## Actualizar configuración (`POST /api/config`)
```bash
curl -X POST http://localhost:7700/api/config \
  -H "Content-Type: application/json" \
  -d @examples/config.json
```

## Consultar estado (`GET /api/status`)
```bash
curl http://localhost:7700/api/status
```
