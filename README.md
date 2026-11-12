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

Репозиторий приватный, поэтому ключей два, и оба — только под одну задачу:

- **ключ чтения репозитория** живёт на сервере (`~/.ssh/programmadeti_repo`), его публичная половина
  добавлена в репозиторий как deploy key без права записи;
- **ключ деплоя** живёт в секрете `DEPLOY_SSH_KEY`, его публичная половина лежит на сервере
  в `authorized_keys` и разрешает запуск одной команды — `deploy.sh`.

Один раз на сервере (пользователь из группы `docker`):

1. Создать ключ чтения и показать его публичную половину:

   ```bash
   ssh-keygen -t ed25519 -N "" -C "programmadeti-repo-read" -f ~/.ssh/programmadeti_repo && cat ~/.ssh/programmadeti_repo.pub
   ```

   Строку из вывода добавить в репозиторий: Settings → Deploy keys → Add deploy key, галочку
   «Allow write access» не ставить.
2. Склонировать и запустить (контейнер поднимется на `127.0.0.1:8020`):

   ```bash
   GIT_SSH_COMMAND="ssh -i ~/.ssh/programmadeti_repo -o IdentitiesOnly=yes" git clone git@github.com:Douk771/programmadeti.git ~/programmadeti && bash ~/programmadeti/deploy/deploy.sh
   ```

3. Направить DNS-записи `programmadeti.ru`, `www` и `admin` на сервер.
4. `sudo bash ~/programmadeti/deploy/install-nginx.sh` — сайт в nginx и сертификат Let's Encrypt.
5. Задать пароль админки:

   ```bash
   cd ~/programmadeti && docker compose -p programmadeti -f docker-compose.yml -f deploy/docker-compose.prod.yml exec site python server.py set-password
   ```

6. Добавить в `~/.ssh/authorized_keys` публичный ключ деплоя одной строкой:

   ```
   command="bash $HOME/programmadeti/deploy/deploy.sh",no-port-forwarding,no-agent-forwarding,no-X11-forwarding,no-pty ssh-ed25519 AAAA... programmadeti-deploy
   ```

Дальше обновление — кнопкой: Actions → Deploy → Run workflow (только из `main` и только при зелёном CI).
