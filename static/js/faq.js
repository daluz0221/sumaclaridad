/*
 * Acordeón de preguntas frecuentes suave y de altura fija (SPEC 11, 3.7).
 *
 * - Toma el control de cada .faq[data-single]: cambia data-single por data-faq-suave para que
 *   el cierre instantáneo de app.js no actúe, y mantiene una pregunta abierta a la vez.
 * - Anima la altura del <details> al abrir y al cerrar. La que se cierra y la que se abre se
 *   animan a la vez y con la misma duración: la suma de alturas no supera la reservada.
 * - Reserva como min-height el alto de la lista con su pregunta más larga abierta, para que
 *   la sección de abajo no se mueva.
 * - Con prefers-reduced-motion, sin animación (la altura sigue fija). Sin JS, <details> nativo.
 * No toca styles.css ni app.js: los estilos van en línea.
 */
(() => {
  'use strict';

  const DURACION = 300;
  const EASING = 'ease';
  const sinMovimiento = window.matchMedia('(prefers-reduced-motion: reduce)');

  const animaciones = new WeakMap();

  function altoCerrado(item) {
    const summary = item.querySelector('summary');
    // offsetHeight - clientHeight: los bordes del <details>.
    return summary.offsetHeight + (item.offsetHeight - item.clientHeight);
  }

  function terminar(item) {
    const anim = animaciones.get(item);
    if (anim) {
      anim.cancel();
      animaciones.delete(item);
    }
    item.style.overflow = '';
  }

  function animar(item, desde, hasta, alAcabar) {
    item.style.overflow = 'hidden';
    const anim = item.animate({ height: [`${desde}px`, `${hasta}px`] }, { duration: DURACION, easing: EASING });
    anim.cerrando = Boolean(alAcabar);
    animaciones.set(item, anim);
    anim.onfinish = () => {
      animaciones.delete(item);
      item.style.overflow = '';
      if (alAcabar) alAcabar();
    };
  }

  function abrir(item) {
    const desde = item.getBoundingClientRect().height;
    terminar(item);
    item.open = true;
    if (sinMovimiento.matches) return;
    animar(item, desde, item.offsetHeight);
  }

  function cerrar(item) {
    const desde = item.getBoundingClientRect().height;
    terminar(item);
    if (sinMovimiento.matches) {
      item.open = false;
      return;
    }
    // Sigue abierta durante la animación; se cierra al terminar.
    animar(item, desde, altoCerrado(item), () => { item.open = false; });
  }

  // Abierta "de verdad": las que se están cerrando aún tienen open, pero no cuentan.
  function estaAbierta(item) {
    const anim = animaciones.get(item);
    return item.open && !(anim && anim.cerrando);
  }

  function reservarAltura(lista, items) {
    const abiertas = items.map((item) => item.open);
    lista.style.minHeight = '';
    let maximo = 0;
    items.forEach((item, i) => {
      items.forEach((otro, j) => { otro.open = i === j; });
      maximo = Math.max(maximo, lista.offsetHeight);
    });
    items.forEach((item, i) => { item.open = abiertas[i]; });
    lista.style.minHeight = `${Math.ceil(maximo)}px`;
  }

  function iniciar(lista) {
    const items = Array.from(lista.querySelectorAll(':scope > details'));
    if (!items.length) return;
    lista.removeAttribute('data-single');
    lista.setAttribute('data-faq-suave', '');
    // Con min-height, el grid estiraría las filas: se quedan arriba y el hueco va al final.
    lista.style.alignContent = 'start';

    items.forEach((item) => {
      item.querySelector('summary').addEventListener('click', (e) => {
        e.preventDefault();
        if (estaAbierta(item)) {
          cerrar(item);
          return;
        }
        items.forEach((otro) => {
          if (otro !== item && estaAbierta(otro)) cerrar(otro);
        });
        abrir(item);
      });
    });

    const recalcular = () => {
      // Con una animación en curso, las alturas no son las finales: se espera a que acabe.
      if (items.some((item) => animaciones.has(item))) {
        setTimeout(recalcular, DURACION);
        return;
      }
      reservarAltura(lista, items);
    };
    recalcular();

    let espera;
    window.addEventListener('resize', () => {
      clearTimeout(espera);
      espera = setTimeout(recalcular, 150);
    });
    if (document.fonts && document.fonts.ready) document.fonts.ready.then(recalcular);
  }

  function arrancar() {
    document.querySelectorAll('.faq[data-single]').forEach(iniciar);
  }

  if (document.readyState === 'loading') {
    document.addEventListener('DOMContentLoaded', arrancar);
  } else {
    arrancar();
  }
})();
