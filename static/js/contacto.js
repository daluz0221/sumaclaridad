/*
 * reCAPTCHA v3 del formulario de contacto (SPEC 11, 3.4).
 *
 * Al enviar, pide a Google un token de la acción "contacto" y lo pone en el campo oculto
 * recaptcha_token; después envía el formulario. El token caduca a los 2 minutos: por eso se
 * pide al enviar y no al cargar la página.
 *
 * Se registra después de app.js (va en extra_js): si su validación ya canceló el envío
 * (defaultPrevented), no hace nada. Si el script de Google no cargó, el formulario se envía
 * sin token y el servidor responde con el error que ofrece WhatsApp.
 * No modifica app.js.
 */
(() => {
  'use strict';

  const ACCION = 'contacto';

  document.addEventListener('submit', (e) => {
    const form = e.target.closest('form[data-recaptcha]');
    if (!form || e.defaultPrevented) return;
    if (typeof window.grecaptcha === 'undefined') return;

    e.preventDefault();
    const boton = form.querySelector('[type="submit"]');
    if (boton) boton.disabled = true;
    const campo = form.querySelector('input[name="recaptcha_token"]');

    const enviar = (token) => {
      if (campo) campo.value = token || '';
      // form.submit() no vuelve a lanzar "submit": no se repite la validación ni este manejador.
      form.submit();
    };

    window.grecaptcha.ready(() => {
      window.grecaptcha
        .execute(form.dataset.recaptcha, { action: ACCION })
        .then(enviar, () => enviar(''));
    });
  });

  // Al volver atrás desde la página de gracias, el navegador puede restaurar el botón desactivado.
  window.addEventListener('pageshow', () => {
    document.querySelectorAll('form[data-recaptcha] [type="submit"]').forEach((b) => { b.disabled = false; });
  });
})();
