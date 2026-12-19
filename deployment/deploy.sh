# создание сети между двумя контейнерами
docker network create lang-helper-net

# запуск контейнера с nginx, который раздаёт ванильный фронтенд (порт 8444)
docker build -f deployment/Dockerfile_nginx_vanilla -t lang-helper-nginx . && docker run --name lang-helper-nginx --rm --network lang-helper-net -p 8444:8444 lang-helper-nginx

# билд и запуск контейнера с API
docker build -f deployment/Dockerfile_api -t language-helper-api:latest . && docker run --name language-helper-api --rm --network lang-helper-net -p 8000:8000 language-helper-api:latest
