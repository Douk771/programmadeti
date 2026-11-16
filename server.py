#!/usr/bin/env python3
"""Сервер сайта programmadeti.ru: раздаёт папку public/ и принимает заявки с форм.

Запуск:  python3 server.py            (по умолчанию http://127.0.0.1:8080)

Всё изменяемое лежит в папке состояния (STATE_DIR, по умолчанию ./state): наполнение из админки,
загруженные картинки, заявки (data/leads.jsonl), пароль админки. Наружу из неё раздаются только
uploads/ и собранная главная страница.
Дополнительно заявку можно пересылать — включается переменными окружения:

  MAX:       MAX_BOT_TOKEN и MAX_USER_ID (личка) или MAX_CHAT_ID (группа),
             MAX_CA_FILE — путь к PEM с сертификатами Минцифры (корневой + выпускающий),
             нужен, если на сервере они не установлены в систему.
             Узнать свой ID:  MAX_BOT_TOKEN=... python3 server.py max-id
             (перед этим напишите боту любое сообщение)
  Telegram:  TELEGRAM_BOT_TOKEN, TELEGRAM_CHAT_ID
  Почта:     SMTP_HOST, SMTP_PORT (465), SMTP_USER, SMTP_PASSWORD, LEADS_EMAIL_TO

Прочее:      HOST (127.0.0.1), PORT (8080), STATE_DIR (./state)

Админка открывается на поддомене admin.<домен> (локально: http://admin.localhost:8080).
Другой адрес админки задаётся переменной ADMIN_HOST. Пароль задаётся командой:

  python3 server.py set-password
"""
import getpass
import gzip
import hashlib
import hmac
import json
import mimetypes
import os
import posixpath
import re
import secrets
import smtplib
import ssl
import sys
import threading
import time
import urllib.parse
import urllib.request
from email.message import EmailMessage
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer

ROOT = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, ROOT)
import render  # noqa: E402

PUBLIC = os.path.join(ROOT, "public")
ADMIN_DIR = os.path.join(ROOT, "admin")
STATE = render.STATE                      # задаётся переменной STATE_DIR, по умолчанию ./state
DATA = os.path.join(STATE, "data")
LEADS = os.path.join(DATA, "leads.jsonl")
ADMIN_FILE = os.path.join(DATA, "admin.json")
CONTENT_FILE = render.CONTENT
HISTORY_DIR = os.path.join(STATE, "history")
UPLOADS = os.path.join(STATE, "uploads")
GENERATED = os.path.dirname(render.INDEX)

MAX_CONTENT = 1_000_000    # байт JSON с наполнением
MAX_UPLOAD = 6_000_000     # байт на одну картинку
SESSION_TTL = 12 * 3600
HISTORY_KEEP = 30
PBKDF2_ROUNDS = 310_000
_sessions = {}

MAX_BODY = 10_000          # байт
MAX_FIELDS = 15
MAX_VALUE = 500            # символов в одном поле
RATE_LIMIT = 5             # заявок с одного IP
RATE_WINDOW = 600          # за столько секунд

_lock = threading.Lock()
_hits = {}


def rate_ok(ip):
    now = time.time()
    with _lock:
        recent = [t for t in _hits.get(ip, []) if now - t < RATE_WINDOW]
        if len(recent) >= RATE_LIMIT:
            _hits[ip] = recent
            return False
        recent.append(now)
        _hits[ip] = recent
        return True


def clean(value, limit=MAX_VALUE):
    return " ".join(str(value).split())[:limit]


def parse_lead(raw):
    """Возвращает (lead, error). lead = None и error = None означает «тихо отбросить» (бот)."""
    try:
        body = json.loads(raw.decode("utf-8"))
    except (ValueError, UnicodeDecodeError):
        return None, "bad json"
    if not isinstance(body, dict) or not isinstance(body.get("fields"), dict):
        return None, "bad payload"
    if body.get("website"):            # поле-ловушка, человек его не видит
        return None, None
    fields = {}
    for k, v in list(body["fields"].items())[:MAX_FIELDS]:
        if isinstance(v, (str, int, float)) and clean(v):
            fields[clean(k, 60)] = clean(v)
    phone = "".join(ch for ch in fields.get("Телефон", "") if ch.isdigit())
    if not 10 <= len(phone) <= 15:
        return None, "phone required"
    return {
        "time": time.strftime("%Y-%m-%d %H:%M:%S"),
        "form": clean(body.get("form", "Заявка"), 100),
        "fields": fields,
        "page": clean(body.get("page", ""), 300),
    }, None


