/* ==========================================================================
   Suma Claridad — comportamiento de la interfaz (SPEC 06)
   Portado de maqueta_sumaclaridad/js/app.js, solo la parte real:
   hojas (menú y módulos) con cenefa, validación de formularios,
   mostrar contraseña y carrusel. Lo simulado de la maqueta no se porta.
   SPEC 06b: póster del vídeo que carga el reproductor de Bunny al pulsar play.
   SPEC 05: acordeón de preguntas frecuentes y enlaces del menú a una sección de la misma página.
   SPEC 05b: el selector de ámbito del pie envía su formulario al cambiar.
   La validación de Django es la que manda: esta solo ayuda en el navegador.
   ========================================================================== */
(function () {
  'use strict';

  const $ = (s, r = document) => r.querySelector(s);
  const $$ = (s, r = document) => Array.from(r.querySelectorAll(s));
  let lastTrigger = null;

  /* ---------- Hojas (menú y módulos) ---------- */

  function focusables(root) {
    return $$('a[href], button:not([disabled]), select, input:not([disabled]), textarea:not([disabled]), [tabindex]:not([tabindex="-1"])', root)
      .filter((el) => !el.closest('[hidden]'));
  }

  /* El motivo de los lados arranca y termina en tramo recto, para no cortar un semicírculo contra la esquina. */
  function cenefaShift(length, prefer) {
    const period = 400;
    const arcs = [[28, 72], [228, 272]];
    const cuts = (start) => {
      const end = start + length;
      const k0 = Math.floor(start / period) - 1;
      const k1 = Math.floor(end / period) + 1;
      for (let k = k0; k <= k1; k++) {
        for (const [a, b] of arcs) {
          const A = k * period + a;
          const B = k * period + b;
          const overlap = Math.min(B, end) - Math.max(A, start);
          if (overlap > 0.5 && overlap < b - a - 0.5) return true;
        }
      }
      return false;
    };
    let best = 0;
    let bestDist = Infinity;
    for (let start = 0; start < period; start++) {
      if (cuts(start)) continue;
      let dist = Math.abs(start - prefer) % period;
      dist = Math.min(dist, period - dist);
      if (dist < bestDist) { bestDist = dist; best = start; }
    }
    return `-${best}px`;
  }

  let cenefaObserver;
  function fitCenefa(sheet) {
    const paper = $('.sheet__paper', sheet);
    if (!paper) return;
    const top = $('.sheet__edge--top', paper);
    const bottom = $('.sheet__edge--bottom', paper);
    const left = $('.sheet__edge--left', paper);
    const right = $('.sheet__edge--right', paper);
    if (!top || !left) return;
    const width = top.getBoundingClientRect().width;
    const height = left.getBoundingClientRect().height;
    if (width < 10 || height < 10) return;
    top.style.setProperty('--cenefa-phase', cenefaShift(width, 160));
    if (bottom) bottom.style.setProperty('--cenefa-phase', cenefaShift(width, 360));
    left.style.setProperty('--cenefa-phase', cenefaShift(height, 160));
    if (right) right.style.setProperty('--cenefa-phase', cenefaShift(height, 360));
  }

  function watchCenefa(sheet) {
    const paper = $('.sheet__paper', sheet);
    if (!paper) return;
    if (!cenefaObserver && 'ResizeObserver' in window) {
      cenefaObserver = new ResizeObserver((entries) => {
        entries.forEach((entry) => {
          const open = entry.target.closest('.sheet');
          if (open && !open.hidden) fitCenefa(open);
        });
      });
    }
    if (cenefaObserver) cenefaObserver.observe(paper);
    requestAnimationFrame(() => fitCenefa(sheet));
  }

  function openSheetById(id, trigger) {
    const s = document.getElementById(id);
    if (!s) return;
    s.hidden = false;
    document.body.classList.add('is-locked');
    lastTrigger = trigger || lastTrigger;
    if (trigger) trigger.setAttribute('aria-expanded', 'true');
    watchCenefa(s);
    const c = $('[data-sheet-close]', s);
    if (c) c.focus();
  }

  function closeSheet(s) {
    if (!s) return;
    s.hidden = true;
    document.body.classList.remove('is-locked');
    $$(`[data-sheet-open="${s.id}"]`).forEach((b) => b.setAttribute('aria-expanded', 'false'));
    if (lastTrigger && document.contains(lastTrigger)) lastTrigger.focus();
    lastTrigger = null;
  }

  /* ---------- Formularios ---------- */

  function setError(input, msg) {
    const field = input.closest('.field');
    if (!field) return;
    field.classList.add('field--error');
    input.setAttribute('aria-invalid', 'true');
    const errorId = `${input.id || input.name}-error`;
    let e = document.getElementById(errorId);
    if (!e) {
      e = document.createElement('p');
      e.className = 'field__error';
      e.id = errorId;
      field.appendChild(e);
    }
    e.textContent = msg;
    const ids = (input.getAttribute('aria-describedby') || '').split(' ').filter(Boolean);
    if (!ids.includes(e.id)) { ids.push(e.id); input.setAttribute('aria-describedby', ids.join(' ')); }
  }

  function clearErrors(form) {
    $$('.field__error', form).forEach((e) => {
      $$(`[aria-describedby~="${e.id}"]`, form).forEach((i) => {
        const ids = i.getAttribute('aria-describedby').split(' ').filter((x) => x !== e.id);
        if (ids.length) i.setAttribute('aria-describedby', ids.join(' ')); else i.removeAttribute('aria-describedby');
      });
      e.remove();
    });
    $$('.field--error', form).forEach((f) => f.classList.remove('field--error'));
    $$('[aria-invalid]', form).forEach((i) => i.removeAttribute('aria-invalid'));
    const s = $('[data-error-summary]', form);
    if (s) s.hidden = true;
  }

  function showSummary(form, errors) {
    const s = $('[data-error-summary]', form);
    if (!s) return;
    $('.alert__title', s).textContent = `Revisa ${errors.length} campos antes de continuar`;
    $('ul', s).innerHTML = '';
    errors.forEach(([i, m]) => {
      const li = document.createElement('li');
      const a = document.createElement('a');
      a.href = `#${i.id}`;
      a.textContent = m;
      li.appendChild(a);
      $('ul', s).appendChild(li);
    });
    s.hidden = false;
    s.focus();
  }

  function validate(form) {
    clearErrors(form);
    const errors = [];
    $$('input, select, textarea', form).forEach((i) => {
      if (i.disabled || i.type === 'hidden' || i.type === 'submit') return;
      let msg = '';
      if (i.type === 'checkbox') {
        if (i.required && !i.checked) msg = i.dataset.msgRequired || 'Marca esta casilla para continuar.';
      } else {
        const v = i.value.trim();
        if (i.required && !v) msg = i.dataset.msgRequired || 'Completa este campo.';
        else if (v && i.type === 'email' && !/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(v)) msg = 'Escribe un email válido, por ejemplo nombre@empresa.com.';
        else if (v && i.minLength > 0 && v.length < i.minLength) msg = i.dataset.msgMinlength || `Usa al menos ${i.minLength} caracteres.`;
        else if (i.dataset.match) {
          const other = $(i.dataset.match, form);
          if (other && other.value !== i.value) msg = 'Las contraseñas no coinciden.';
        }
      }
      if (msg) { setError(i, msg); errors.push([i, msg]); }
    });
    if (errors.length === 1) errors[0][0].focus();
    else if (errors.length > 1) showSummary(form, errors);
    return errors.length === 0;
  }

  /* ---------- Contador de caracteres ---------- */

  function updateCounter(field) {
    const out = document.getElementById(field.dataset.counter);
    if (out) out.textContent = `${field.value.length} / ${field.maxLength}`;
  }

  document.addEventListener('input', (e) => {
    const field = e.target.closest('[data-counter]');
    if (field) updateCounter(field);
  });

  /* ---------- Carrusel ---------- */

  function initCarousels() {
    $$('[data-carousel]').forEach((root) => {
      const slides = $$('[data-carousel-slide]', root);
      const nav = $('[data-carousel-nav]', root);
      const dots = $('[data-carousel-dots]', root);
      if (slides.length <= 1) {
        if (nav) nav.hidden = true;
        slides.forEach((s) => { s.hidden = false; });
        return;
      }
      if (nav) nav.hidden = false;
      let i = Number(root.dataset.index || 0);
      if (dots && !dots.dataset.ready) {
        dots.innerHTML = slides.map((_, n) =>
          `<button type="button" class="carousel__dot" data-carousel-goto="${n}" aria-label="Ir a la opinión ${n + 1}"></button>`
        ).join('');
        dots.dataset.ready = '1';
      }
      const go = (n) => {
        i = ((n % slides.length) + slides.length) % slides.length;
        root.dataset.index = String(i);
        slides.forEach((s, k) => { s.hidden = k !== i; });
        $$('[data-carousel-goto]', root).forEach((d, k) => {
          if (k === i) d.setAttribute('aria-current', 'true');
          else d.removeAttribute('aria-current');
        });
      };
      root._carouselGo = go;
      go(i);
    });
  }

  /* ---------- Vídeo: póster + play que carga el iframe de Bunny ---------- */

  // La URL firmada va en data-embed-src del .video__frame. Sin JS no hay vídeo: el <noscript> muestra un aviso.
  function playVideo(button) {
    const frame = button.closest('.video__frame');
    if (!frame || !frame.dataset.embedSrc) return;
    const src = frame.dataset.embedSrc;
    const iframe = document.createElement('iframe');
    iframe.src = src + (src.includes('?') ? '&' : '?') + 'autoplay=true';
    iframe.title = frame.dataset.videoTitle || 'Vídeo del módulo';
    iframe.allow = 'autoplay; encrypted-media; picture-in-picture; fullscreen';
    iframe.allowFullscreen = true;
    iframe.referrerPolicy = 'strict-origin-when-cross-origin';
    iframe.style.cssText = 'position:absolute;inset:0;width:100%;height:100%;border:0';
    $$('.video__poster, [data-video-play]', frame).forEach((el) => el.remove());
    frame.appendChild(iframe);
    iframe.focus();
  }

  /* ---------- Eventos delegados ---------- */

  document.addEventListener('click', (e) => {
    const open = e.target.closest('[data-sheet-open]');
    if (open) { e.preventDefault(); openSheetById(open.dataset.sheetOpen, open); return; }

    const close = e.target.closest('[data-sheet-close]');
    if (close) { closeSheet(close.closest('.sheet')); return; }

    // Enlace del menú a una sección de esta misma página: no hay recarga que cierre la hoja.
    const anchor = e.target.closest('.sheet a[href*="#"]');
    if (anchor && anchor.hash && anchor.pathname === location.pathname && anchor.search === location.search) {
      closeSheet(anchor.closest('.sheet'));
      return;
    }

    const play = e.target.closest('[data-video-play]');
    if (play) { e.preventDefault(); playVideo(play); return; }

    if (e.target.classList && e.target.classList.contains('sheet')) { closeSheet(e.target); return; }

    const carouselRoot = e.target.closest('[data-carousel]');
    if (carouselRoot && carouselRoot._carouselGo) {
      const current = Number(carouselRoot.dataset.index || 0);
      if (e.target.closest('[data-carousel-prev]')) { e.preventDefault(); carouselRoot._carouselGo(current - 1); return; }
      if (e.target.closest('[data-carousel-next]')) { e.preventDefault(); carouselRoot._carouselGo(current + 1); return; }
      const goto = e.target.closest('[data-carousel-goto]');
      if (goto) { e.preventDefault(); carouselRoot._carouselGo(Number(goto.dataset.carouselGoto)); return; }
    }

    const pw = e.target.closest('[data-toggle-password]');
    if (pw) {
      const input = $(pw.dataset.togglePassword);
      if (!input) return;
      const show = input.type === 'password';
      input.type = show ? 'text' : 'password';
      pw.textContent = show ? 'Ocultar' : 'Mostrar';
      pw.setAttribute('aria-pressed', String(show));
      return;
    }

    const dismiss = e.target.closest('[data-dismiss]');
    if (dismiss) { const m = dismiss.closest('.sysmsg'); if (m) m.hidden = true; }
  });

  document.addEventListener('keydown', (e) => {
    const open = $('.sheet:not([hidden])');
    if (!open) return;
    if (e.key === 'Escape') { e.preventDefault(); closeSheet(open); return; }
    if (e.key === 'Tab') {
      const f = focusables(open);
      if (!f.length) return;
      const first = f[0];
      const last = f[f.length - 1];
      if (e.shiftKey && document.activeElement === first) { e.preventDefault(); last.focus(); }
      else if (!e.shiftKey && document.activeElement === last) { e.preventDefault(); first.focus(); }
    }
  });

  // Preguntas frecuentes: una abierta a la vez. "toggle" no burbujea, por eso se captura.
  document.addEventListener('toggle', (e) => {
    const d = e.target;
    if (!(d instanceof HTMLDetailsElement) || !d.open) return;
    const group = d.closest('[data-single]');
    if (!group) return;
    $$('details[open]', group).forEach((o) => { if (o !== d) o.open = false; });
  }, true);

  // Ámbito legal del pie: el servidor guarda la cookie y vuelve a esta página. Sin JS, botón "Aplicar".
  document.addEventListener('change', (e) => {
    const select = e.target.closest('[data-scope-select]');
    if (select && select.form) select.form.submit();
  });

  // Si la validación del navegador falla, no se envía. Si pasa, el formulario se envía a Django.
  document.addEventListener('submit', (e) => {
    const form = e.target.closest('form[data-validate]');
    if (form && !validate(form)) e.preventDefault();
  });

  document.addEventListener('DOMContentLoaded', () => {
    initCarousels();
    // El texto puede venir ya escrito: Django lo devuelve cuando hay un error.
    $$('[data-counter]').forEach(updateCounter);
  });
})();
