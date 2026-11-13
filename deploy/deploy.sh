#!/usr/bin/env bash
# Выкладка/обновление сайта programmadeti.ru — БЕЗ sudo, от пользователя из группы docker.
#   bash ~/programmadeti/deploy/deploy.sh      (обновляет до main и перезапускает контейнер)
#   SITE=new1 bash ~/programmadeti-new1/deploy/deploy.sh   (предпросмотр: ветка redesign -> new1.programmadeti.ru)
# nginx и сертификат ставятся один раз отдельно: sudo bash ~/programmadeti/deploy/install-nginx.sh
# Наполнение из админки, загруженные картинки и заявки лежат в docker-томе и выкладкой не затрагиваются.
set -euo pipefail

# Всё тело в { … }: bash разбирает блок целиком до выполнения, поэтому git reset ниже,
# переписывающий этот же файл, не ломает уже запущенный скрипт.
{

# Репозиторий приватный: сервер читает его отдельным ключом ~/.ssh/programmadeti_repo,
# публичная половина которого добавлена в репозиторий как deploy key только на чтение.
REPO=git@github.com:Douk771/programmadeti.git
REPO_KEY=${REPO_KEY:-$HOME/.ssh/programmadeti_repo}
[ -f "$REPO_KEY" ] || { echo "нет ключа $REPO_KEY для чтения репозитория (см. README, раздел «Выкладка»)"; exit 1; }
export GIT_SSH_COMMAND="ssh -i $REPO_KEY -o IdentitiesOnly=yes -o StrictHostKeyChecking=accept-new"
# SITE выбирает экземпляр. По умолчанию — боевой сайт. SITE=new1 — предпросмотр редизайна
# на new1.programmadeti.ru: своя папка, свой контейнер, свой порт и свой том состояния,
# боевой сайт и его наполнение не затрагиваются.
case "${SITE:-prod}" in
  prod) BRANCH=${BRANCH:-main};     DIR=${DIR:-$HOME/programmadeti};      PROJECT=programmadeti;      PORT=8020; OVERRIDE=deploy/docker-compose.prod.yml ;;
  new1) BRANCH=${BRANCH:-redesign}; DIR=${DIR:-$HOME/programmadeti-new1}; PROJECT=programmadeti-new1; PORT=8021; OVERRIDE=deploy/docker-compose.new1.yml ;;
  *) echo "неизвестный экземпляр SITE=$SITE (есть prod и new1)"; exit 1 ;;
esac

if [ -d "$DIR/.git" ]; then
  git -C "$DIR" fetch --quiet origin "$BRANCH"
  git -C "$DIR" checkout --quiet "$BRANCH"
  git -C "$DIR" reset --quiet --hard "origin/$BRANCH"
else
  git clone --quiet --branch "$BRANCH" "$REPO" "$DIR"
fi

cd "$DIR"
COMPOSE=(docker compose -p "$PROJECT" -f docker-compose.yml -f "$OVERRIDE")
REV=$(git rev-parse HEAD)
STAMP="$HOME/.$PROJECT-deployed"

# Код не менялся и контейнер жив — пересборка не нужна.
if [ "$(cat "$STAMP" 2>/dev/null)" = "$REV" ] && curl -sf "http://127.0.0.1:$PORT/api/health" >/dev/null; then
  echo "уже развёрнута эта версия ($(git rev-parse --short HEAD)), пересборка не нужна"
  exit 0
fi

getent hosts auth.docker.io registry-1.docker.io >/dev/null 2>&1 || true
built=0
for attempt in 1 2 3; do
  if "${COMPOSE[@]}" build; then built=1; break; fi
  echo "сборка не удалась (попытка $attempt из 3), повтор через 15 с"
  sleep 15
  getent hosts auth.docker.io registry-1.docker.io >/dev/null 2>&1 || true
done
[ "$built" -eq 1 ] || { echo "образ не собрался"; exit 1; }
"${COMPOSE[@]}" up -d
for _ in $(seq 1 30); do
  curl -sf "http://127.0.0.1:$PORT/api/health" >/dev/null && break
  sleep 2
done
if ! curl -sf "http://127.0.0.1:$PORT/api/health" >/dev/null; then
  echo "сервис не поднялся"
  "${COMPOSE[@]}" logs --tail 50
  exit 1
fi
echo "$REV" > "$STAMP"
echo "контейнер работает: http://127.0.0.1:$PORT ($(git rev-parse --short HEAD))"
exit 0
}
