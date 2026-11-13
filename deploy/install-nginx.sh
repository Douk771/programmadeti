#!/usr/bin/env bash
# Один раз: сайт programmadeti.ru и админка admin.programmadeti.ru в nginx + сертификат Let's Encrypt.
# Запуск: sudo bash install-nginx.sh
# До запуска DNS-записи programmadeti.ru, www и admin должны указывать на этот сервер,
# иначе certbot не выдаст сертификат. Существующие сайты nginx не трогаются.
set -euo pipefail

# Без аргумента — боевой сайт. «sudo bash install-nginx.sh new1» — предпросмотр new1.programmadeti.ru
# (ставится после боевого: использует его зону ограничения частоты запросов).
case "${1:-prod}" in
  prod) DOMAIN=programmadeti.ru;      CERT_DOMAINS=(-d programmadeti.ru -d www.programmadeti.ru -d admin.programmadeti.ru) ;;
  new1) DOMAIN=new1.programmadeti.ru; CERT_DOMAINS=(-d new1.programmadeti.ru) ;;
  *) echo "неизвестный сайт: $1 (есть prod и new1)"; exit 1 ;;
esac
SRC="$(cd "$(dirname "$0")" && pwd)/nginx/$DOMAIN.conf"
DST="/etc/nginx/sites-available/$DOMAIN.conf"

[ "$(id -u)" -eq 0 ] || { echo "запустите через sudo"; exit 1; }

# Конфиг ставится, только если его ещё нет: после certbot в нём HTTPS-блок,
# и перезапись сломала бы сертификат.
LINK="/etc/nginx/sites-enabled/$DOMAIN.conf"
if [ ! -e "$DST" ]; then
  install -m 644 "$SRC" "$DST"
  ln -sf "$DST" "$LINK"
fi
# если конфиг не проходит проверку — отключаем только этот сайт, чтобы не сломать соседние
if ! nginx -t; then
  rm -f "$LINK"
  echo "конфиг $DOMAIN не прошёл nginx -t, сайт отключён, остальные сайты не тронуты"
  exit 1
fi
systemctl reload nginx

if [ ! -d "/etc/letsencrypt/live/$DOMAIN" ]; then
  command -v certbot >/dev/null || apt-get install -y certbot python3-certbot-nginx
  certbot --nginx --non-interactive --agree-tos --register-unsafely-without-email --redirect \
    "${CERT_DOMAINS[@]}"
fi
echo "готово: https://$DOMAIN"
