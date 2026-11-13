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


def mark(text):
    """Заголовок: слова в **звёздочках** выделяются жёлтым маркером."""
    return re.sub(r"\*\*(.+?)\*\*", r'<span class="mark">\1</span>', E(text or "")).replace("**", "")


def plain(text):
    return (text or "").replace("**", "")


def days(p):
    return " ".join(re.findall(r"\d+", p.get("duration", "")))


def price_from(programs):
    """Самая низкая цена в каталоге — для строки «от … руб» на главном экране."""
    nums = []
    for p in programs:
        for part in (p.get("price") or "").split("/"):
            digits = re.sub(r"\D", "", part)
            if digits:
                nums.append(int(digits))
    return "{:,}".format(min(nums)).replace(",", " ") if nums else ""


def plural(n, one, few, many):
    n = abs(n) % 100
    if 10 < n < 20:
        return many
    return {1: one, 2: few, 3: few, 4: few}.get(n % 10, many)


def svg(body, cls="ico"):
    return ('<svg class="%s" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" '
            'stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">%s</svg>' % (cls, body))


ICONS = {
    "check": svg('<path d="m5 12.5 4.5 4.5L19 7.5"/>'),
    "arrow": svg('<path d="M5 12h14M13 6l6 6-6 6"/>'),
    "phone": svg('<path d="M6.5 3.5h3l1.5 4-2 1.5a11 11 0 0 0 6 6l1.5-2 4 1.5v3a2 2 0 0 1-2 2A16 16 0 0 1 4.5 5.5a2 2 0 0 1 2-2z"/>'),
    "pin": svg('<path d="M12 21s7-6.2 7-11.5a7 7 0 0 0-14 0C5 14.8 12 21 12 21z"/><circle cx="12" cy="9.5" r="2.5"/>'),
    "mail": svg('<rect x="3" y="5" width="18" height="14" rx="3"/><path d="m4 7.5 8 6 8-6"/>'),
    "chat": svg('<path d="M20 12a8 8 0 0 1-11.8 7L4 20l1-4.2A8 8 0 1 1 20 12z"/>'),
    "clock": svg('<circle cx="12" cy="12" r="8.5"/><path d="M12 7.5V12l3 2"/>'),
}
STAR = ('<svg class="doodle doodle--star" viewBox="0 0 40 40" aria-hidden="true"><path d="M20 3c1.5 9 5 13.5 17 17-12 3.5-15.5 8-17 17-1.5-9-5-13.5-17-17 12-3.5 15.5-8 17-17z" '
        'fill="currentColor"/></svg>')
PLANE = ('<svg class="doodle doodle--plane" viewBox="0 0 120 80" fill="none" stroke="currentColor" stroke-width="3" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">'
         '<path d="M112 8 44 40l14 8 54-40zM58 48l4 20 12-12M112 8 74 56l22 12 16-60z"/>'
         '<path d="M36 46C22 52 14 60 6 72" stroke-dasharray="2 9"/></svg>')
SQUIGGLE = ('<svg class="doodle doodle--squiggle" viewBox="0 0 120 24" fill="none" stroke="currentColor" stroke-width="4" stroke-linecap="round" aria-hidden="true">'
            '<path d="M4 14c10-12 18 10 28 0s18 10 28 0 18 10 28 0 18 8 28-2"/></svg>')
HEART = ('<svg class="doodle doodle--heart" viewBox="0 0 40 36" fill="none" stroke="currentColor" stroke-width="3" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">'
         '<path d="M20 32C8 23 3 17 3 11a8 8 0 0 1 17-2 8 8 0 0 1 17 2c0 6-5 12-17 21z"/></svg>')


PRIORITY = ' fetchpriority="high"'