def lead_text(lead):
    lines = ["Новая заявка с сайта: " + lead["form"], ""]
    lines += ["%s: %s" % (k, v) for k, v in lead["fields"].items()]
    lines += ["", lead["time"]]
    return "\n".join(lines)


MAX_API = "https://platform-api2.max.ru"


def max_request(method, path, payload=None):
    token = os.environ["MAX_BOT_TOKEN"]
    ctx = ssl.create_default_context()
    ca = os.environ.get("MAX_CA_FILE")
    if ca:
        ctx.load_verify_locations(cafile=ca)
    req = urllib.request.Request(
        MAX_API + path, method=method,
        data=json.dumps(payload).encode("utf-8") if payload is not None else None,
        headers={"Authorization": token, "Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=40, context=ctx) as r:
        return json.loads(r.read().decode("utf-8"))


def notify_max(lead):
    if not os.environ.get("MAX_BOT_TOKEN"):
        return
    user, chat = os.environ.get("MAX_USER_ID"), os.environ.get("MAX_CHAT_ID")
    if not (user or chat):
        return
    query = urllib.parse.urlencode({"user_id": user} if user else {"chat_id": chat})
    max_request("POST", "/messages?" + query, {"text": lead_text(lead)[:4000]})


def max_print_ids():
    """Показывает, кто писал боту: из этих ID берётся MAX_USER_ID или MAX_CHAT_ID."""
    data = max_request("GET", "/updates?timeout=20")
    updates = data.get("updates", [])
    if not updates:
        print("Новых сообщений нет. Напишите боту в MAX и запустите команду ещё раз.")
    for u in updates:
        msg = u.get("message") or {}
        sender, recipient = msg.get("sender") or {}, msg.get("recipient") or {}
        print("от: %s  user_id=%s  chat_id=%s  тип чата=%s" % (
            sender.get("name"), sender.get("user_id"), recipient.get("chat_id"), recipient.get("chat_type")))


def notify_telegram(lead):
    token, chat = os.environ.get("TELEGRAM_BOT_TOKEN"), os.environ.get("TELEGRAM_CHAT_ID")
    if not (token and chat):
        return
    data = urllib.parse.urlencode({"chat_id": chat, "text": lead_text(lead)}).encode()
    urllib.request.urlopen("https://api.telegram.org/bot%s/sendMessage" % token, data, timeout=10).read()


def notify_email(lead):
    host, to = os.environ.get("SMTP_HOST"), os.environ.get("LEADS_EMAIL_TO")
    user, password = os.environ.get("SMTP_USER"), os.environ.get("SMTP_PASSWORD")
    if not (host and to and user and password):
        return
    msg = EmailMessage()
    msg["Subject"] = "Заявка с сайта: " + lead["form"]
    msg["From"] = user
    msg["To"] = to
    msg.set_content(lead_text(lead))
    port = int(os.environ.get("SMTP_PORT", "465"))
    with smtplib.SMTP_SSL(host, port, context=ssl.create_default_context(), timeout=15) as s:
        s.login(user, password)
        s.send_message(msg)


def notify(lead):
    for fn in (notify_max, notify_telegram, notify_email):
        try:
            fn(lead)
        except Exception as e:  # заявка уже сохранена в файл, сбой пересылки не должен её терять
            print("notify failed (%s): %s" % (fn.__name__, e), file=sys.stderr)


# ---------------------------------------------------------------- админка

def hash_password(password, salt=None, rounds=PBKDF2_ROUNDS):
    salt = salt or secrets.token_hex(16)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), bytes.fromhex(salt), rounds).hex()
    return {"salt": salt, "hash": digest, "rounds": rounds}


def password_ok(password):
    try:
        with open(ADMIN_FILE, encoding="utf-8") as f:
            saved = json.load(f)
    except (OSError, ValueError):
        return False
    probe = hash_password(password, saved["salt"], saved["rounds"])
    return hmac.compare_digest(probe["hash"], saved["hash"])


