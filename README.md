# programmadeti.ru

Сайт готовых программ для детских центров: городской лагерь и продлёнка. Собран без конструктора:
статические страницы, небольшой сервер на Python (только стандартная библиотека) и админка на поддомене.

## Что где

| Путь | Что это |
|---|---|
| `server.py` | сервер: раздаёт сайт, принимает заявки, API админки |
| `render.py` | собирает главную страницу из наполнения |
| `content/content.json` | стартовое наполнение (используется, пока в админке ничего не сохраняли) |
| `public/` | стили, скрипты, картинки, видео, политика конфиденциальности |
| `admin/` | интерфейс админки |
| `deploy/` | выкладка на сервер: `deploy.sh`, nginx, прод-настройки Docker |
| `scripts/smoke.py` | дымовая проверка сервера |

Всё, что меняется во время работы, лежит в папке состояния (`STATE_DIR`, локально `./state`,
в контейнере том `/state`): наполнение из админки, история его версий, загруженные картинки,
заявки, пароль админки. Выкладка новой версии кода эту папку не трогает.

**Источник правды для наполнения на проде — админка.** Правка `content/content.json` в репозитории
на уже работающий сайт не повлияет.

## Локальный запуск

```bash
python3 server.py
```

Сайт: http://localhost:8080, админка: http://admin.localhost:8080.

Пароль админки (не короче 10 символов):

```bash
python3 server.py set-password
```

Проверка:

```bash
python3 scripts/smoke.py
```

## Заявки

Каждая заявка дописывается в `state/data/leads.jsonl` и видна в админке на вкладке «Заявки».
Пересылка включается переменными окружения (на сервере — файл `~/.programmadeti.env`):

| Канал | Переменные |
|---|---|
| MAX | `MAX_BOT_TOKEN` и `MAX_USER_ID` либо `MAX_CHAT_ID`; `MAX_CA_FILE` — PEM с сертификатами Минцифры |
| Telegram | `TELEGRAM_BOT_TOKEN`, `TELEGRAM_CHAT_ID` |
| Почта | `SMTP_HOST`, `SMTP_PORT`, `SMTP_USER`, `SMTP_PASSWORD`, `LEADS_EMAIL_TO` |

Узнать свой ID в MAX (перед этим напишите боту любое сообщение):

```bash
MAX_BOT_TOKEN=... python3 server.py max-id
```

## Выкладка на сервер

Один раз на сервере (пользователь из группы `docker`):

1. Склонировать репозиторий в `~/programmadeti` и запустить `bash ~/programmadeti/deploy/deploy.sh`.
   Контейнер поднимется на `127.0.0.1:8020`.
2. Направить DNS-записи `programmadeti.ru`, `www` и `admin` на сервер.
3. `sudo bash ~/programmadeti/deploy/install-nginx.sh` — сайт в nginx и сертификат Let's Encrypt.
4. Задать пароль админки:
   `docker compose -p programmadeti -f docker-compose.yml -f deploy/docker-compose.prod.yml exec site python server.py set-password`
5. Добавить в `~/.ssh/authorized_keys` публичный ключ деплоя, привязанный к одной команде:
   `command="bash $HOME/programmadeti/deploy/deploy.sh",no-port-forwarding,no-agent-forwarding,no-X11-forwarding,no-pty ssh-ed25519 AAAA...`
   Приватная половина лежит в секрете репозитория `DEPLOY_SSH_KEY`.

Дальше обновление — кнопкой: Actions → Deploy → Run workflow (только из `main` и только при зелёном CI).