def card(p, extra=False):
    old = '<s class="price-old">%s</s>' % E(p["old_price"]) if p.get("old_price") else ""
    duration = ('<span class="pill">%s%s</span>' % (ICONS["clock"], E(p["duration"]))) if p.get("duration") else ""
    return f'''<article class="card" data-reveal data-days="{E(days(p))}"{" data-extra hidden" if extra else ""}>
  <div class="card__media">
    <img src="{E(p["image"])}" alt="{E(p["title"])}" loading="lazy" decoding="async" width="366" height="218">
    {'<span class="badge-new">NEW</span>' if p.get("is_new") else ''}
    {duration}
  </div>
  <div class="card__body">
    <h3>{E(p["title"])}</h3>
    <p class="card__desc">{E(p.get("desc", ""))}</p>
    <p class="card__price"><span class="price">{E(p.get("price", ""))}</span>{old}</p>
    <div class="card__actions">
      <button class="btn btn--ghost" type="button" data-open="prog-{E(p["id"])}">Подробнее</button>
      <button class="btn btn--primary" type="button" data-open="lead" data-form="Покупка программы лагеря" data-program="{E(p["title"])}">Купить</button>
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
      <div class="prog__img"><img src="{E(image)}" alt="" loading="lazy" decoding="async">{'<span class="badge-new">NEW</span>' if p.get("detail_new") else ''}</div>
      <button class="btn btn--primary btn--block" type="button" data-open="lead" data-form="Покупка программы лагеря" data-program="{E(p["title"])}">Оставить заявку</button>
    </div>
    <div class="prog__text">
      <h3 id="prog-{pid}-t">{E(p.get("detail_title") or p["title"])}</h3>
      <p class="prog__price">{E(p.get("detail_price") or p.get("price", ""))}</p>
      {rich(p.get("detail_body", ""))}
    </div>
  </div>
</dialog>'''


def month(m, i):
    return f'''<article class="month" data-reveal>
  <div class="month__media"><img src="{E(m["image"])}" alt="" loading="lazy" decoding="async" width="330" height="196"><span class="month__num">{i:02d}</span></div>
  <div class="month__body">
    <h3>{E(m["title"])}</h3>
    <p class="month__desc">{E(m.get("desc", ""))}</p>
    <div class="month__foot">
      <span class="price">{E(m.get("price", ""))}</span>
      <button class="btn btn--primary btn--sm" type="button" data-open="lead" data-form="Продлёнка" data-months="1" data-program="{E(m["title"])}">Хочу программу</button>
    </div>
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


def facts_html(lines):
    """Строки вида «600+ детей — побывали в лагере»: до тире крупно, после — подпись."""
    out = []
    for line in lines or []:
        big, _, small = line.partition("—")
        if big.strip():
            out.append('<li data-reveal><b>%s</b><span>%s</span></li>' % (E(big.strip()), E(small.strip())))
    return '<ul class="facts">%s</ul>' % "".join(out) if out else ""


def render(c):
    ui, ct, hero = c["ui"], c["contacts"], c["hero"]
    programs = [p for p in c["lager"]["programs"] if not p.get("hidden")]
    n = int(c["lager"].get("visible_count") or 9)
    months = [m for m in c["prodlenka"]["months"] if not m.get("hidden")]

    def checklist(items, cls="checklist"):
        return '<ul class="%s">%s</ul>' % (cls, "".join(
            f'<li data-reveal><span class="tick">{ICONS["check"]}</span><span>{E(t)}</span></li>' for t in items if t))

    cards = "\n".join(card(p, i >= n) for i, p in enumerate(programs))
    more_block = ('\n    <p class="center"><button class="btn btn--dark btn--lg" type="button" id="show-more" aria-expanded="false">'
                  'Показать все программы</button></p>') if len(programs) > n else ""
    day_set = sorted({int(d) for p in programs for d in days(p).split()})
    filters = ""
    if len(day_set) > 1:
        chips = "".join(f'<button class="chip" type="button" data-filter="{d}" aria-pressed="false">{d} {plural(d, "день", "дня", "дней")}</button>'
                        for d in day_set)
        filters = (f'<div class="chips" role="group" aria-label="Длительность смены" data-reveal>'
                   f'<button class="chip is-active" type="button" data-filter="all" aria-pressed="true">Все смены</button>{chips}</div>')

    # главный экран: три обложки из начала каталога и короткие цифры, которые считаются сами
    snaps = "".join(
        f'<figure class="snap snap--{i + 1}"><img src="{E(p["image"])}" alt="" width="366" height="218" decoding="async"'
        f'{PRIORITY if i == 0 else ""}><figcaption>{E(p["title"])}</figcaption></figure>'
        for i, p in enumerate(programs[:3]))
    stats = []
    if programs:
        stats.append((str(len(programs)), plural(len(programs), "смена", "смены", "смен") + " для лагеря"))
    if months:
        stats.append((str(len(months)), plural(len(months), "месяц", "месяца", "месяцев") + " для продлёнки"))
    if price_from(programs):
        stats.append(("от " + price_from(programs), "руб за готовую смену"))
    stats_html = "".join(f'<li><b>{E(a)}</b><span>{E(b)}</span></li>' for a, b in stats)
    ticker = "".join(f'<span>{E(p["title"])}</span>{STAR}' for p in programs)

    gallery = "\n".join(
        f'<a class="shot" href="{E(g["full"])}" data-lightbox><img src="{E(g["thumb"])}" alt="Фото из лагеря" loading="lazy" decoding="async"></a>'
        for g in c["gallery"])
    reviews = "\n".join(
        f'<a class="review{" review--phone" if r.get("phone") else ""}" href="{E(r["full"])}" data-lightbox data-reveal>'
        f'<img src="{E(r["thumb"])}" alt="Отзыв клиента" loading="lazy" decoding="async"></a>' for r in c["reviews"])
    gallery_section = f'''<section class="section section--lime" id="gallery">
  <div class="container">
    <div class="section__head section__head--row" data-reveal>
      <div>
        <p class="eyebrow">Как это выглядит вживую</p>
        <h2 class="section__title">Наши смены <span class="mark">в фотографиях</span></h2>
      </div>
      <div class="carousel__nav">
        <button class="carousel__btn carousel__btn--prev" type="button" aria-label="Назад" data-carousel-prev>{ICONS["arrow"]}</button>
        <button class="carousel__btn carousel__btn--next" type="button" aria-label="Вперёд" data-carousel-next>{ICONS["arrow"]}</button>
      </div>
    </div>
    <div class="carousel" data-carousel>
      <div class="carousel__track">
{gallery}
      </div>
    </div>
  </div>