def set_password():
    first = getpass.getpass("Новый пароль админки (не короче 10 символов): ") if sys.stdin.isatty() else sys.stdin.readline().rstrip("\n")
    if len(first) < 10:
        sys.exit("Пароль слишком короткий.")
    if sys.stdin.isatty() and getpass.getpass("Ещё раз: ") != first:
        sys.exit("Пароли не совпали.")
    os.makedirs(DATA, exist_ok=True)
    with open(ADMIN_FILE, "w", encoding="utf-8") as f:
        json.dump(hash_password(first), f)
    os.chmod(ADMIN_FILE, 0o600)
    print("Пароль сохранён.")


PATH_KEYS = {"image", "detail_image", "thumb", "full", "video"}
URL_KEYS = {"instagram", "whatsapp", "telegram", "telegram_channel", "max"}
PATH_RE = re.compile(r"^(assets|uploads)/[A-Za-z0-9._/-]+$")
ID_RE = re.compile(r"^[a-z0-9-]{1,40}$")


class Invalid(Exception):
    pass


def check_tree(node, key="", depth=0):
    """Только словари, списки, строки, числа и логические значения разумного размера."""
    if depth > 8:
        raise Invalid("слишком глубокая вложенность")
    if isinstance(node, dict):
        if len(node) > 60:
            raise Invalid("слишком много полей")
        for k, v in node.items():
            if not isinstance(k, str) or len(k) > 60:
                raise Invalid("недопустимое имя поля")
            check_tree(v, k, depth + 1)
    elif isinstance(node, list):
        if len(node) > 300:
            raise Invalid("слишком длинный список")
        for v in node:
            check_tree(v, key, depth + 1)
    elif isinstance(node, str):
        if len(node) > 20_000:
            raise Invalid("слишком длинный текст в поле «%s»" % key)
        if key in PATH_KEYS and node and (not PATH_RE.match(node) or ".." in node):
            raise Invalid("недопустимый путь к файлу в поле «%s»" % key)
        if key in URL_KEYS and node and not node.startswith("https://"):
            raise Invalid("ссылка в поле «%s» должна начинаться с https://" % key)
        if key == "map_script" and node and not node.startswith("https://api-maps.yandex.ru/"):
            raise Invalid("карта должна быть ссылкой на api-maps.yandex.ru")
    elif not isinstance(node, (bool, int, float)) and node is not None:
        raise Invalid("недопустимый тип данных")


def validate_content(new, old):
    if not isinstance(new, dict):
        raise Invalid("ожидался объект")
    new.pop("ui", None)
    check_tree(new)
    new["ui"] = old["ui"]                      # служебные значки из админки не меняются
    seen = set()
    for group, prefix in ((new["lager"]["programs"], "p"), (new["prodlenka"]["months"], "m")):
        for item in group:
            if not str(item.get("title", "")).strip():
                raise Invalid("у карточки не заполнено название")
            if not item.get("image"):
                raise Invalid("у карточки «%s» нет картинки" % item["title"])
            if not ID_RE.match(str(item.get("id", ""))) or item["id"] in seen:
                item["id"] = prefix + secrets.token_hex(4)
            seen.add(item["id"])
    render.render(new)                         # если данных не хватает, упадёт здесь, а не на сайте
    return new


def save_content(new):
    os.makedirs(HISTORY_DIR, exist_ok=True)
    with _lock:
        if os.path.exists(CONTENT_FILE):
            stamp = time.strftime("%Y%m%d-%H%M%S")
            with open(CONTENT_FILE, "rb") as src, open(os.path.join(HISTORY_DIR, "content-%s.json" % stamp), "wb") as dst:
                dst.write(src.read())
            for old in sorted(os.listdir(HISTORY_DIR))[:-HISTORY_KEEP]:
                os.remove(os.path.join(HISTORY_DIR, old))
        tmp = CONTENT_FILE + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(new, f, ensure_ascii=False, indent=1)
        os.replace(tmp, CONTENT_FILE)
        render.render_to_file(new)


IMAGE_TYPES = {b"\xff\xd8\xff": "jpg", b"\x89PNG\r\n\x1a\n": "png"}


