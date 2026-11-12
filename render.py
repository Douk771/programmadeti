"""Собирает главную страницу из наполнения (state/content.json, а пока его нет — content/content.json).

Запуск вручную:  python3 render.py
Админка вызывает render_to_file() после каждого сохранения.
"""
import html
import json
import os
import re

ROOT = os.path.dirname(os.path.abspath(__file__))
# STATE_DIR — всё, что меняется на сервере и должно переживать выкладку новой версии:
# наполнение из админки, загруженные картинки, заявки, собранная главная страница.
STATE = os.environ.get("STATE_DIR") or os.path.join(ROOT, "state")
DEFAULT_CONTENT = os.path.join(ROOT, "content", "content.json")   # стартовое наполнение из репозитория
CONTENT = os.path.join(STATE, "content.json")
INDEX = os.path.join(STATE, "generated", "index.html")

E = html.escape


def rich(text):
    """Простой текст -> HTML: абзацы, **жирный**, строки с «-» или «•» становятся списком."""
    out, items = [], []

    def flush():
        if items:
            out.append("<ul>" + "".join("<li>%s</li>" % i for i in items) + "</ul>")
            items.clear()

    for line in (text or "").split("\n"):
        line = line.strip()
        if not line:
            continue
        t = re.sub(r"\*\*(.+?)\*\*", r"<strong>\1</strong>", E(line)).replace("**", "")
        m = re.match(r"^[-–—•]\s*(.+)$", t)
        if m:
            items.append(m.group(1))
        else:
            flush()
            out.append("<p>%s</p>" % t)
    flush()
    return "\n".join(out)


def options(values):
    return "".join("<option>%s</option>" % E(v) for v in values if v)


def tel(phone):
    return "+" + re.sub(r"\D", "", phone)


def card(p):
    old = ' <s class="price-old">%s</s>' % E(p["old_price"]) if p.get("old_price") else ""
    return f'''<article class="card">
  <div class="card__media">
    <img src="{E(p["image"])}" alt="{E(p["title"])}" loading="lazy" width="366" height="218">
    {'<span class="badge-new">NEW</span>' if p.get("is_new") else ''}
    <span class="pill">{E(p.get("duration", ""))}</span>
  </div>
  <div class="card__body">
    <h3>{E(p["title"])}</h3>
    <p class="card__price"><span class="price">{E(p.get("price", ""))}</span>{old}</p>
    <p class="card__desc">{E(p.get("desc", ""))}</p>
    <div class="card__actions">
      <button class="btn btn--primary" type="button" data-open="lead" data-form="Покупка программы лагеря" data-program="{E(p["title"])}">Купить</button>
      <button class="btn btn--ghost" type="button" data-open="prog-{E(p["id"])}">Подробнее</button>
    </div>
  </div>
</article>'''


def program_dialog(p):
    pid = E(p["id"])
    image = p.get("detail_image") or p["image"]
    return f'''<dialog class="modal modal--wide" id="prog-{pid}" aria-labelledby="prog-{pid}-t">
  <button class="modal__close" type="button" data-close aria-label="Закрыть">×</button>
  <div class="prog">
    <div class="prog__side">
      <div class="prog__img"><img src="{E(image)}" alt="" loading="lazy">{'<span class="badge-new">NEW</span>' if p.get("detail_new") else ''}</div>
      <button class="btn btn--primary btn--block" type="button" data-open="lead" data-form="Покупка программы лагеря" data-program="{E(p["title"])}">Оставить заявку</button>
    </div>
    <div class="prog__text">
      <h3 id="prog-{pid}-t">{E(p.get("detail_title") or p["title"])}</h3>
      <p class="prog__price">{E(p.get("detail_price") or p.get("price", ""))}</p>
      {rich(p.get("detail_body", ""))}
    </div>
  </div>
</dialog>'''


def month(m):
    return f'''<article class="card card--month">
  <h3 class="card__ribbon">{E(m["title"])}</h3>
  <div class="card__media"><img src="{E(m["image"])}" alt="{E(m["title"])}" loading="lazy" width="330" height="196"></div>
  <div class="card__body">
    <p class="card__price"><span class="price">{E(m.get("price", ""))}</span></p>
    <p class="card__desc">{E(m.get("desc", ""))}</p>
    <div class="card__actions"><button class="btn btn--primary btn--block" type="button" data-open="lead" data-form="Продлёнка" data-months="1" data-program="{E(m["title"])}">Подробнее</button></div>
  </div>
</article>'''


