#!/bin/bash
# Smoke test: verifica que el contenedor arranca y responde en el puerto 7700
IMAGE="sarcaceamsa/platgdia-ceamsa-api-collector:latest"
CONTAINER="ceamsa-api-collector-smoke"

docker run -d --name $CONTAINER \
  -p 7701:7700 \
  -e API_BASE_URL="http://localhost:9999" \
  -e TAGS_URL="http://localhost:9000/Tags.json" \
  -e DB_HOST=localhost \
  -e DB_USER=ceamsa_user \
  -e DB_PASSWORD=test \
  -e DB_NAME=platgdia_ceamsa \
  $IMAGE

sleep 5

STATUS=$(docker inspect -f '{{.State.Status}}' $CONTAINER)
echo "Estado del contenedor: $STATUS"

# Verificar que responde en /
HTTP=$(curl -s -o /dev/null -w "%{http_code}" http://localhost:7701/)
echo "HTTP response: $HTTP"

docker stop $CONTAINER && docker rm $CONTAINER

[ "$STATUS" = "running" ] && [ "$HTTP" = "200" ] && echo "SMOKE TEST: OK" && exit 0
echo "SMOKE TEST: FALLIDO" && exit 1