</section>

''' if c["gallery"] else ""
    reviews_section = f'''<section class="section" id="reviews">
  <div class="container">
    <div class="section__head" data-reveal>
      <p class="eyebrow">Слово тем, кто уже провёл</p>
      <h2 class="section__title">Отзывы <span class="mark">детских центров</span></h2>
    </div>
    <div class="reviews">
{reviews}
    </div>
  </div>
</section>

''' if c["reviews"] else ""
    reviews_link = '<a href="#reviews">Отзывы</a>' if c["reviews"] else ""
    phones = "".join(f'<a href="tel:{tel(p)}">{E(p)}</a>' for p in ct["phones"] if p)
    map_html = f'<div class="contacts__map" data-map-src="{E(ct["map_script"])}"></div>' if ct.get("map_script") else ""
    head_icons = {
        "instagram": '<svg viewBox="0 0 24 24" aria-hidden="true"><rect x="3" y="3" width="18" height="18" rx="5" fill="none" stroke="currentColor" stroke-width="2"/><circle cx="12" cy="12" r="4" fill="none" stroke="currentColor" stroke-width="2"/><circle cx="17.3" cy="6.7" r="1.2" fill="currentColor"/></svg>',
        "whatsapp": '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M12 3a9 9 0 0 0-7.7 13.6L3 21l4.5-1.2A9 9 0 1 0 12 3z" fill="none" stroke="currentColor" stroke-width="2" stroke-linejoin="round"/><path d="M9 8.5c0 3 2.5 6 6 6.5l1.2-1.6-2-1-.9.8c-1-.4-1.8-1.3-2.2-2.2l.8-.9-1-2z" fill="currentColor"/></svg>',
        "telegram": '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M21 4 3 11l5 2 2 6 3-4 5 4z" fill="none" stroke="currentColor" stroke-width="2" stroke-linejoin="round"/><path d="m8 13 9-6-7 8" fill="none" stroke="currentColor" stroke-width="2" stroke-linejoin="round"/></svg>',
    }
    header_social = "".join(
        f'<a class="icon-link" href="{E(ct[k])}" target="_blank" rel="noopener" aria-label="{SOCIAL_NAMES[k]}">{s}</a>'
        for k, s in head_icons.items() if ct.get(k))
    npe = '''<label class="field"><span>Ваше имя</span><input type="text" name="name" autocomplete="name" required maxlength="100"></label>
    <label class="field"><span>Ваш телефон</span><input type="tel" name="phone" autocomplete="tel" required maxlength="30" placeholder="+7 (___) ___-__-__"></label>
    <label class="field"><span>Ваш email</span><input type="email" name="email" autocomplete="email" required maxlength="120"></label>'''
    q, about, inc, prod, why = c["questions"], c["about"], c["included"], c["prodlenka"], c["why"]
    kicker = hero.get("kicker") or "Для руководителей детских центров и клубов"
    lead = hero.get("lead") or ""
    note = hero.get("note") or ""
    title, descr = plain(c["meta"]["title"]), c["meta"]["description"]
    lager_sub = c["lager"].get("subtitle") or ""
    why_paras = [t for t in (why.get("text") or "").split("\n") if t.strip()]
    why_lead = rich(why_paras[0]) if why_paras else ""
    why_rest = rich("\n".join(why_paras[1:]))

    return f'''<!doctype html>