SOCIAL_NAMES = {"telegram": "Telegram", "instagram": "Instagram", "whatsapp": "WhatsApp",
                "telegram_channel": "Telegram-канал", "max": "MAX"}

CONSENT = ('Нажимая на кнопку, вы даёте согласие на обработку персональных данных и соглашаетесь c '
           '<a href="privacy.html" target="_blank">политикой конфиденциальности</a>')
HP = ('<label class="hp" aria-hidden="true">Не заполняйте это поле'
      '<input type="text" name="website" tabindex="-1" autocomplete="off"></label>')
STATUS = '<p class="form__status" role="status" aria-live="polite"></p>'


def social_links(c, icons, size, order):
    out = []
    for key in order:
        url, icon = c["contacts"].get(key), icons.get(key)
        if url and icon:
            out.append(f'<a href="{E(url)}" target="_blank" rel="noopener" aria-label="{SOCIAL_NAMES[key]}">'
                       f'<img src="{E(icon)}" alt="" width="{size}" height="{size}" loading="lazy"></a>')
    return "".join(out)


def version(rel):
    """Метка версии файла: меняется вместе с файлом, поэтому браузер может кэшировать его надолго."""
    try:
        st = os.stat(os.path.join(ROOT, "public", rel))
        return "%s?v=%x" % (rel, int(st.st_mtime) ^ st.st_size)
    except OSError:
        return rel


