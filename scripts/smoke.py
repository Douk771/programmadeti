#!/usr/bin/env python3
"""Дымовая проверка: поднимает сервер на временной папке состояния и проверяет основные ответы.

Запуск:  python3 scripts/smoke.py
"""
import http.client
import json
import os
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.request

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PORT = "18473"
BASE = "http://127.0.0.1:" + PORT


def call(path, method="GET", body=None, host=None):
    headers = {"Content-Type": "application/json"}
    if host:
        headers["Host"] = host
    req = urllib.request.Request(BASE + path, method=method, headers=headers,
                                 data=json.dumps(body).encode() if body is not None else None)
    try:
        with urllib.request.urlopen(req, timeout=10) as r:
            return r.status, r.read().decode("utf-8", "replace")
    except urllib.error.HTTPError as e:
        return e.code, e.read().decode("utf-8", "replace")


def main():
    failures = []

    def check(name, ok):
        print(("ok   " if ok else "FAIL ") + name)
        if not ok:
            failures.append(name)

    with tempfile.TemporaryDirectory() as state:
        env = dict(os.environ, PORT=PORT, HOST="127.0.0.1", STATE_DIR=state)
        for key in ("MAX_BOT_TOKEN", "TELEGRAM_BOT_TOKEN", "SMTP_HOST"):
            env.pop(key, None)          # проверка не должна никуда отправлять уведомления
        proc = subprocess.Popen([sys.executable, os.path.join(ROOT, "server.py")], env=env)
        try:
            for _ in range(50):
                try:
                    if call("/api/health")[0] == 200:
                        break
                except OSError:
                    time.sleep(0.1)
            status, page = call("/")
            check("главная отдаётся", status == 200 and "<h1>" in page)
            check("на главной есть программы", page.count('class="card"') >= 1)
            check("окон «Подробнее» столько же, сколько программ",
                  page.count('<dialog class="modal modal--wide"') == page.count('data-open="prog-'))
            check("политика отдаётся", call("/privacy.html")[0] == 200)
            check("стили и скрипты отдаются", call("/css/style.css")[0] == 200 and call("/js/main.js")[0] == 200)
            lead = {"form": "Проверка", "fields": {"Имя": "Тест", "Телефон": "+7 900 000-00-00"}, "page": "smoke"}
            check("заявка принимается", call("/api/lead", "POST", lead)[0] == 200)
            with open(os.path.join(state, "data", "leads.jsonl"), encoding="utf-8") as f:
                check("заявка записана в файл", "Проверка" in f.read())
            check("заявка без телефона отклоняется", call("/api/lead", "POST", {"form": "x", "fields": {}})[0] == 400)
            check("папка состояния наружу не раздаётся", call("/data/leads.jsonl")[0] == 404 and call("/../state/data/leads.jsonl")[0] == 404)
            for sneaky in ("/uploads/../data/leads.jsonl", "/uploads/%2e%2e/data/leads.jsonl", "/uploads/..%2fdata/leads.jsonl"):
                conn = http.client.HTTPConnection("127.0.0.1", int(PORT), timeout=10)
                conn.request("GET", sneaky)          # http.client не нормализует путь, в отличие от urllib
                check("обход через %s закрыт" % sneaky, conn.getresponse().status == 404)
                conn.close()
            check("API админки закрыт на основном домене", call("/api/content")[0] == 404)
            check("админка без входа не отдаёт наполнение", call("/api/content", host="admin.localhost")[0] == 401)
            check("страница админки отдаётся на поддомене", "Вход в админку" in call("/", host="admin.localhost")[1])
            check("вход без заданного пароля невозможен",
                  call("/api/login", "POST", {"password": "anything-at-all"}, host="admin.localhost")[0] in (401, 403))
        finally:
            proc.terminate()
            proc.wait(timeout=10)
    if failures:
        sys.exit("Не прошло проверок: %d" % len(failures))
    print("Все проверки прошли")


if __name__ == "__main__":
    main()