<html lang="ru">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{E(title)}</title>
<meta name="description" content="{E(descr)}">
<meta name="theme-color" content="#fbf7ec">
<meta property="og:type" content="website">
<meta property="og:title" content="{E(title)}">
<meta property="og:description" content="{E(descr)}">
<meta property="og:image" content="{E(hero["image"])}">
<script>document.documentElement.className = 'js'</script>
<link rel="preconnect" href="https://fonts.googleapis.com">
<link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
<link href="https://fonts.googleapis.com/css2?family=Caveat:wght@600;700&family=Nunito:wght@400;600;700;800;900&display=swap" rel="stylesheet">
<link rel="stylesheet" href="{version("css/style.css")}">
</head>
<body>

<header class="header" id="top">
  <div class="container header__in">
    <a class="logo" href="#top" aria-label="Программы для детских центров — наверх">
      <span class="logo__mark" aria-hidden="true">{PLANE}</span>
      <span class="logo__text"><b>Программы</b><small>для детских центров</small></span>
    </a>
    <nav class="nav" id="nav" aria-label="Основное меню">
      <a href="#about">О нас</a>
      <a href="#lager">Лагерь</a>
      <a href="#prodlenka">Продлёнка</a>
      {reviews_link}
      <a href="#contacts">Контакты</a>
    </nav>
    <div class="header__right">
      {header_social}
      <a class="btn btn--primary btn--sm" href="#questions">Узнать подробности</a>
      <button class="burger" type="button" aria-label="Меню" aria-expanded="false" aria-controls="nav"><span></span><span></span><span></span></button>
    </div>
  </div>
</header>

<main>
<section class="hero">
  <div class="container hero__in">
    <div class="hero__text">
      <p class="kicker">{E(kicker)}</p>
      <h1>{mark(hero["title"])}</h1>
      {f'<p class="hero__lead">{E(lead)}</p>' if lead else ''}
      <ul class="hero__list">
        {"".join(f'<li><span class="tick">{ICONS["check"]}</span>{E(b)}</li>' for b in hero["bullets"] if b)}
      </ul>
      <div class="hero__actions">
        <button class="btn btn--primary btn--lg" type="button" data-open="quiz">Подобрать программу{ICONS["arrow"]}</button>
        <button class="btn btn--ghost btn--lg" type="button" data-open="lead" data-form="Заявка с главного экрана">Оставить заявку</button>
      </div>
      <ul class="stats">{stats_html}</ul>
    </div>
    <div class="hero__art" aria-hidden="true">
      {snaps}
      {f'<p class="hero__note">{E(note)}{SQUIGGLE}</p>' if note else ''}
      {PLANE}{STAR}{STAR}{HEART}
    </div>
  </div>
</section>

<div class="ticker" aria-hidden="true">
  <div class="ticker__track"><div class="ticker__set">{ticker}</div><div class="ticker__set">{ticker}</div></div>
</div>

<section class="section" id="about">
  <div class="container about">
    <div class="about__photo" data-reveal>
      <div class="about__frame"><img src="{E(about["image"])}" alt="Анна Коломеец" loading="lazy" decoding="async" width="750" height="1000"></div>
      <p class="about__sign">Анна, автор программ{HEART}</p>
    </div>
    <div class="about__text">
      <p class="eyebrow" data-reveal>Кто пишет программы</p>
      <h2 class="section__title section__title--left" data-reveal>{mark(about["title"])}</h2>
      <div class="prose" data-reveal>{rich(about["text"])}</div>
      {facts_html(about.get("facts"))}
    </div>
  </div>
</section>

<section class="section section--paper" id="lager">
  <div class="container">
    <div class="section__head" data-reveal>
      <p class="eyebrow">Каталог</p>
      <h2 class="section__title">{mark(c["lager"]["title"])}</h2>
      {f'<p class="section__sub">{E(lager_sub)}</p>' if lager_sub else ''}
    </div>
    {filters}
    <div class="cards" id="cards">
{cards}
    </div>
    <p class="cards__empty" id="cards-empty" hidden>Смен такой длительности пока нет.</p>{more_block}
  </div>
