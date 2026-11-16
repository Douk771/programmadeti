(function () {
  'use strict';

  var saved = null;      // то, что сейчас опубликовано
  var content = null;    // рабочая копия
  var tab = 'programs';
  var $ = function (id) { return document.getElementById(id); };

  // ---------- helpers ----------
  function el(tag, attrs, children) {
    var n = document.createElement(tag);
    Object.keys(attrs || {}).forEach(function (k) {
      var v = attrs[k];
      if (k === 'class') n.className = v;
      else if (k === 'text') n.textContent = v;
      else if (k.slice(0, 2) === 'on') n.addEventListener(k.slice(2), v);
      else if (v === true) n.setAttribute(k, '');
      else if (v !== false && v != null) n.setAttribute(k, v);
    });
    (children || []).forEach(function (c) { if (c) n.appendChild(typeof c === 'string' ? document.createTextNode(c) : c); });
    return n;
  }
  function clone(o) { return JSON.parse(JSON.stringify(o)); }
  function api(method, path, body, raw) {
    var opt = { method: method, headers: {}, credentials: 'same-origin' };
    if (raw) { opt.body = body; opt.headers['Content-Type'] = 'application/octet-stream'; }
    else if (body !== undefined) { opt.body = JSON.stringify(body); opt.headers['Content-Type'] = 'application/json'; }
    return fetch(path, opt).then(function (r) {
      return r.json().catch(function () { return {}; }).then(function (data) {
        if (r.status === 401 && path !== '/api/login') { showLogin(); }
        if (!r.ok) throw new Error(data.error || ('Ошибка ' + r.status));
        return data;
      });
    });
  }
  var toastTimer;
  function toast(text, isError) {
    var t = $('toast');
    t.textContent = text;
    t.className = 'toast' + (isError ? ' is-error' : '');
    t.hidden = false;
    clearTimeout(toastTimer);
    toastTimer = setTimeout(function () { t.hidden = true; }, isError ? 7000 : 3000);
  }
  function dirty() { return JSON.stringify(content) !== JSON.stringify(saved); }
  function touch() { $('savebar').hidden = !dirty(); }

  // ---------- image upload (уменьшаем в браузере до 1600px) ----------
  function shrink(file) {
    return new Promise(function (resolve, reject) {
      var img = new Image();
      img.onload = function () {
        var k = Math.min(1, 1600 / Math.max(img.width, img.height));
        var c = document.createElement('canvas');
        c.width = Math.round(img.width * k);
        c.height = Math.round(img.height * k);
        c.getContext('2d').drawImage(img, 0, 0, c.width, c.height);
        URL.revokeObjectURL(img.src);
        c.toBlob(function (b) { b ? resolve(b) : reject(new Error('Не удалось обработать картинку')); }, 'image/jpeg', 0.85);
      };
      img.onerror = function () { reject(new Error('Файл не похож на картинку')); };
      img.src = URL.createObjectURL(file);
    });
  }
  function upload(file) {
    return shrink(file).then(function (blob) { return api('POST', '/api/upload', blob, true); }).then(function (r) { return r.path; });
  }

  // ---------- field builders ----------
  function field(label, obj, key, opts) {
    opts = opts || {};
    var input;
    if (opts.type === 'textarea') {
      input = el('textarea', { class: opts.tall ? 'tall' : '' });
      input.value = obj[key] || '';
    } else if (opts.type === 'lines') {
      input = el('textarea', {});
      input.value = (obj[key] || []).join('\n');
    } else {
      input = el('input', { type: opts.type || 'text', min: opts.min, max: opts.max });
      input.value = obj[key] == null ? '' : obj[key];
    }
    input.addEventListener('input', function () {
      if (opts.type === 'lines') obj[key] = input.value.split('\n').map(function (s) { return s.trim(); }).filter(Boolean);
      else if (opts.type === 'number') obj[key] = Number(input.value) || 0;
      else obj[key] = input.value;
      touch();
    });
    return el('label', { class: 'f' }, [el('span', { text: label }), input, opts.hint ? el('small', { text: opts.hint }) : null]);
  }
  function check(label, obj, key) {
    var input = el('input', { type: 'checkbox' });
    input.checked = !!obj[key];
    input.addEventListener('change', function () { obj[key] = input.checked; touch(); });
    return el('label', { class: 'check' }, [input, label]);
  }
  function picture(label, obj, key, opts) {
    opts = opts || {};
    var img = el('img', { src: obj[key] ? '/' + obj[key] : '', alt: '' });
    var file = el('input', { type: 'file', accept: 'image/jpeg,image/png,image/webp' });
    var note = el('small', { text: opts.hint || 'JPG, PNG или WebP. Картинка уменьшится автоматически.' });
    file.addEventListener('change', function () {
      if (!file.files[0]) return;
      note.textContent = 'Загружаем…';
      upload(file.files[0]).then(function (path) {
        obj[key] = path;
        (opts.also || []).forEach(function (k) { obj[k] = path; });
        img.src = '/' + path;
        note.textContent = 'Загружено. Не забудьте сохранить изменения.';
        touch();
      }).catch(function (e) { note.textContent = e.message; toast(e.message, true); });
    });
    var clear = opts.optional ? el('button', { type: 'button', class: 'btn btn--sm', text: 'Убрать', onclick: function () { obj[key] = ''; img.src = ''; touch(); } }) : null;
    return el('div', { class: 'f' }, [el('span', { text: label }), el('div', { class: 'pic' }, [img, file, clear]), note]);
  }
  function group(title, children) {
    return el('section', { class: 'group' }, [el('h2', { text: title })].concat(children));
  }

  // ---------- editor dialog ----------
  var editorDone = null;
  function openEditor(title, nodes, done) {
    $('editor-title').textContent = title;
    var body = $('editor-body');
    body.textContent = '';
    nodes.forEach(function (n) { body.appendChild(n); });
    editorDone = done;
    $('editor').showModal();
  }
  $('editor-form').addEventListener('submit', function () { if (editorDone) editorDone(true); editorDone = null; });
  function cancelEditor() { var d = editorDone; editorDone = null; $('editor').close(); if (d) d(false); }
  $('editor-cancel').addEventListener('click', cancelEditor);
  $('editor-cancel2').addEventListener('click', cancelEditor);
  $('editor').addEventListener('cancel', function (e) { e.preventDefault(); cancelEditor(); });

  // ---------- lists (программы и месяцы) ----------
  function listView(cfg) {
    var items = cfg.items();
    var wrap = el('div', { class: 'rows' });
    var shown = 0;
    items.forEach(function (item, i) {
      if (cfg.splitAt && !item.hidden) {
        if (shown === cfg.splitAt()) wrap.appendChild(el('p', { class: 'divider', text: 'Ниже — под кнопкой «Показать ещё»' }));
        shown++;
      }
      var isMore = cfg.splitAt && !item.hidden && shown > cfg.splitAt();
      wrap.appendChild(el('div', { class: 'row' + (item.hidden ? ' is-hidden' : '') + (isMore ? ' is-more' : '') }, [
        el('img', { src: item.image ? '/' + item.image : '', alt: '' }),
        el('div', {}, [
          el('div', { class: 'row__title' }, [item.title || 'Без названия',
            item.is_new ? el('span', { class: 'tag', text: 'NEW' }) : null,
            item.hidden ? el('span', { class: 'tag tag--grey', text: 'скрыта' }) : null]),
          el('div', { class: 'row__meta', text: [item.duration, item.price, item.old_price ? 'было ' + item.old_price : ''].filter(Boolean).join(' · ') })
        ]),
        el('div', { class: 'row__actions' }, [
          el('button', { type: 'button', class: 'btn btn--sm', text: '↑', 'aria-label': 'Выше', disabled: i === 0, onclick: function () { move(items, i, -1); } }),
          el('button', { type: 'button', class: 'btn btn--sm', text: '↓', 'aria-label': 'Ниже', disabled: i === items.length - 1, onclick: function () { move(items, i, 1); } }),
          el('button', { type: 'button', class: 'btn btn--sm', text: item.hidden ? 'Показать' : 'Скрыть', onclick: function () { item.hidden = !item.hidden; refresh(); } }),
          el('button', { type: 'button', class: 'btn btn--sm btn--primary', text: 'Изменить', onclick: function () { edit(items, i, false); } }),
          el('button', { type: 'button', class: 'btn btn--sm btn--danger', text: 'Удалить', onclick: function () {
            if (confirm('Удалить «' + (item.title || 'карточку') + '»? Это можно отменить кнопкой «Отменить изменения», пока вы не сохранили.')) { items.splice(i, 1); refresh(); }
          } })
        ])
      ]));
    });
    function move(arr, i, d) { var x = arr.splice(i, 1)[0]; arr.splice(i + d, 0, x); refresh(); }
    function edit(arr, i, isNew) {
      var before = clone(arr[i]);
      openEditor(isNew ? cfg.addTitle : 'Изменить: ' + (arr[i].title || ''), cfg.form(arr[i]), function (ok) {
        if (!ok) { if (isNew) arr.splice(i, 1); else arr[i] = before; }
        refresh();
      });
    }
    cfg.add = function () { items.unshift(cfg.blank()); edit(items, 0, true); };
    return wrap;
  }

  var views = {
    programs: function () {
      var lager = content.lager;
      var cfg = {
        items: function () { return lager.programs; },
        splitAt: function () { return lager.visible_count; },
        addTitle: 'Новая программа',
        blank: function () { return { id: '', title: '', duration: '10 дней', price: '', old_price: '', is_new: true, desc: '', image: '', detail_title: '', detail_price: '', detail_body: '', detail_image: '', detail_new: false, hidden: false }; },
        form: function (p) {
          return [
            field('Название', p, 'title'),
            el('div', { class: 'grid2' }, [field('Длительность', p, 'duration', { hint: 'Например: 10 дней' }), check('Значок NEW', p, 'is_new')]),
            el('div', { class: 'grid2' }, [field('Цена', p, 'price', { hint: 'Как на сайте: 13 600 руб' }), field('Старая цена (зачёркнутая)', p, 'old_price', { hint: 'Можно оставить пустой' })]),
            field('Короткое описание на карточке', p, 'desc', { type: 'textarea' }),
            picture('Картинка карточки', p, 'image'),
            el('h3', { text: 'Окно «Подробнее»' }),
            field('Заголовок в окне', p, 'detail_title', { hint: 'Если пусто — возьмётся название' }),
            field('Цена в окне', p, 'detail_price', { hint: 'Если пусто — возьмётся цена с карточки' }),
            field('Полное описание', p, 'detail_body', { type: 'textarea', tall: true, hint: 'Каждая строка — абзац. Строка, начинающаяся с «-», станет пунктом списка. **Текст в двойных звёздочках** станет жирным.' }),
            picture('Картинка в окне', p, 'detail_image', { optional: true, hint: 'Необязательно: без неё покажется картинка карточки.' })
          ];
        }
      };
      var list = listView(cfg);
      return [
        el('h1', { text: 'Программы для лагеря' }),
        el('p', { class: 'muted', text: 'Порядок здесь — порядок на сайте. Изменения появятся на сайте после кнопки «Сохранить и опубликовать».' }),
        el('div', { class: 'toolbar' }, [
          el('button', { type: 'button', class: 'btn btn--primary', text: '+ Добавить программу', onclick: function () { cfg.add(); } }),
          (function () { var f = field('Показывать сразу', lager, 'visible_count', { type: 'number', min: 1, max: 60 }); f.querySelector('input').addEventListener('change', refresh); return f; })()
        ]),
        field('Заголовок раздела', lager, 'title'),
        field('Подзаголовок', lager, 'subtitle'),
        el('p', { class: 'divider', text: 'Программы' }),
        list
      ];
    },

    months: function () {
      var pr = content.prodlenka;
      var cfg = {
        items: function () { return pr.months; },
        addTitle: 'Новая программа продлёнки',
        blank: function () { return { id: '', title: '', price: '', desc: '', image: '', hidden: false }; },
        form: function (m) {
          return [field('Название', m, 'title'), field('Цена', m, 'price'), field('Описание', m, 'desc', { type: 'textarea' }), picture('Картинка', m, 'image')];
        }
      };
      var list = listView(cfg);
      return [
        el('h1', { text: 'Программы для продлёнки' }),
        el('p', { class: 'muted', text: 'Карточки месяцев и список «Программа включает в себя».' }),
        el('div', { class: 'toolbar' }, [el('button', { type: 'button', class: 'btn btn--primary', text: '+ Добавить месяц', onclick: function () { cfg.add(); } })]),
        list,
        el('p', { class: 'divider', text: 'Тексты раздела' }),
        group('Заголовки', [field('Заголовок раздела', pr, 'title'), field('Подзаголовок', pr, 'subtitle')]),
        group('Что входит', [field('Заголовок списка', pr, 'included_title'), field('Пункты списка', pr, 'included_items', { type: 'lines', hint: 'Каждый пункт с новой строки.' })])
      ];
    },

    texts: function () {
      var c = content;
      return [
        el('h1', { text: 'Тексты' }),
        el('p', { class: 'muted', text: 'Заголовки и тексты разделов главной страницы.' }),
        group('Главный экран', [field('Плашка над заголовком', c.hero, 'kicker'), field('Заголовок', c.hero, 'title', { hint: 'Слова в **двойных звёздочках** выделяются жёлтым маркером.' }), field('Текст под заголовком', c.hero, 'lead', { type: 'textarea' }), field('Пункты с галочками', c.hero, 'bullets', { type: 'lines', hint: 'Каждый пункт с новой строки.' }), field('Рукописная пометка у фото', c.hero, 'note'), picture('Картинка для превью ссылки', c.hero, 'image', { hint: 'Показывается, когда ссылкой на сайт делятся в мессенджерах и соцсетях. На самой странице стоят обложки первых трёх смен из каталога.' })]),
        group('О нас', [field('Заголовок', c.about, 'title'), field('Текст', c.about, 'text', { type: 'textarea', tall: true, hint: 'Каждая строка — абзац.' }), field('Цифры под текстом', c.about, 'facts', { type: 'lines', hint: 'Каждая с новой строки: крупная часть, тире, подпись. Например: 600+ детей — побывали в нашем лагере.' }), picture('Фото', c.about, 'image')]),
        group('Что входит в программу смены', [field('Заголовок', c.included, 'title'), field('Вводная строка', c.included, 'lead'), field('Пункты списка', c.included, 'items', { type: 'lines', hint: 'Каждый пункт с новой строки.' }), field('Подпись под видео', c.included, 'caption')]),
        group('Почему мы', [field('Заголовок', c.why, 'title'), field('Текст', c.why, 'text', { type: 'textarea', tall: true, hint: 'Каждая строка — абзац.' })]),
        group('Форма «Остались вопросы»', [field('Заголовок', c.questions, 'title'), field('Подзаголовок', c.questions, 'subtitle')]),
        group('Квиз', [field('Варианты формата программы', c.quiz, 'formats', { type: 'lines', hint: 'Каждый вариант с новой строки.' })]),
        group('Для поисковиков', [field('Заголовок вкладки', c.meta, 'title'), field('Описание страницы', c.meta, 'description', { type: 'textarea' })])
      ];
    },

    contacts: function () {
      var c = content.contacts;
      var https = 'Полная ссылка, начинается с https://. Пустое поле убирает значок с сайта.';
      return [
        el('h1', { text: 'Контакты' }),
        el('p', { class: 'muted', text: 'Телефоны, адрес и ссылки на соцсети в шапке и в разделе «Контакты».' }),
        group('Связь', [field('Телефоны', c, 'phones', { type: 'lines', hint: 'Каждый номер с новой строки.' }), field('Адрес', c, 'address'), field('Почта', c, 'email')]),
        group('Соцсети и мессенджеры', [field('Telegram', c, 'telegram', { hint: https }), field('Telegram-канал', c, 'telegram_channel', { hint: https }), field('WhatsApp', c, 'whatsapp', { hint: https }), field('Instagram', c, 'instagram', { hint: https }), field('MAX', c, 'max', { hint: https })])
      ];
    },

    photos: function () {
      function grid(items, opts) {
        var wrap = el('div', { class: 'tiles' });
        items.forEach(function (item, i) {
          var phone = null;
          if (opts.phone) {
            var cb = el('input', { type: 'checkbox' });
            cb.checked = !!item.phone;
            cb.addEventListener('change', function () { item.phone = cb.checked; touch(); });
            phone = el('label', { class: 'check' }, [cb, 'Рамка телефона']);
          }
          wrap.appendChild(el('div', { class: 'tile' }, [
            el('img', { src: '/' + item.thumb, alt: '', loading: 'lazy' }),
            el('div', { class: 'tile__actions' }, [
              el('button', { type: 'button', class: 'btn btn--sm', text: '←', 'aria-label': 'Раньше', disabled: i === 0, onclick: function () { items.splice(i - 1, 0, items.splice(i, 1)[0]); refresh(); } }),
              el('button', { type: 'button', class: 'btn btn--sm', text: '→', 'aria-label': 'Позже', disabled: i === items.length - 1, onclick: function () { items.splice(i + 1, 0, items.splice(i, 1)[0]); refresh(); } }),
              el('button', { type: 'button', class: 'btn btn--sm btn--danger', text: 'Удалить', onclick: function () { if (confirm('Удалить это фото?')) { items.splice(i, 1); refresh(); } } })
            ]),
            phone
          ]));
        });
        return wrap;
      }
      function adder(items, opts) {
        var file = el('input', { type: 'file', accept: 'image/jpeg,image/png,image/webp', multiple: true });
        var note = el('small', { class: 'muted', text: 'Можно выбрать сразу несколько файлов.' });
        file.addEventListener('change', function () {
          var files = Array.prototype.slice.call(file.files);
          if (!files.length) return;
          var done = 0, failed = 0;
          note.textContent = 'Загружаем 0 из ' + files.length + '…';
          files.reduce(function (chain, f) {
            return chain.then(function () {
              return upload(f).then(function (path) {
                var item = { thumb: path, full: path };
                if (opts.phone) item.phone = false;
                items.push(item);
                done++;
              }).catch(function () { failed++; }).then(function () { note.textContent = 'Загружаем ' + (done + failed) + ' из ' + files.length + '…'; });
            });
          }, Promise.resolve()).then(function () {
            refresh();
            toast(failed ? 'Загружено ' + done + ', не удалось ' + failed : 'Загружено: ' + done + '. Не забудьте сохранить.', !!failed);
          });
        });
        return el('div', { class: 'toolbar' }, [el('label', { class: 'f' }, [el('span', { text: opts.label }), file]), note]);
      }
      return [
        el('h1', { text: 'Фото и отзывы' }),
        el('p', { class: 'muted', text: 'Новые фото добавляются в конец, порядок меняется стрелками. Если удалить все фото, раздел пропадёт с сайта.' }),
        group('Фотогалерея — ' + content.gallery.length + ' фото', [adder(content.gallery, { label: 'Добавить фото в галерею' }), grid(content.gallery, {})]),
        group('Отзывы — ' + content.reviews.length, [adder(content.reviews, { label: 'Добавить скриншоты отзывов', phone: true }),
          el('p', { class: 'muted', text: '«Рамка телефона» подходит для вертикальных скриншотов переписки.' }), grid(content.reviews, { phone: true })])
      ];
    },

    leads: function () {
      var box = el('div', { class: 'leads-wrap' }, [el('p', { class: 'muted', text: 'Загружаем…' })]);
      api('GET', '/api/leads').then(function (r) {
        box.textContent = '';
        if (!r.leads.length) { box.appendChild(el('p', { class: 'muted', text: 'Заявок пока нет.' })); return; }
        var table = el('table', { class: 'leads' }, [el('thead', {}, [el('tr', {}, [el('th', { text: 'Когда' }), el('th', { text: 'Форма' }), el('th', { text: 'Данные' })])])]);
        var tb = el('tbody');
        r.leads.forEach(function (l) {
          var dl = el('dl');
          Object.keys(l.fields).forEach(function (k) { dl.appendChild(el('dt', { text: k })); dl.appendChild(el('dd', { text: l.fields[k] })); });
          tb.appendChild(el('tr', {}, [el('td', { text: l.time }), el('td', { text: l.form }), el('td', {}, [dl])]));
        });
        table.appendChild(tb);
        box.appendChild(table);
      }).catch(function (e) { box.textContent = e.message; });
      return [el('h1', { text: 'Заявки' }), el('p', { class: 'muted', text: 'Последние 300 заявок с сайта, новые сверху.' }), box];
    }
  };

  function refresh() {
    var view = $('view');
    var y = window.scrollY;
    view.textContent = '';
    views[tab]().forEach(function (n) { view.appendChild(n); });
    document.querySelectorAll('#tabs button').forEach(function (b) {
      var active = b.dataset.tab === tab;
      b.classList.toggle('is-active', active);
      if (active) {
        b.setAttribute('aria-current', 'page');
        $('current-section').textContent = b.textContent.trim();
      } else {
        b.removeAttribute('aria-current');
      }
    });
    touch();
    window.scrollTo(0, y);
  }

  // ---------- top-level actions ----------
  $('tabs').addEventListener('click', function (e) {
    var b = e.target.closest('[data-tab]');
    if (!b) return;
    tab = b.dataset.tab;
    refresh();
    window.scrollTo(0, 0);
  });
  $('save').addEventListener('click', function () {
    var btn = $('save');
    btn.disabled = true;
    api('PUT', '/api/content', content).then(function (r) {
      saved = r.content;
      content = clone(saved);
      refresh();
      toast('Сохранено и опубликовано на сайте');
    }).catch(function (e) { toast('Не сохранено: ' + e.message, true); }).then(function () { btn.disabled = false; });
  });
  $('discard').addEventListener('click', function () {
    if (!confirm('Отменить все несохранённые изменения?')) return;
    content = clone(saved);
    refresh();
  });
  $('logout').addEventListener('click', function () {
    if (dirty() && !confirm('Есть несохранённые изменения. Выйти без сохранения?')) return;
    api('POST', '/api/logout').then(showLogin, showLogin);
  });
  window.addEventListener('beforeunload', function (e) { if (content && dirty()) { e.preventDefault(); e.returnValue = ''; } });

  // ---------- login ----------
  function showLogin() {
    content = saved = null;
    $('app').hidden = true;
    $('login').hidden = false;
  }
  function showApp() {
    return api('GET', '/api/content').then(function (c) {
      saved = c;
      content = clone(c);
      $('login').hidden = true;
      $('app').hidden = false;
      $('site-link').href = location.protocol + '//' + location.host.replace(/^admin\./, '') + '/';
      refresh();
    });
  }
  $('login-form').addEventListener('submit', function (e) {
    e.preventDefault();
    var form = e.target;
    $('login-error').textContent = '';
    api('POST', '/api/login', { password: form.password.value }).then(function () {
      form.reset();
      return showApp();
    }).catch(function (err) { $('login-error').textContent = err.message; });
  });

  api('GET', '/api/session').then(function (s) {
    if (s.authed) return showApp();
    if (!s.configured) $('login-hint').textContent = 'Пароль ещё не задан. На сервере выполните: python3 server.py set-password';
    showLogin();
  }).catch(showLogin);
})();
