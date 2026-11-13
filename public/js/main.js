(function () {
  'use strict';

  var LEAD_URL = '/api/lead';

  // ---------- header ----------
  var header = document.querySelector('.header');
  var nav = document.getElementById('nav');
  var burger = document.querySelector('.burger');
  function onScroll() {
    if (header) header.classList.toggle('is-scrolled', window.scrollY > 40);
  }
  window.addEventListener('scroll', onScroll, { passive: true });
  onScroll();
  if (burger && nav) {
    burger.addEventListener('click', function () {
      var open = nav.classList.toggle('is-open');
      burger.setAttribute('aria-expanded', String(open));
    });
    nav.addEventListener('click', function (e) {
      if (e.target.closest('a')) {
        nav.classList.remove('is-open');
        burger.setAttribute('aria-expanded', 'false');
      }
    });
  }

  // ---------- dialogs ----------
  function openDialog(d) {
    document.querySelectorAll('dialog[open]').forEach(function (o) { if (o !== d) o.close(); });
    if (!d.open) d.showModal();
  }

  function setupLead(btn) {
    var d = document.getElementById('lead');
    var form = d.querySelector('form');
    resetForm(form);
    form.dataset.form = btn.dataset.form || 'Заявка';
    var months = btn.dataset.months === '1';
    var hasProgram = 'program' in btn.dataset;
    var lager = d.querySelector('[data-select="lager"]');
    var mon = d.querySelector('[data-select="months"]');
    lager.hidden = !hasProgram || months;
    mon.hidden = !months;
    var sel = (months ? mon : lager).querySelector('select');
    if (hasProgram) {
      var wanted = btn.dataset.program.trim();
      Array.prototype.forEach.call(sel.options, function (o) {
        if (o.textContent.trim() === wanted) sel.value = o.value;
      });
    }
  }

  document.addEventListener('click', function (e) {
    var opener = e.target.closest('[data-open]');
    if (opener) {
      var d = document.getElementById(opener.dataset.open);
      if (!d) return;
      if (d.id === 'lead') setupLead(opener);
      if (d.id === 'quiz') resetQuiz(d.querySelector('form'));
      openDialog(d);
      return;
    }
    if (e.target.closest('[data-close]')) {
      e.target.closest('dialog').close();
      return;
    }
    // click on the backdrop closes the dialog
    if (e.target.tagName === 'DIALOG') {
      var r = e.target.getBoundingClientRect();
      if (e.clientX < r.left || e.clientX > r.right || e.clientY < r.top || e.clientY > r.bottom) e.target.close();
      return;
    }
    var lb = e.target.closest('[data-lightbox]');
    if (lb) {
      e.preventDefault();
      var box = document.getElementById('lightbox');
      box.querySelector('img').src = lb.getAttribute('href');
      openDialog(box);
    }
  });

  // ---------- каталог: фильтр по длительности и «показать все» ----------
  var cards = document.querySelectorAll('#cards .card');
  var moreBtn = document.getElementById('show-more');
  var empty = document.getElementById('cards-empty');
  var filter = 'all';
  var expanded = false;
  function applyCards() {
    var shown = 0;
    cards.forEach(function (card) {
      var match = filter === 'all' || (' ' + card.dataset.days + ' ').indexOf(' ' + filter + ' ') !== -1;
      var visible = match && (filter !== 'all' || expanded || !card.hasAttribute('data-extra'));
      card.hidden = !visible;
      if (visible) card.style.setProperty('--i', shown++ % 3);
    });
    if (empty) empty.hidden = shown > 0;
    if (moreBtn) {
      moreBtn.parentNode.hidden = filter !== 'all';
      moreBtn.setAttribute('aria-expanded', String(expanded));
      moreBtn.textContent = expanded ? 'Свернуть' : 'Показать все программы';
    }
  }
  if (moreBtn) {
    moreBtn.addEventListener('click', function () {
      expanded = !expanded;
      applyCards();
      if (!expanded) document.getElementById('lager').scrollIntoView();
    });
  }
  document.querySelectorAll('[data-filter]').forEach(function (chip, _, chips) {
    chip.addEventListener('click', function () {
      filter = chip.dataset.filter;
      chips.forEach(function (c) {
        c.classList.toggle('is-active', c === chip);
        c.setAttribute('aria-pressed', String(c === chip));
      });
      applyCards();
    });
  });

  // ---------- carousels ----------
  document.querySelectorAll('[data-carousel]').forEach(function (c) {
    var track = c.querySelector('.carousel__track');
    var scope = c.closest('section') || c;
    function step(dir) {
      var item = track.querySelector('.shot');
      var w = item ? item.getBoundingClientRect().width + 18 : track.clientWidth;
      var max = track.scrollWidth - track.clientWidth;
      var next = track.scrollLeft + dir * w;
      if (next > max + 4) next = 0;
      if (next < -4) next = max;
      track.scrollTo({ left: next, behavior: 'smooth' });
    }
    var prev = scope.querySelector('[data-carousel-prev]');
    var nextBtn = scope.querySelector('[data-carousel-next]');
    if (prev) prev.addEventListener('click', function () { step(-1); });
    if (nextBtn) nextBtn.addEventListener('click', function () { step(1); });
  });

  // ---------- validation ----------
  function phoneDigits(v) { return (v || '').replace(/\D/g, ''); }

  function validateField(el) {
    var ok = true;
    if (el.type === 'radio') {
      var group = el.form.querySelectorAll('input[name="' + el.name + '"]');
      ok = Array.prototype.some.call(group, function (r) { return r.checked; });
      group.forEach(function (r) { r.closest('.radio').classList.toggle('is-invalid', !ok); });
      return ok;
    }
    var v = el.value.trim();
    if (el.required && !v) ok = false;
    else if (el.type === 'tel' && v) ok = phoneDigits(v).length >= 10 && phoneDigits(v).length <= 15;
    else if (el.type === 'email' && v) ok = /^[^\s@]+@[^\s@]+\.[^\s@]{2,}$/.test(v);
    el.classList.toggle('is-invalid', !ok);
    return ok;
  }

  function validate(scope) {
    var ok = true;
    var first = null;
    scope.querySelectorAll('input[required], select[required]').forEach(function (el) {
      if (el.closest('[hidden]')) return;
      if (!validateField(el)) { ok = false; first = first || el; }
    });
    if (first) first.focus();
    return ok;
  }

  function setStatus(form, text, cls) {
    var s = form.querySelector('.form__status');
    s.textContent = text;
    s.className = 'form__status' + (cls ? ' ' + cls : '');
  }

  function resetForm(form) {
    form.reset();
    setStatus(form, '');
    form.querySelectorAll('.is-invalid').forEach(function (el) { el.classList.remove('is-invalid'); });
    form.querySelectorAll('.field, .radio, button[type="submit"], .consent, .form__sub, fieldset, .quiz__nav, .quiz__progress, .quiz__bar')
      .forEach(function (el) { el.style.display = ''; });
  }

  // ---------- quiz ----------
  function showStep(form, n) {
    var steps = form.querySelectorAll('[data-step]');
    steps.forEach(function (s, i) { s.hidden = i !== n; });
    form.dataset.step = n;
    form.querySelector('[data-step-now]').textContent = n + 1;
    form.querySelector('[data-step-total]').textContent = steps.length;
    var bar = form.querySelector('[data-step-bar]');
    if (bar) bar.style.width = ((n + 1) / steps.length * 100) + '%';
    form.querySelector('[data-prev]').hidden = n === 0;
    form.querySelector('[data-next]').hidden = n === steps.length - 1;
    form.querySelector('[data-submit]').hidden = n !== steps.length - 1;
  }
  function resetQuiz(form) { resetForm(form); showStep(form, 0); }

  document.querySelectorAll('.quiz').forEach(function (form) {
    showStep(form, 0);
    form.querySelector('[data-next]').addEventListener('click', function () {
      var n = Number(form.dataset.step);
      if (validate(form.querySelectorAll('[data-step]')[n])) showStep(form, n + 1);
    });
    form.querySelector('[data-prev]').addEventListener('click', function () {
      showStep(form, Number(form.dataset.step) - 1);
    });
    form.addEventListener('keydown', function (e) {
      if (e.key === 'Enter' && !form.querySelector('[data-next]').hidden && e.target.tagName !== 'BUTTON') {
        e.preventDefault();
        form.querySelector('[data-next]').click();
      }
    });
  });

  // ---------- submit ----------
  var LABELS = {
    name: 'Имя', phone: 'Телефон', email: 'Email', program: 'Программа', program_month: 'Программа',
    purpose: 'Для чего ищут программу', format: 'Формат программы', city: 'Город', contact_way: 'Способ связи'
  };

  document.querySelectorAll('[data-lead-form]').forEach(function (form) {
    form.addEventListener('submit', function (e) {
      e.preventDefault();
      if (!validate(form)) return;
      var fields = {};
      new FormData(form).forEach(function (v, k) {
        v = String(v).trim();
        if (k === 'website' || !v) return;
        var el = form.elements[k];
        var node = el && el.closest ? el : (el && el[0]);
        if (node && node.closest('[hidden]') && !form.classList.contains('quiz')) return;
        fields[LABELS[k] || k] = v;
      });
      var payload = {
        form: form.dataset.form || 'Заявка',
        fields: fields,
        website: form.elements.website ? form.elements.website.value : '',
        page: location.href
      };
      var btn = form.querySelector('button[type="submit"]');
      btn.disabled = true;
      setStatus(form, 'Отправляем…');
      fetch(LEAD_URL, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(payload)
      }).then(function (r) {
        if (!r.ok) throw new Error('HTTP ' + r.status);
        return r.json();
      }).then(function () {
        form.querySelectorAll('.field, .radio, button[type="submit"], .consent, .form__sub, fieldset, .quiz__nav, .quiz__progress, .quiz__bar')
          .forEach(function (el) { el.style.display = 'none'; });
        setStatus(form, 'Спасибо! Заявка отправлена, мы свяжемся с вами в ближайшее время.', 'is-ok');
      }).catch(function () {
        setStatus(form, 'Не удалось отправить заявку. Попробуйте ещё раз или напишите нам в WhatsApp или Telegram.', 'is-error');
      }).then(function () { btn.disabled = false; });
    });
    form.addEventListener('input', function (e) {
      if (e.target.classList.contains('is-invalid')) validateField(e.target);
    });
    form.addEventListener('change', function (e) {
      if (e.target.type === 'radio') validateField(e.target);
    });
  });

  // ---------- video: play only when visible ----------
  var video = document.querySelector('.phone video');
  if (video && 'IntersectionObserver' in window) {
    new IntersectionObserver(function (entries) {
      entries.forEach(function (en) {
        if (en.isIntersecting) { video.play().catch(function () {}); } else { video.pause(); }
      });
    }, { threshold: 0.5 }).observe(video);
  }

  // ---------- появление блоков при прокрутке ----------
  var reveals = document.querySelectorAll('[data-reveal]');
  document.querySelectorAll('.months, .facts, .checklist, .reviews').forEach(function (group) {
    Array.prototype.forEach.call(group.children, function (el, i) { el.style.setProperty('--i', i % 4); });
  });
  cards.forEach(function (card, i) { card.style.setProperty('--i', i % 3); });
  if ('IntersectionObserver' in window) {
    var revealer = new IntersectionObserver(function (entries) {
      entries.forEach(function (en) {
        if (!en.isIntersecting) return;
        en.target.classList.add('is-in');
        revealer.unobserve(en.target);
      });
    }, { rootMargin: '0px 0px -8% 0px', threshold: 0.08 });
    reveals.forEach(function (el) { revealer.observe(el); });
  } else {
    reveals.forEach(function (el) { el.classList.add('is-in'); });
  }

  // ---------- карта: подгружается, только когда до неё почти доскроллили ----------
  var map = document.querySelector('[data-map-src]');
  function loadMap() {
    var sc = document.createElement('script');
    sc.async = true;
    sc.src = map.dataset.mapSrc;
    map.appendChild(sc);
  }
  if (map) {
    if ('IntersectionObserver' in window) {
      new IntersectionObserver(function (entries, obs) {
        if (entries.some(function (en) { return en.isIntersecting; })) { obs.disconnect(); loadMap(); }
      }, { rootMargin: '600px 0px' }).observe(map);
    } else {
      loadMap();
    }
  }
})();