</section>

<section class="section section--forest" id="included">
  <div class="container included">
    <div class="included__text">
      <p class="eyebrow eyebrow--light" data-reveal>Комплект</p>
      <h2 class="section__title section__title--left" data-reveal>{mark(inc["title"])}</h2>
      <p class="lead" data-reveal>{E(inc["lead"])}</p>
      {checklist(inc["items"], "checklist checklist--cols")}
    </div>
    <div class="included__media" data-reveal>
      <div class="phone"><video src="{E(inc["video"])}" muted loop playsinline preload="none" controls></video></div>
      <p class="included__caption">{E(inc["caption"])}</p>
      <p class="included__more">Больше информации в <span class="socials socials--sm">{social_links(c, ui["small_social_icons"], 30, ("instagram", "whatsapp", "telegram", "telegram_channel"))}</span></p>
    </div>
  </div>
</section>

<section class="section" id="prodlenka">
  <div class="container">
    <div class="section__head" data-reveal>
      <p class="eyebrow">Группа продлённого дня</p>
      <h2 class="section__title">{mark(prod["title"])}</h2>
      <p class="section__sub">{E(prod["subtitle"])}</p>
    </div>
    <div class="months">
{chr(10).join(month(m, i + 1) for i, m in enumerate(months))}
    </div>
    <div class="panel" data-reveal>
      <h3>{E(prod["included_title"])}</h3>
      {checklist(prod["included_items"])}
    </div>
  </div>
</section>

<section class="section section--sun" id="why">
  <div class="container why">
    <div class="why__head">
      <p class="eyebrow" data-reveal>Наш подход</p>
      <h2 class="section__title section__title--left" data-reveal>{mark(why["title"])}</h2>
      <div class="why__lead" data-reveal>{why_lead}</div>
    </div>
    <div class="prose why__text" data-reveal>{why_rest}</div>
  </div>
</section>

{gallery_section}{reviews_section}<section class="section section--forest questions" id="questions">
  <div class="container questions__in">
    <div class="questions__text" data-reveal>
      <p class="eyebrow eyebrow--light">Свяжемся и всё расскажем</p>
      <h2 class="section__title section__title--left">{mark(q["title"])}</h2>
      <p class="lead">{E(q["subtitle"])}</p>
      <div class="questions__img"><img src="{E(q["image"])}" alt="" loading="lazy" decoding="async"></div>
    </div>
    <form class="form form--card" data-lead-form data-form="Остались вопросы" novalidate data-reveal>
      <label class="field"><span>Имя</span><input type="text" name="name" autocomplete="name" required maxlength="100"></label>
      <label class="field"><span>Телефон</span><input type="tel" name="phone" autocomplete="tel" placeholder="+7 (___) ___-__-__" required maxlength="30"></label>
      <label class="field"><span>Email</span><input type="email" name="email" autocomplete="email" required maxlength="120"></label>
      {HP}
      <button class="btn btn--primary btn--lg btn--block" type="submit">Отправить заявку</button>
      {STATUS}
      <p class="consent">{CONSENT}</p>
    </form>
  </div>
</section>

<section class="section" id="contacts">
  <div class="container">
    <div class="section__head" data-reveal>
      <p class="eyebrow">Всегда на связи</p>
      <h2 class="section__title">Контакты</h2>
    </div>
    <div class="contacts">
      <ul class="contacts__list" data-reveal>
        <li><span class="contacts__ico">{ICONS["phone"]}</span><div><span>Телефон</span>{phones}</div></li>
        <li><span class="contacts__ico">{ICONS["pin"]}</span><div><span>Адрес</span>{E(ct["address"])}</div></li>
        <li><span class="contacts__ico">{ICONS["mail"]}</span><div><span>Почта</span><a href="mailto:{E(ct["email"])}">{E(ct["email"])}</a></div></li>
        <li><span class="contacts__ico">{ICONS["chat"]}</span><div><span>Мы в соцсетях</span><span class="socials">{social_links(c, ui["social_icons"], 44, ("telegram", "instagram", "whatsapp", "telegram_channel", "max"))}</span></div></li>
      </ul>
      {map_html}
    </div>
  </div>
</section>
</main>

<footer class="footer">
  <div class="container footer__in">
    <p class="footer__brand"><b>Программы для детских центров</b><span>от команды детского центра «Пластилин»</span></p>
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
    <div class="quiz__bar" aria-hidden="true"><i data-step-bar></i></div>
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