def render(c):
    ui, ct = c["ui"], c["contacts"]
    arrow = E(ui["arrow"])
    programs = [p for p in c["lager"]["programs"] if not p.get("hidden")]
    n = int(c["lager"].get("visible_count") or 9)
    first, more = programs[:n], programs[n:]
    months = [m for m in c["prodlenka"]["months"] if not m.get("hidden")]

    def checklist(items):
        return "".join(f'<li><img src="{arrow}" alt="" width="17" height="17">{E(t)}</li>' for t in items if t)

    more_block = f'''
    <div class="cards cards--more" id="more-cards" hidden>
{chr(10).join(card(p) for p in more)}
    </div>
    <p class="center"><button class="btn btn--light btn--lg" type="button" id="show-more" aria-controls="more-cards" aria-expanded="false">Показать ещё</button></p>''' if more else ""

    gallery = "\n".join(
        f'<a class="shot" href="{E(g["full"])}" data-lightbox><img src="{E(g["thumb"])}" alt="Фото из лагеря" loading="lazy"></a>'
        for g in c["gallery"])
    reviews = "\n".join(
        f'<a class="review{" review--phone" if r.get("phone") else ""}" href="{E(r["full"])}" data-lightbox>'
        f'<img src="{E(r["thumb"])}" alt="Отзыв клиента" loading="lazy"></a>' for r in c["reviews"])
    gallery_section = f'''<section class="section section--tint" id="gallery">
  <div class="container">
    <h2 class="section__title">Фотогалерея</h2>
    <div class="carousel" data-carousel>
      <button class="carousel__btn carousel__btn--prev" type="button" aria-label="Назад">‹</button>
      <div class="carousel__track">
{gallery}
      </div>
      <button class="carousel__btn carousel__btn--next" type="button" aria-label="Вперёд">›</button>
    </div>
  </div>
</section>

''' if c["gallery"] else ""
    reviews_section = f'''<section class="section" id="reviews">
  <div class="container">
    <h2 class="section__title">Отзывы</h2>
    <div class="reviews">
{reviews}
    </div>
  </div>
</section>

''' if c["reviews"] else ""
    reviews_link = '<a href="#reviews">Отзывы</a>' if c["reviews"] else ""
    phones = "".join(f'<a href="tel:{tel(p)}">{E(p)}</a>' for p in ct["phones"] if p)
    icons = ui["contact_icons"]
    map_html = f'<script async src="{E(ct["map_script"])}"></script>' if ct.get("map_script") else ""
    head_icons = {
        "instagram": '<svg viewBox="0 0 24 24" aria-hidden="true"><rect x="3" y="3" width="18" height="18" rx="5" fill="none" stroke="currentColor" stroke-width="2"/><circle cx="12" cy="12" r="4" fill="none" stroke="currentColor" stroke-width="2"/><circle cx="17.3" cy="6.7" r="1.2" fill="currentColor"/></svg>',
        "whatsapp": '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M12 3a9 9 0 0 0-7.7 13.6L3 21l4.5-1.2A9 9 0 1 0 12 3z" fill="none" stroke="currentColor" stroke-width="2" stroke-linejoin="round"/><path d="M9 8.500c0 3 2.500 6 6 6.500l1.200-1.600-2-1-.9.800c-1-.4-1.800-1.300-2.200-2.200l.8-.9-1-2z" fill="currentColor"/></svg>',
        "telegram": '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M21 4 3 11l5 2 2 6 3-4 5 4z" fill="none" stroke="currentColor" stroke-width="2" stroke-linejoin="round"/><path d="m8 13 9-6-7 8" fill="none" stroke="currentColor" stroke-width="2" stroke-linejoin="round"/></svg>',
    }
    header_social = "".join(
        f'<a class="icon-link" href="{E(ct[k])}" target="_blank" rel="noopener" aria-label="{SOCIAL_NAMES[k]}">{svg}</a>'
        for k, svg in head_icons.items() if ct.get(k))
    npe = '''<label class="field"><span>Ваше имя</span><input type="text" name="name" autocomplete="name" required maxlength="100"></label>
    <label class="field"><span>Ваш телефон</span><input type="tel" name="phone" autocomplete="tel" required maxlength="30" placeholder="+7 (___) ___-__-__"></label>
    <label class="field"><span>Ваш email</span><input type="email" name="email" autocomplete="email" required maxlength="120"></label>'''
    q = c["questions"]

    return f'''<!doctype html>
<html lang="ru">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{E(c["meta"]["title"])}</title>
<meta name="description" content="{E(c["meta"]["description"])}">
<meta property="og:type" content="website">
<meta property="og:title" content="{E(c["meta"]["title"])}">
<meta property="og:description" content="{E(c["meta"]["description"])}">
<meta property="og:image" content="{E(c["hero"]["image"])}">
<link rel="preconnect" href="https://fonts.googleapis.com">
<link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
<link href="https://fonts.googleapis.com/css2?family=Jost:wght@400;500;600;700&display=swap" rel="stylesheet">
<link rel="stylesheet" href="{version("css/style.css")}">
</head>
<body>

<header class="header" id="top">
  <div class="container header__in">
    <nav class="nav" id="nav" aria-label="Основное меню">
      <a href="#about">О нас</a>
      <a href="#lager">Программы для лагеря</a>
      <a href="#prodlenka">Программы для продлёнки</a>
      {reviews_link}
      <a href="#contacts">Контакты</a>
    </nav>
    <div class="header__right">
      {header_social}
      <a class="btn btn--outline-light btn--sm" href="#questions">Узнать подробности</a>
      <button class="burger" type="button" aria-label="Меню" aria-expanded="false" aria-controls="nav"><span></span><span></span><span></span></button>
    </div>
  </div>
</header>

<main>
<section class="hero">
  <div class="hero__bg" style="background-image:url('{E(c["hero"]["image"])}')"></div>
  <div class="container hero__in">
    <h1>{E(c["hero"]["title"])}</h1>
    <ul class="hero__list">
      {"".join(f'<li><img src="{arrow}" alt="" width="26" height="26">{E(b)}</li>' for b in c["hero"]["bullets"] if b)}
    </ul>
    <div class="hero__actions">
      <button class="btn btn--primary btn--lg" type="button" data-open="quiz">Подобрать программу</button>
      <button class="btn btn--outline-light btn--lg" type="button" data-open="lead" data-form="Заявка с главного экрана">Оставить заявку</button>
    </div>
  </div>
</section>

<section class="section" id="about">
  <div class="container">
    <div class="about">
      <div class="about__text">
        <h2>{E(c["about"]["title"])}</h2>
        {rich(c["about"]["text"])}
      </div>
      <div class="about__img"><img src="{E(c["about"]["image"])}" alt="" loading="lazy"></div>
    </div>
  </div>
</section>

<section class="section section--violet" id="lager">
  <div class="container">
    <h2 class="section__title section__title--light">{E(c["lager"]["title"])}</h2>
    <div class="cards">
{chr(10).join(card(p) for p in first)}
    </div>{more_block}
  </div>
</section>

<section class="section" id="included">
  <div class="container included">
    <div class="included__text">
      <h2 class="section__title section__title--left">{E(c["included"]["title"])}</h2>
      <p class="lead">{E(c["included"]["lead"])}</p>
      <ul class="checklist">{checklist(c["included"]["items"])}</ul>
    </div>
    <div class="included__media">
      <div class="phone"><video src="{E(c["included"]["video"])}" muted loop playsinline preload="none" controls></video></div>
      <p class="included__caption">{E(c["included"]["caption"])}</p>
      <p class="included__more">Больше информации в <span class="socials socials--sm">{social_links(c, ui["small_social_icons"], 30, ("instagram", "whatsapp", "telegram", "telegram_channel"))}</span></p>
    </div>
  </div>
</section>

<section class="section section--prodlenka" id="prodlenka">
  <div class="container">
    <h2 class="section__title">{E(c["prodlenka"]["title"])}</h2>
    <p class="section__sub">{E(c["prodlenka"]["subtitle"])}</p>
    <div class="cards">
{chr(10).join(month(m) for m in months)}
    </div>
    <div class="panel">
      <h3>{E(c["prodlenka"]["included_title"])}</h3>
      <ul class="checklist">{checklist(c["prodlenka"]["included_items"])}</ul>
    </div>
  </div>
</section>

<section class="section" id="why">
  <div class="container narrow">
    <h2 class="section__title">{E(c["why"]["title"])}</h2>
    <div class="prose center-text">{rich(c["why"]["text"])}</div>
  </div>
</section>

{gallery_section}{reviews_section}<section class="section questions" id="questions" style="background-image:linear-gradient(rgba(41,34,28,.6),rgba(41,34,28,.6)),url('{E(q["image"])}')">
  <div class="container narrow">
    <h2 class="section__title section__title--light">{E(q["title"])}</h2>
    <p class="section__sub section__sub--light">{E(q["subtitle"])}</p>
    <form class="form form--inline" data-lead-form data-form="Остались вопросы" novalidate>
      <label class="field"><span class="sr">Имя</span><input type="text" name="name" autocomplete="name" placeholder="Имя" required maxlength="100"></label>
      <label class="field"><span class="sr">Телефон</span><input type="tel" name="phone" autocomplete="tel" placeholder="Телефон" required maxlength="30"></label>
      <label class="field"><span class="sr">Email</span><input type="email" name="email" autocomplete="email" placeholder="Email" required maxlength="120"></label>
      {HP}
      <button class="btn btn--primary btn--lg" type="submit">Отправить</button>
      {STATUS}
      <p class="consent consent--light">{CONSENT}</p>
    </form>
  </div>
</section>

<section class="section" id="contacts">
  <div class="container">
    <h2 class="section__title">Контакты</h2>
    <div class="contacts">
      <ul class="contacts__list">
        <li><img src="{E(icons["phone"])}" alt="" width="56" height="56" loading="lazy"><div><span>Телефон:</span>{phones}</div></li>
        <li><img src="{E(icons["address"])}" alt="" width="56" height="56" loading="lazy"><div><span>Адрес:</span>{E(ct["address"])}</div></li>
        <li><img src="{E(icons["email"])}" alt="" width="56" height="56" loading="lazy"><div><span>Почта:</span><a href="mailto:{E(ct["email"])}">{E(ct["email"])}</a></div></li>
        <li><img src="{E(icons["social"])}" alt="" width="56" height="56" loading="lazy"><div><span>Мы в социальных сетях:</span><span class="socials">{social_links(c, ui["social_icons"], 48, ("telegram", "instagram", "whatsapp", "telegram_channel", "max"))}</span></div></li>
      </ul>
      <div class="contacts__map">{map_html}</div>
    </div>
  </div>
</section>
</main>

<footer class="footer">
  <div class="container footer__in">
    <nav class="footer__nav" aria-label="Меню в подвале">
      <a href="#about">О нас</a>
      <a href="#lager">Программы для лагеря</a>
      <a href="#prodlenka">Программы для продлёнки</a>
      <a href="#contacts">Контакты</a>
      <a href="privacy.html">Политика конфиденциальности</a>
    </nav>
    <a class="footer__up" href="#top">Наверх ↑</a>
  </div>
</footer>

<dialog class="modal" id="lead" aria-labelledby="lead-t">
  <button class="modal__close" type="button" data-close aria-label="Закрыть">×</button>
  <form class="form" data-lead-form novalidate>
    <h3 id="lead-t">Оставьте заявку</h3>
    <p class="form__sub">Заполните свои данные, и наш менеджер свяжется с вами в ближайшее время</p>
    <label class="field" data-select="lager" hidden><span>Выберите программу из списка</span><select name="program"><option value="">— не выбрано —</option>{options(p["title"] for p in programs)}</select></label>
    <label class="field" data-select="months" hidden><span>Выберите программу из списка</span><select name="program_month"><option value="">— не выбрано —</option>{options(m["title"] for m in months)}</select></label>
    {npe}
    {HP}
    <button class="btn btn--primary btn--block btn--lg" type="submit">Отправить</button>
    {STATUS}
    <p class="consent">{CONSENT}</p>
  </form>
</dialog>

<dialog class="modal" id="quiz" aria-labelledby="quiz-t">
  <button class="modal__close" type="button" data-close aria-label="Закрыть">×</button>
  <form class="form quiz" data-lead-form data-form="Квиз: подбор программы" novalidate>
    <h3 id="quiz-t">Поможем выбрать программу</h3>
    <p class="quiz__progress">Шаг <b data-step-now>1</b> из <b data-step-total>5</b></p>
    <fieldset class="quiz__step" data-step>
      <legend>Для чего ищете программу?</legend>
      <label class="radio"><input type="radio" name="purpose" value="Для лагеря" required> Для лагеря</label>
      <label class="radio"><input type="radio" name="purpose" value="Для продлёнки"> Для продлёнки</label>
    </fieldset>
    <fieldset class="quiz__step" data-step hidden>
      <legend>Какой формат программы интересен?</legend>
      <label class="field"><span class="sr">Формат</span><select name="format" required><option value="">Выберите вариант из списка</option>{options(c["quiz"]["formats"])}</select></label>
    </fieldset>
    <fieldset class="quiz__step" data-step hidden>
      <legend>Из какого вы города?</legend>
      <label class="field"><span class="sr">Город</span><input type="text" name="city" placeholder="Укажите город" required maxlength="80"></label>
    </fieldset>
    <fieldset class="quiz__step" data-step hidden>
      <legend>Какой способ связи вам удобен?</legend>
      <label class="radio"><input type="radio" name="contact_way" value="Telegram" required> Telegram</label>
      <label class="radio"><input type="radio" name="contact_way" value="WhatsApp"> WhatsApp</label>
      <label class="radio"><input type="radio" name="contact_way" value="MAX"> MAX</label>
      <label class="radio"><input type="radio" name="contact_way" value="Звонок"> Звонок</label>
    </fieldset>
    <fieldset class="quiz__step" data-step hidden>
      <legend>Укажите ваш телефон для связи</legend>
      <label class="field"><span class="sr">Телефон</span><input type="tel" name="phone" autocomplete="tel" placeholder="+7 (___) ___-__-__" required maxlength="30"></label>
      <p class="consent">{CONSENT}</p>
    </fieldset>
    {HP}
    <div class="quiz__nav">
      <button class="btn btn--ghost" type="button" data-prev hidden>Назад</button>
      <button class="btn btn--primary" type="button" data-next>Далее</button>
      <button class="btn btn--primary" type="submit" data-submit hidden>Отправить</button>
    </div>
    {STATUS}
  </form>
</dialog>

{chr(10).join(program_dialog(p) for p in programs)}

<dialog class="lightbox" id="lightbox"><button class="modal__close" type="button" data-close aria-label="Закрыть">×</button><img src="" alt=""></dialog>

<script src="{version("js/main.js")}" defer></script>
</body>
</html>
'''


def load_content():
    path = CONTENT if os.path.exists(CONTENT) else DEFAULT_CONTENT
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def render_to_file(content=None):
    page = render(content if content is not None else load_content())
    os.makedirs(os.path.dirname(INDEX), exist_ok=True)
    tmp = INDEX + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        f.write(page)
    os.replace(tmp, INDEX)


if __name__ == "__main__":
    render_to_file()
    print("Готово:", INDEX)