def image_ext(data):
    for magic, ext in IMAGE_TYPES.items():
        if data.startswith(magic):
            return ext
    if data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return "webp"
    return None


COMPRESSIBLE = {"text/html", "text/css", "text/plain", "application/javascript", "text/javascript",
                "application/json", "image/svg+xml"}
_gzip_cache = {}


def gzipped(path, st):
    key = (path, st.st_mtime, st.st_size)
    with _lock:
        hit = _gzip_cache.get(path)
    if hit and hit[0] == key:
        return hit[1]
    with open(path, "rb") as f:
        body = gzip.compress(f.read(), 6)
    with _lock:
        _gzip_cache[path] = (key, body)
    return body


class Handler(SimpleHTTPRequestHandler):
    server_version = "site"
    protocol_version = "HTTP/1.1"      # одно соединение на много файлов, а не по соединению на файл
    timeout = 30                       # простаивающее соединение не держит поток бесконечно

    # ---------- общее ----------
    def _json(self, code, obj, headers=()):
        body = json.dumps(obj, ensure_ascii=False).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        for k, v in headers:
            self.send_header(k, v)
        self.end_headers()
        self.wfile.write(body)

    def _host(self):
        return self.headers.get("Host", "").split(":")[0].lower()

    def _is_admin(self):
        host = self._host()
        return host == os.environ.get("ADMIN_HOST", "").lower() or host.startswith("admin.")

    def _ip(self):
        return self.headers.get("X-Forwarded-For", self.client_address[0]).split(",")[0].strip()

    def _body(self, limit):
        try:
            length = int(self.headers.get("Content-Length", "0"))
        except ValueError:
            length = 0
        if not 0 < length <= limit:
            return None
        return self.rfile.read(length)

    def _path(self):
        return self.path.split("?")[0]

    # ---------- админка: сессии ----------
    def _session(self):
        for part in self.headers.get("Cookie", "").split(";"):
            name, _, value = part.strip().partition("=")
            if name == "admin_session":
                with _lock:
                    if _sessions.get(value, 0) > time.time():
                        return value
        return None

    def _same_origin(self):
        origin = self.headers.get("Origin")
        return bool(origin) and urllib.parse.urlsplit(origin).netloc.lower() == self.headers.get("Host", "").lower()

    def _cookie(self, token, max_age):
        secure = "; Secure" if self.headers.get("X-Forwarded-Proto") == "https" else ""
        return "admin_session=%s; Path=/; HttpOnly; SameSite=Strict; Max-Age=%d%s" % (token, max_age, secure)

    def translate_path(self, path):
        # нормализуем до выбора папки: иначе /uploads/../data/... увёл бы в закрытую часть состояния
        clean_path = posixpath.normpath(urllib.parse.unquote(path.split("?")[0].split("#")[0]))
        if clean_path.startswith("/uploads/"):
            self.directory = STATE                    # загруженные через админку картинки
        elif self._is_admin() and not clean_path.startswith("/assets/"):
            self.directory = ADMIN_DIR
        elif clean_path in ("/", "/index.html"):
            self.directory = GENERATED                # главная страница, собранная из наполнения
        else:
            self.directory = PUBLIC
        return super().translate_path(path)

    def do_GET(self):
        if self._path() == "/api/health":
            return self._json(200, {"ok": True})
        if self._is_admin() and self._path().startswith("/api/"):
            return self._admin_get()
        self._serve_file(head_only=False)

    def do_HEAD(self):
        self._serve_file(head_only=True)

    # ---------- раздача файлов: сжатие, кэш, отдача частями ----------
    def _cache_control(self, url_path):
        if self._is_admin() and not url_path.startswith(("/assets/", "/uploads/")):
            return "no-cache"                               # интерфейс админки всегда свежий
        if url_path.startswith("/uploads/"):
            return "public, max-age=31536000, immutable"    # имена загруженных файлов уникальны
        if url_path.startswith("/assets/"):
            return "public, max-age=604800"
        if url_path.endswith((".css", ".js")):
            return "public, max-age=31536000, immutable" if "?v=" in self.path else "public, max-age=3600"
        return "no-cache"                                   # страницы: браузер сверяется по ETag

    def _serve_file(self, head_only):
        path = self.translate_path(self.path)
        if os.path.isdir(path):
            path = os.path.join(path, "index.html")
        try:
            st = os.stat(path)
            if not os.path.isfile(path):
                raise OSError
        except OSError:
            return self.send_error(404, "File not found")
        url_path = posixpath.normpath(urllib.parse.unquote(self._path()))
        ctype = mimetypes.guess_type(path)[0] or "application/octet-stream"
        if ctype.startswith("text/") or ctype in ("application/javascript", "application/json"):
            ctype += "; charset=utf-8"
        etag = '"%x-%x"' % (int(st.st_mtime), st.st_size)
        common = [("ETag", etag), ("Cache-Control", self._cache_control(url_path)), ("Accept-Ranges", "bytes")]

        if self.headers.get("If-None-Match") == etag:
            self.send_response(304)
            for k, v in common:
                self.send_header(k, v)
            self.send_header("Content-Length", "0")
            return self.end_headers()

        compressible = ctype.split(";")[0] in COMPRESSIBLE and st.st_size > 600
        rng = self.headers.get("Range")
        if compressible and not rng and "gzip" in self.headers.get("Accept-Encoding", ""):
            body = gzipped(path, st)
            self.send_response(200)
            self.send_header("Content-Type", ctype)
            self.send_header("Content-Encoding", "gzip")
            self.send_header("Vary", "Accept-Encoding")
            self.send_header("Content-Length", str(len(body)))
            for k, v in common:
                self.send_header(k, v)
            self.end_headers()
            if not head_only:
                self.wfile.write(body)
            return

        start, end = 0, st.st_size - 1
        partial = False
        m = re.fullmatch(r"bytes=(\d*)-(\d*)", rng.strip()) if rng else None
        if m and (m.group(1) or m.group(2)):
            if m.group(1):
                start = int(m.group(1))
                end = min(int(m.group(2)), end) if m.group(2) else end
            else:                                           # «последние N байт»
                start = max(0, st.st_size - int(m.group(2)))
            if start > end or start >= st.st_size:
                self.send_response(416)
                self.send_header("Content-Range", "bytes */%d" % st.st_size)
                self.send_header("Content-Length", "0")
                return self.end_headers()
            partial = True
        self.send_response(206 if partial else 200)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(end - start + 1))
        if partial:
            self.send_header("Content-Range", "bytes %d-%d/%d" % (start, end, st.st_size))
        if compressible:
            self.send_header("Vary", "Accept-Encoding")
        for k, v in common:
            self.send_header(k, v)
        self.end_headers()
        if head_only:
            return
        with open(path, "rb") as f:
            f.seek(start)
            left = end - start + 1
            while left > 0:
                chunk = f.read(min(256 * 1024, left))
                if not chunk:
                    break
                try:
                    self.wfile.write(chunk)
                except (BrokenPipeError, ConnectionResetError):
                    return                                   # браузер закрыл соединение (перемотка видео)
                left -= len(chunk)

    def _admin_get(self):
        path = self._path()
        if path == "/api/session":
            return self._json(200, {"authed": bool(self._session()), "configured": os.path.exists(ADMIN_FILE)})
        if not self._session():
            return self._json(401, {"ok": False, "error": "нужен вход"})
        if path == "/api/content":
            return self._json(200, render.load_content())
        if path == "/api/leads":
            leads = []
            if os.path.exists(LEADS):
                with open(LEADS, encoding="utf-8") as f:
                    for line in f.readlines()[-300:]:
                        try:
                            leads.append(json.loads(line))
                        except ValueError:
                            pass
            return self._json(200, {"leads": leads[::-1]})
        self._json(404, {"ok": False})

    def _admin_write(self):
        path = self._path()
        if not self._same_origin():
            return self._json(403, {"ok": False, "error": "запрос с чужого сайта"})
        if path == "/api/login":
            if not rate_ok("login:" + self._ip()):
                return self._json(429, {"ok": False, "error": "слишком много попыток, подождите 10 минут"})
            raw = self._body(2000)
            try:
                password = json.loads(raw.decode("utf-8"))["password"]
            except Exception:
                return self._json(400, {"ok": False, "error": "неверный запрос"})
            if not isinstance(password, str) or not password_ok(password):
                return self._json(401, {"ok": False, "error": "неверный пароль"})
            token = secrets.token_urlsafe(32)
            with _lock:
                now = time.time()
                for k in [k for k, v in _sessions.items() if v < now]:
                    del _sessions[k]
                _sessions[token] = now + SESSION_TTL
            return self._json(200, {"ok": True}, [("Set-Cookie", self._cookie(token, SESSION_TTL))])
        token = self._session()
        if not token:
            return self._json(401, {"ok": False, "error": "нужен вход"})
        if path == "/api/logout":
            with _lock:
                _sessions.pop(token, None)
            return self._json(200, {"ok": True}, [("Set-Cookie", self._cookie("", 0))])
        if path == "/api/content":
            raw = self._body(MAX_CONTENT)
            if raw is None:
                return self._json(413, {"ok": False, "error": "слишком большой объём данных"})
            try:
                new = validate_content(json.loads(raw.decode("utf-8")), render.load_content())
            except Invalid as e:
                return self._json(400, {"ok": False, "error": str(e)})
            except Exception:
                return self._json(400, {"ok": False, "error": "данные не удалось разобрать: не хватает обязательных полей"})
            save_content(new)
            return self._json(200, {"ok": True, "content": new})
        if path == "/api/upload":
            raw = self._body(MAX_UPLOAD)
            if raw is None:
                return self._json(413, {"ok": False, "error": "файл больше 6 МБ"})
            ext = image_ext(raw)
            if not ext:
                return self._json(400, {"ok": False, "error": "нужна картинка JPG, PNG или WebP"})
            os.makedirs(UPLOADS, exist_ok=True)
            name = "%s-%s.%s" % (time.strftime("%Y%m%d"), secrets.token_hex(6), ext)
            with open(os.path.join(UPLOADS, name), "wb") as f:
                f.write(raw)
            return self._json(200, {"ok": True, "path": "uploads/" + name})
        self._json(404, {"ok": False})

    def do_PUT(self):
        if self._is_admin():
            return self._admin_write()
        self._json(404, {"ok": False})

    # ---------- заявки с сайта ----------
    def do_POST(self):
        if self._is_admin():
            return self._admin_write()
        if self._path() != "/api/lead":
            return self._json(404, {"ok": False})
        raw = self._body(MAX_BODY)
        if raw is None:
            return self._json(413, {"ok": False, "error": "too large"})
        if not rate_ok(self._ip()):
            return self._json(429, {"ok": False, "error": "too many requests"})
        lead, error = parse_lead(raw)
        if error:
            return self._json(400, {"ok": False, "error": error})
        if lead:
            os.makedirs(DATA, exist_ok=True)
            with _lock, open(LEADS, "a", encoding="utf-8") as f:
                f.write(json.dumps(lead, ensure_ascii=False) + "\n")
            threading.Thread(target=notify, args=(lead,), daemon=True).start()
        self._json(200, {"ok": True})

    def end_headers(self):
        self.send_header("X-Content-Type-Options", "nosniff")
        if self._is_admin():
            self.send_header("X-Frame-Options", "DENY")
            self.send_header("X-Robots-Tag", "noindex")
            self.send_header("Content-Security-Policy", "default-src 'self'; img-src 'self' blob: data:; style-src 'self' 'unsafe-inline' https://fonts.googleapis.com; font-src https://fonts.gstatic.com")
        super().end_headers()


if __name__ == "__main__":
    if sys.argv[1:] == ["set-password"]:
        set_password()
        sys.exit(0)
    if sys.argv[1:] == ["max-id"]:
        max_print_ids()
        sys.exit(0)
    os.makedirs(DATA, exist_ok=True)
    render.render_to_file()               # главная собирается при каждом запуске: шаблон мог обновиться
    host = os.environ.get("HOST", "127.0.0.1")
    port = int(os.environ.get("PORT", "8080"))
    httpd = ThreadingHTTPServer((host, port), partial(Handler, directory=PUBLIC))
    print("Сайт: http://%s:%d   заявки: %s" % (host, port, LEADS))
    httpd.serve_forever()
