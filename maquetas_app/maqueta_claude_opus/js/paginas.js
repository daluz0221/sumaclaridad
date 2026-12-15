/* ==========================================================================
   Lógica de maqueta por pantalla (datos de ejemplo; sin backend)
   ========================================================================== */
(function () {
  'use strict';

  var J = window.JAP, C = J.ctx, page = document.body.dataset.page;
  var ARROW = '<svg width="22" height="22" viewBox="0 0 22 22" fill="none" stroke="currentColor" stroke-width="1.6" aria-hidden="true"><path d="M4 11h13M12 5l6 6-6 6"/></svg>';

  function esc(s) { return String(s).replace(/&/g, '&amp;').replace(/</g, '&lt;'); }

  function badge(kind, label) { return '<span class="badge badge--' + kind + '">' + label + '</span>'; }

  function moduleRow(m, href, badgeHTML, extraLabel) {
    return '<li class="mrow"><a href="' + href + '"' + (extraLabel ? ' aria-label="' + esc(extraLabel) + '"' : '') + '>' +
      '<span class="mrow__n">' + J.pad(m.n) + '</span>' +
      '<span class="mrow__t">' + esc(J.modTitle(m)) + '</span>' +
      '<span class="mrow__x">' + (C.lang === 'en' ? 'Video, support text and PDFs' : 'Vídeo, texto de apoyo y PDF') + '</span>' +
      '<span class="mrow__b">' + (badgeHTML || '') + '</span>' +
      '<span class="mrow__go">' + ARROW + '</span></a></li>';
  }

  /* ---------- 6.1 Home: índice informativo de módulos ---------- */
  if (page === 'home') {
    var h = document.getElementById('home-modules');
    if (h) {
      h.innerHTML = J.modules.map(function (m) {
        var href = C.user ? 'modulo.html?m=' + m.slug : 'ingreso.html';
        return moduleRow(m, href, '', J.modTitle(m) + (C.user ? '' : (C.lang === 'en' ? ' — log in to open' : ' — entra para abrirlo')));
      }).join('');
    }
  }

  /* ---------- 6.8 Módulos del curso ---------- */
  if (page === 'modulos') {
    var done = J.completedByState[C.state] || [];
    var list = document.getElementById('module-list');
    list.innerHTML = J.modules.map(function (m) {
      var ok = done.indexOf(m.slug) > -1;
      return moduleRow(m, 'modulo.html?m=' + m.slug + (ok ? '&estado=completado' : ''),
        ok ? badge('completado', C.lang === 'en' ? 'Completed' : 'Completado') : badge('pendiente', C.lang === 'en' ? 'Pending' : 'Pendiente'));
    }).join('');
    var missing = 6 - done.length;
    var el;
    if ((el = document.getElementById('prog-text'))) el.textContent = done.length + (C.lang === 'en' ? ' of 6 modules completed' : ' de 6 módulos completados');
    if ((el = document.getElementById('prog-bar'))) el.style.width = (done.length / 6 * 100) + '%';
    if ((el = document.getElementById('missing'))) {
      el.textContent = C.lang === 'en'
        ? missing + (missing === 1 ? ' module' : ' modules') + ' still waiting for the team to mark them as completed.'
        : 'Faltan ' + missing + (missing === 1 ? ' módulo' : ' módulos') + ' por aprobación del equipo.';
    }
  }

  /* ---------- 6.9 Detalle de módulo ---------- */
  if (page === 'modulo') {
    var idx = 0;
    J.modules.forEach(function (m, i) { if (m.slug === C.curMod) idx = i; });
    var cur = J.modules[idx], prev = J.modules[idx - 1], next = J.modules[idx + 1];
    var title = J.modTitle(cur);
    document.title = J.pad(cur.n) + ' · ' + title + ' — Jefes a Punto';
    document.querySelectorAll('[data-fill="n"]').forEach(function (e) { e.textContent = J.pad(cur.n); });
    document.querySelectorAll('[data-fill="title"]').forEach(function (e) { e.textContent = title; });

    var idxBar = document.getElementById('modidx');
    if (idxBar) {
      idxBar.innerHTML = J.modules.map(function (m) {
        return '<a href="modulo.html?m=' + m.slug + '"' + (m.slug === cur.slug ? ' aria-current="page"' : '') + '>' + J.pad(m.n) + ' · ' + esc(J.modTitle(m)) + '</a>';
      }).join('');
    }
    var pv = document.getElementById('nav-prev'), nx = document.getElementById('nav-next');
    if (prev) { pv.href = 'modulo.html?m=' + prev.slug; pv.setAttribute('aria-label', (C.lang === 'en' ? 'Previous: ' : 'Anterior: ') + J.modTitle(prev)); } else { pv.setAttribute('aria-disabled', 'true'); pv.removeAttribute('href'); }
    if (next) { nx.href = 'modulo.html?m=' + next.slug; nx.setAttribute('aria-label', (C.lang === 'en' ? 'Next: ' : 'Siguiente: ') + J.modTitle(next)); } else { nx.setAttribute('aria-disabled', 'true'); nx.removeAttribute('href'); }
  }

  /* ---------- 6.10 Opinión: contador ---------- */
  if (page === 'opinion') {
    var ta = document.getElementById('op-text'), cnt = document.getElementById('op-count');
    if (ta && cnt) {
      var upd = function () { cnt.textContent = ta.value.length + ' / 600'; };
      ta.addEventListener('input', upd); upd();
    }
  }

  /* ---------- 6.11 Legales ---------- */
  if (page === 'legal') {
    var DOCS = {
      privacidad: { es: 'Privacidad', en: 'Privacy' },
      terminos: { es: 'Términos', en: 'Terms' },
      consentimiento: { es: 'Consentimiento', en: 'Consent' }
    };
    var AMB = {
      latam: { es: 'LATAM', en: 'LATAM' },
      espana: { es: 'España', en: 'Spain' },
      eeuu: { es: 'Estados Unidos', en: 'United States' }
    };
    var L = C.lang;
    var doc = C.qs.get('doc'); if (!DOCS[doc]) doc = 'privacidad';
    var amb = C.getAmbito();
    var docTitles = {
      privacidad: L === 'en' ? 'Privacy policy' : 'Política de privacidad',
      terminos: L === 'en' ? 'Terms of use' : 'Términos de uso',
      consentimiento: L === 'en' ? 'Data consent' : 'Consentimiento de datos'
    };
    document.title = docTitles[doc] + ' · ' + AMB[amb][L] + ' — Jefes a Punto';
    document.getElementById('legal-title').textContent = docTitles[doc];
    document.getElementById('legal-scope').textContent = (L === 'en' ? 'Scope: ' : 'Ámbito: ') + AMB[amb][L];

    function mk(items, key, label, makeHref, active) {
      return Object.keys(items).map(function (k) {
        return '<a href="' + makeHref(k) + '"' + (k === active ? ' aria-current="true"' : '') + '>' + items[k][L] + '</a>';
      }).join('');
    }
    document.getElementById('legal-docs').innerHTML = mk(DOCS, 'doc', '', function (k) { return 'legal.html?doc=' + k + '&ambito=' + amb; }, doc);
    document.getElementById('legal-scopes').innerHTML = mk(AMB, 'ambito', '', function (k) { return 'legal.html?doc=' + doc + '&ambito=' + k; }, amb);

    var apart = L === 'en'
      ? ['Data controller', 'Data we ask for', 'Retention', 'Your rights']
      : ['Responsable', 'Datos que se piden', 'Conservación', 'Derechos'];
    document.getElementById('legal-parts').innerHTML = apart.map(function (a, i) {
      return '<section class="apart"><h3>' + String(i + 1).padStart(2, '0') + ' · ' + a + '</h3><div>' +
        '<p class="pending">' + (L === 'en' ? 'Legal text pending' : 'Texto legal pendiente') + '</p>' +
        '<div class="skel" aria-hidden="true"><i></i><i></i><i></i></div></div></section>';
    }).join('');
    // recordar el ámbito elegido sin bloquear su cambio
    C.store('jap-ambito', amb);
  }
})();
