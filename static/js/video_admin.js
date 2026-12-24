/*
 * Subida de vídeo desde la página del recurso en el admin (SPEC 14, 3.3).
 *
 * 1. Comprueba la extensión y el tamaño, y pide la subida a Django (crear/).
 * 2. Sube el archivo directamente a Bunny por TUS, con la firma que devuelve Django.
 * 3. Avisa a Django al terminar (subido/) y consulta el estado cada 10 segundos (estado/).
 *
 * Los textos de error y las URL vienen del servidor en data-video-panel.
 * Necesita tus.min.js.
 */
(() => {
  'use strict';

  const CADA_10_S = 10000;
  // Unos 5 minutos de corte. La cuenta vuelve a cero cada vez que la subida avanza.
  const REINTENTOS = [0, 3000, 5000, 10000, 20000, 30000, 60000, 60000, 60000, 60000];

  const iniciar = (panel) => {
    const config = JSON.parse(panel.dataset.videoPanel);
    const parte = (nombre) => panel.querySelector(`[data-video-${nombre}]`);
    const estado = parte('estado');
    const elegir = parte('elegir');
    const subiendo = parte('subiendo');
    const archivo = parte('archivo');
    const botonSubir = parte('subir');
    const barra = parte('barra');
    const porcentaje = parte('porcentaje');
    const error = parte('error');

    let subida = null;
    let temporizador = null;

    const mostrarError = (texto) => {
      error.textContent = texto || '';
      error.hidden = !texto;
      // La clase solo con texto: su CSS en el admin (display: block) anula `hidden`.
      error.className = texto ? 'errornote' : '';
    };

    const pintarProgreso = (valor) => {
      barra.value = valor;
      porcentaje.textContent = `${valor} %`;
    };

    const pedir = async (url, datos = {}) => {
      const cuerpo = new FormData();
      Object.entries(datos).forEach(([clave, valor]) => cuerpo.append(clave, valor));
      const csrf = document.querySelector('[name="csrfmiddlewaretoken"]');
      let respuesta;
      let json;
      try {
        respuesta = await fetch(url, {
          method: 'POST',
          body: cuerpo,
          credentials: 'same-origin',
          headers: { 'X-CSRFToken': csrf ? csrf.value : '' },
        });
        json = await respuesta.json();
      } catch (e) {
        // Sin red, o una página de error o de inicio de sesión en lugar de JSON.
        throw new Error(config.mensajes.servidor);
      }
      if (!respuesta.ok) throw new Error(json.error || config.mensajes.servidor);
      return json;
    };

    // --- Estado ---

    const consultarEstado = async () => {
      clearTimeout(temporizador);
      let seguir = true;
      try {
        const datos = await pedir(config.urls.estado);
        if (subida) return;
        estado.innerHTML = datos.html; // HTML escapado por Django (format_html).
        botonSubir.textContent = datos.boton;
        seguir = datos.en_curso;
      } catch (e) {
        // Se reintenta en la siguiente consulta.
      }
      if (seguir && !subida) temporizador = setTimeout(consultarEstado, CADA_10_S);
    };

    // --- Subida ---

    const avisarAlCerrar = (e) => {
      e.preventDefault();
      e.returnValue = '';
    };

    const empezar = () => {
      clearTimeout(temporizador);
      mostrarError('');
      pintarProgreso(0);
      elegir.hidden = true;
      estado.hidden = true;
      subiendo.hidden = false;
      window.addEventListener('beforeunload', avisarAlCerrar);
    };

    const terminar = (texto) => {
      subida = null;
      elegir.hidden = false;
      estado.hidden = false;
      subiendo.hidden = true;
      botonSubir.disabled = false;
      window.removeEventListener('beforeunload', avisarAlCerrar);
      mostrarError(texto);
    };

    const revisar = (fichero) => {
      const extension = fichero.name.includes('.') ? fichero.name.split('.').pop().toLowerCase() : '';
      if (!config.extensiones.includes(extension)) return config.mensajes.extension;
      if (!fichero.size) return config.mensajes.vacio;
      if (fichero.size > config.max_bytes) return config.mensajes.grande;
      return '';
    };

    const subir = async () => {
      const fichero = archivo.files[0];
      if (!fichero) {
        archivo.click();
        return;
      }
      const problema = revisar(fichero);
      if (problema) {
        mostrarError(problema);
        return;
      }

      botonSubir.disabled = true;
      mostrarError('');
      let datos;
      try {
        datos = await pedir(config.urls.crear, { nombre: fichero.name, tamano: fichero.size });
      } catch (e) {
        terminar(e.message);
        return;
      }

      subida = new window.tus.Upload(fichero, {
        endpoint: datos.endpoint,
        retryDelays: REINTENTOS,
        // La librería no reintenta si el navegador está sin red, que es justo el corte a superar.
        onShouldRetry: (err) => {
          const status = err.originalResponse ? err.originalResponse.getStatus() : 0;
          return status < 400 || status >= 500 || status === 409 || status === 423;
        },
        storeFingerprintForResuming: false,
        headers: {
          AuthorizationSignature: datos.firma,
          AuthorizationExpire: String(datos.expira),
          VideoId: datos.guid,
          LibraryId: String(datos.libreria),
        },
        metadata: { filetype: fichero.type, title: datos.titulo },
        onProgress: (enviados, total) => pintarProgreso(Math.floor((enviados / total) * 100)),
        onError: () => terminar(config.mensajes.cortada),
        onSuccess: async () => {
          try {
            await pedir(datos.url_subido);
          } catch (e) {
            // Si el aviso no llega, el estado se corrige al consultar a Bunny.
          }
          archivo.value = '';
          terminar('');
          consultarEstado();
        },
      });
      empezar();
      subida.start();
    };

    botonSubir.addEventListener('click', subir);
    archivo.addEventListener('change', () => mostrarError(''));
    parte('cancelar').addEventListener('click', () => {
      if (!subida) return;
      subida.abort();
      terminar('');
      estado.textContent = config.mensajes.cancelada;
    });

    elegir.hidden = false;
    if (config.en_curso) consultarEstado();
  };

  document.addEventListener('DOMContentLoaded', () => {
    document.querySelectorAll('[data-video-panel]').forEach(iniciar);
  });
})();
