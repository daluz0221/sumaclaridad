/* ==========================================================================
   Jefes a Punto — cromo compartido de la maqueta
   Cabecera (anónima / con sesión), lámina de menú, pie, idioma ES/EN,
   estados de la maqueta (?estado=...) y acordeón.
   Esto es solo para demostrar la interfaz; no hay backend.
   ========================================================================== */
(function () {
  'use strict';

  var J = window.JAP;
  var qs = new URLSearchParams(location.search);
  var body = document.body;

  function store(k, v) {
    try { if (v === undefined) return localStorage.getItem(k); localStorage.setItem(k, v); } catch (e) { return null; }
  }

  /* ---------- Idioma ---------- */
  var lang = qs.get('lang') || store('jap-lang') || 'es';
  if (lang !== 'en') lang = 'es';
  store('jap-lang', lang);
  document.documentElement.lang = lang;

  var T = {
    es: {
      skip: 'Saltar al contenido', home: 'Inicio', login: 'Entrar', register: 'Crear cuenta', course: 'Curso',
      account: 'Mi cuenta', logout: 'Salir', menu: 'Menú', closeMenu: 'Cerrar menú', openMenu: 'Abrir menú',
      mainNav: 'Principal', modules: 'Módulos', modulesSub: 'Salta a cualquier módulo. El orden es solo de lectura.',
      menuSub: 'Todo el sitio en un solo lugar.', here: 'Estás aquí', lang: 'Idioma',
      tagline: 'Curso virtual para quienes dirigen equipos.', legal: 'Legal', privacy: 'Privacidad',
      terms: 'Términos', consent: 'Consentimiento', faq: 'Preguntas frecuentes', scope: 'Ámbito legal',
      latam: 'LATAM', spain: 'España', us: 'EE. UU.', fine: '© 2026 Jefes a Punto · Maqueta de interfaz · Textos legales pendientes',
      states: 'Estados de la maqueta', index: '← Índice de pantallas', ofModule: 'Módulo'
    },
    en: {
      skip: 'Skip to content', home: 'Home', login: 'Log in', register: 'Create account', course: 'Course',
      account: 'My account', logout: 'Log out', menu: 'Menu', closeMenu: 'Close menu', openMenu: 'Open menu',
      mainNav: 'Main', modules: 'Modules', modulesSub: 'Jump to any module. The order is only a reading sequence.',
      menuSub: 'The whole site in one place.', here: 'You are here', lang: 'Language',
      tagline: 'Online course for people who lead teams.', legal: 'Legal', privacy: 'Privacy',
      terms: 'Terms', consent: 'Consent', faq: 'FAQ', scope: 'Legal scope',
      latam: 'LATAM', spain: 'Spain', us: 'United States', fine: '© 2026 Jefes a Punto · Interface mockup · Legal text pending',
      states: 'Mockup states', index: '← Screen index', ofModule: 'Module'
    }
  };
  var t = T[lang];

  /* ---------- Estados de la maqueta ---------- */
  var states = (body.dataset.states || '').split('|').filter(Boolean).map(function (s) {
    var i = s.indexOf(':'); return [s.slice(0, i), s.slice(i + 1)];
  });
  var state = qs.get('estado');
  if (!states.some(function (s) { return s[0] === state; })) state = states.length ? states[0][0] : '';
  body.dataset.estado = state;

  var sessionAttr = body.dataset.session || 'anon';
  var isUser = sessionAttr === 'user' || (sessionAttr === 'auto' && state === 'sesion');

  var curMod = qs.get('m') || 'comunicacion';

  function getAmbito() {
    var a = qs.get('ambito') || store('jap-ambito');
    return ['latam', 'espana', 'eeuu'].indexOf(a) > -1 ? a : (lang === 'en' ? 'eeuu' : 'latam');
  }
  function legalHref(doc, ambito) { return 'legal.html?doc=' + doc + '&ambito=' + (ambito || getAmbito()); }
  function homeHref() { return isUser ? 'index.html?estado=sesion' : 'index.html'; }

  J.ctx = { lang: lang, state: state, user: isUser, qs: qs, t: t, curMod: curMod, getAmbito: getAmbito, legalHref: legalHref, store: store };

  function modTitle(m) { return lang === 'en' ? m.en : m.es; }
  J.modTitle = modTitle;
  function pad(n) { return (n < 10 ? '0' : '') + n; }
  J.pad = pad;

  /* ---------- Piezas ---------- */
  function langSwitch(extraClass) {
    return '<div class="lang ' + (extraClass || '') + '" role="group" aria-label="' + t.lang + '">' +
      '<button type="button" data-lang="es" aria-pressed="' + (lang === 'es') + '" lang="es">ES</button><span aria-hidden="true">/</span>' +
      '<button type="button" data-lang="en" aria-pressed="' + (lang === 'en') + '" lang="en">EN</button></div>';
  }

  function navLinks() {
    var cur = body.dataset.nav || '';
    function a(key, href, label, cls) {
      return '<a href="' + href + '"' + (cls ? ' class="' + cls + '"' : '') + (cur === key ? ' aria-current="page"' : '') + '>' + label + '</a>';
    }
    if (isUser) {
      return [
        { key: 'home', href: homeHref(), label: t.home },
        { key: 'course', href: 'cursos.html', label: t.course },
        { key: 'account', href: 'perfil.html', label: t.account },
        { key: 'logout', href: 'index.html', label: t.logout }
      ];
    }
    return [
      { key: 'home', href: homeHref(), label: t.home },
      { key: 'login', href: 'ingreso.html', label: t.login },
      { key: 'register', href: 'registro.html', label: t.register, btn: true }
    ];
  }

  function renderHeader() {
    var host = document.getElementById('site-header');
    if (!host) return;
    var variant = body.dataset.header || '';
    var cur = body.dataset.nav || '';
    var links = navLinks().map(function (l) {
      var cls = l.btn ? ' class="btn btn--sm' + (variant === 'over' ? ' btn--on-dark' : '') + '"' : '';
      return '<a href="' + l.href + '"' + cls + (cur === l.key ? ' aria-current="page"' : '') + '>' + l.label + '</a>';
    }).join('');
    host.innerHTML =
      '<header class="site-header' + (variant ? ' site-header--' + variant : '') + '">' +
      '<div class="wrap site-header__in">' +
      '<a class="brand" href="' + homeHref() + '" aria-label="Jefes a Punto — ' + t.home + '">Jefes a Punto</a>' +
      '<nav class="site-nav" aria-label="' + t.mainNav + '">' + links + '</nav>' +
      langSwitch() +
      '<button type="button" class="menu-btn" data-open-sheet="menu" aria-haspopup="dialog" aria-label="' + t.openMenu + '">' + t.menu + '</button>' +
      '</div></header>';
  }

  function renderFooter() {
    var host = document.getElementById('site-footer');
    if (!host) return;
    var a = getAmbito();
    function chip(key, label) { return '<button type="button" class="chip" data-ambito="' + key + '" aria-pressed="' + (a === key) + '">' + label + '</button>'; }
    host.innerHTML =
      '<footer class="site-footer"><div class="wrap">' +
      '<div class="footer__grid">' +
      '<div class="footer__brand"><a class="brand" href="' + homeHref() + '">Jefes a Punto</a><p class="meta" style="margin-top:8px;max-width:30ch">' + t.tagline + '</p></div>' +
      '<nav aria-label="' + t.legal + '"><h2>' + t.legal + '</h2><ul>' +
      '<li><a href="' + legalHref('privacidad') + '" data-legal="privacidad">' + t.privacy + '</a></li>' +
      '<li><a href="' + legalHref('terminos') + '" data-legal="terminos">' + t.terms + '</a></li>' +
      '<li><a href="' + legalHref('consentimiento') + '" data-legal="consentimiento">' + t.consent + '</a></li>' +
      '<li><a href="index.html#faq' + '">' + t.faq + '</a></li></ul>' +
      '<div class="chips" role="group" aria-label="' + t.scope + '">' + chip('latam', t.latam) + chip('espana', t.spain) + chip('eeuu', t.us) + '</div></nav>' +
      '<div><h2>' + t.lang + '</h2>' + langSwitch() + '</div>' +
      '</div><p class="footer__fine">' + t.fine + '</p></div></footer>';

    host.querySelectorAll('[data-ambito]').forEach(function (b) {
      b.addEventListener('click', function () {
        store('jap-ambito', b.dataset.ambito);
        host.querySelectorAll('[data-ambito]').forEach(function (x) { x.setAttribute('aria-pressed', String(x === b)); });
        host.querySelectorAll('[data-legal]').forEach(function (l) { l.href = legalHref(l.dataset.legal, b.dataset.ambito); });
      });
    });
  }

  /* ---------- Lámina de menú ---------- */
  var sheetEl, sheetOpener;
  var X_ICON = '<svg viewBox="0 0 28 28" fill="none" stroke="currentColor" stroke-width="1.6" aria-hidden="true"><path d="M5 5l18 18M23 5L5 23"/></svg>';

  function buildSheet() {
    sheetEl = document.createElement('div');
    sheetEl.className = 'sheet';
    sheetEl.hidden = true;
    sheetEl.setAttribute('role', 'dialog');
    sheetEl.setAttribute('aria-modal', 'true');
    sheetEl.setAttribute('aria-labelledby', 'sheet-title');
    document.body.appendChild(sheetEl);
    sheetEl.addEventListener('click', function (e) { if (e.target === sheetEl) closeSheet(); });
    document.addEventListener('keydown', function (e) {
      if (sheetEl.hidden) return;
      if (e.key === 'Escape') { closeSheet(); return; }
      if (e.key === 'Tab') {
        var f = sheetEl.querySelectorAll('a[href], button:not([disabled])');
        if (!f.length) return;
        var first = f[0], last = f[f.length - 1];
        if (e.shiftKey && document.activeElement === first) { e.preventDefault(); last.focus(); }
        else if (!e.shiftKey && document.activeElement === last) { e.preventDefault(); first.focus(); }
      }
    });
  }

  function sheetHTML(kind) {
    var items, title, sub, extra = '';
    if (kind === 'modulos') {
      title = t.modules; sub = t.modulesSub;
      items = J.modules.map(function (m) {
        var cur = m.slug === curMod;
        return '<li><a class="sheet__item" href="modulo.html?m=' + m.slug + '"' + (cur ? ' aria-current="page"' : '') + '>' +
          '<span class="pill" aria-hidden="true">' + pad(m.n) + '</span>' +
          '<span class="sheet__label">' + modTitle(m) + (cur ? ' <span class="sheet__here">' + t.here + '</span>' : '') + '</span></a></li>';
      }).join('');
      extra = '<p class="sheet__rule"><a href="modulos.html">' + t.course + ' · ' + J.course.es + '</a></p>';
    } else {
      title = t.menu; sub = t.menuSub;
      var cur = body.dataset.nav || '';
      items = navLinks().map(function (l, i) {
        return '<li><a class="sheet__item" href="' + l.href + '"' + (cur === l.key ? ' aria-current="page"' : '') + '>' +
          '<span class="pill" aria-hidden="true">' + pad(i + 1) + '</span><span class="sheet__label">' + l.label + '</span></a></li>';
      }).join('');
      extra = '<p class="sheet__rule">' + t.lang + '</p>' + langSwitch();
    }
    return '<div class="sheet__paper torn-all"><div class="sheet__panel">' +
      '<button type="button" class="sheet__close" data-close-sheet aria-label="' + t.closeMenu + '">' + X_ICON + '</button>' +
      '<h2 class="sheet__title" id="sheet-title">' + title + '</h2><p class="sheet__sub">' + sub + '</p>' +
      '<nav aria-label="' + title + '"><ul class="sheet__list">' + items + '</ul></nav>' + extra +
      '</div></div>';
  }

  function openSheet(kind, opener) {
    sheetOpener = opener;
    sheetEl.innerHTML = sheetHTML(kind);
    sheetEl.hidden = false;
    document.body.style.overflow = 'hidden';
    sheetEl.querySelector('[data-close-sheet]').focus();
  }
  function closeSheet() {
    sheetEl.hidden = true;
    document.body.style.overflow = '';
    if (sheetOpener) sheetOpener.focus();
  }

  /* ---------- Estados ---------- */
  function applyState() {
    document.querySelectorAll('[data-s]').forEach(function (el) {
      el.hidden = (' ' + el.dataset.s + ' ').indexOf(' ' + state + ' ') === -1;
    });
    document.querySelectorAll('[data-err-in]').forEach(function (el) {
      el.classList.toggle('has-error', (' ' + el.dataset.errIn + ' ').indexOf(' ' + state + ' ') > -1);
      var inp = el.querySelector('.input, input');
      if (inp) {
        if (el.classList.contains('has-error')) inp.setAttribute('aria-invalid', 'true'); else inp.removeAttribute('aria-invalid');
      }
    });
  }

  function renderDemoPanel() {
    if (!states.length) return;
    var base = location.pathname.split('/').pop() || 'index.html';
    function link(s) {
      var p = new URLSearchParams(qs); p.set('estado', s[0]);
      return '<a href="' + base + '?' + p.toString() + '"' + (s[0] === state ? ' aria-current="true"' : '') + '>' + s[1] + '</a>';
    }
    var d = document.createElement('details');
    d.className = 'demo';
    d.innerHTML = '<summary>' + t.states + '</summary><div class="demo__box"><h2>' + t.states + '</h2>' +
      states.map(link).join('') + '<hr><a href="indice.html">' + t.index + '</a></div>';
    document.body.appendChild(d);
  }

  /* ---------- Idioma en contenido (data-en) ---------- */
  function applyLang() {
    if (lang !== 'en') return;
    document.querySelectorAll('[data-en]').forEach(function (el) {
      el.dataset.es = el.innerHTML;
      el.innerHTML = el.dataset.en;
    });
    document.querySelectorAll('[data-en-ph]').forEach(function (el) { el.placeholder = el.dataset.enPh; });
  }

  /* ---------- Acordeón (una abierta a la vez en mobile) ---------- */
  function initAccordions() {
    document.querySelectorAll('.acc').forEach(function (acc) {
      var mq = window.matchMedia('(max-width: 767px)');
      acc.querySelectorAll('.acc__btn').forEach(function (btn) {
        btn.addEventListener('click', function () {
          var open = btn.getAttribute('aria-expanded') === 'true';
          if (!open && mq.matches) {
            acc.querySelectorAll('.acc__btn').forEach(function (o) {
              o.setAttribute('aria-expanded', 'false');
              document.getElementById(o.getAttribute('aria-controls')).hidden = true;
            });
          }
          btn.setAttribute('aria-expanded', String(!open));
          document.getElementById(btn.getAttribute('aria-controls')).hidden = open;
        });
      });
    });
  }

  /* ---------- Arranque ---------- */
  var skip = document.querySelector('.skip');
  if (skip) skip.textContent = t.skip;

  renderHeader();
  renderFooter();
  buildSheet();
  applyState();
  renderDemoPanel();
  applyLang();
  initAccordions();

  document.addEventListener('click', function (e) {
    var op = e.target.closest('[data-open-sheet]');
    if (op) { e.preventDefault(); openSheet(op.dataset.openSheet, op); return; }
    if (e.target.closest('[data-close-sheet]')) { closeSheet(); return; }
    var lb = e.target.closest('[data-lang]');
    if (lb) { store('jap-lang', lb.dataset.lang); var p = new URLSearchParams(location.search); p.set('lang', lb.dataset.lang); location.search = p.toString(); }
  });

  /* Formularios de la maqueta: el envío solo navega a la pantalla siguiente */
  document.querySelectorAll('form[data-next]').forEach(function (f) {
    f.addEventListener('submit', function (e) { e.preventDefault(); location.href = f.dataset.next; });
  });

  document.dispatchEvent(new CustomEvent('jap:ready'));
})();
