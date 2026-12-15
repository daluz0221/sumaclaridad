(function () {
  "use strict";

  const params = new URLSearchParams(window.location.search);
  const demo = params.get("demo") || "";

  // Expose demo state on <html> for CSS/conditional blocks
  document.documentElement.dataset.demo = demo;

  // Reveal blocks matching [data-demo-show="state"] and hide others in same group
  document.querySelectorAll("[data-demo-group]").forEach((group) => {
    const name = group.getAttribute("data-demo-group");
    const current = params.get(name) || group.getAttribute("data-demo-default") || "";
    group.querySelectorAll("[data-demo-show]").forEach((el) => {
      const wanted = el.getAttribute("data-demo-show");
      const parts = wanted.split("|").map((s) => s.trim());
      const show = parts.includes(current) || (current === "" && parts.includes("default"));
      el.hidden = !show;
    });
  });

  // Simple show/hide by data-if-demo
  function demoMatch(wanted, current) {
    const parts = wanted.split("|").map((s) => s.trim()).filter(Boolean);
    if (parts.includes(current)) return true;
    if (current === "" && parts.includes("default")) return true;
    return false;
  }
  document.querySelectorAll("[data-if-demo]").forEach((el) => {
    el.hidden = !demoMatch(el.getAttribute("data-if-demo"), demo);
  });
  document.querySelectorAll("[data-unless-demo]").forEach((el) => {
    el.hidden = demoMatch(el.getAttribute("data-unless-demo"), demo);
  });

  // Highlight current demo link
  document.querySelectorAll(".demo-panel a[href]").forEach((a) => {
    try {
      const u = new URL(a.href, window.location.href);
      if (u.pathname === window.location.pathname && u.search === window.location.search) {
        a.setAttribute("aria-current", "true");
      }
    } catch (_) {}
  });

  // Menu sheet (lámina)
  const menu = document.getElementById("menu-sheet");
  const openers = document.querySelectorAll("[data-open-menu]");
  const closer = document.querySelectorAll("[data-close-menu]");
  let lastFocus = null;

  function openMenu() {
    if (!menu) return;
    lastFocus = document.activeElement;
    menu.dataset.open = "true";
    menu.setAttribute("aria-hidden", "false");
    document.body.classList.add("menu-open");
    const closeBtn = menu.querySelector("[data-close-menu]");
    if (closeBtn) closeBtn.focus();
  }
  function closeMenu() {
    if (!menu) return;
    menu.dataset.open = "false";
    menu.setAttribute("aria-hidden", "true");
    document.body.classList.remove("menu-open");
    if (lastFocus && lastFocus.focus) lastFocus.focus();
  }
  openers.forEach((btn) => btn.addEventListener("click", openMenu));
  closer.forEach((btn) => btn.addEventListener("click", closeMenu));
  if (menu) {
    menu.addEventListener("click", (e) => {
      if (e.target === menu) closeMenu();
    });
    document.addEventListener("keydown", (e) => {
      if (e.key === "Escape" && menu.dataset.open === "true") closeMenu();
      if (e.key === "Tab" && menu.dataset.open === "true") {
        const focusables = menu.querySelectorAll('button, [href], input, select, textarea, [tabindex]:not([tabindex="-1"])');
        const list = Array.from(focusables).filter((el) => !el.hasAttribute("disabled") && el.offsetParent !== null);
        if (!list.length) return;
        const first = list[0];
        const last = list[list.length - 1];
        if (e.shiftKey && document.activeElement === first) {
          e.preventDefault();
          last.focus();
        } else if (!e.shiftKey && document.activeElement === last) {
          e.preventDefault();
          first.focus();
        }
      }
    });
  }

  // FAQ accordion: one open at a time on mobile; still one at a time always for clarity
  document.querySelectorAll(".faq").forEach((faq) => {
    faq.querySelectorAll(".faq-item__q").forEach((btn) => {
      btn.addEventListener("click", () => {
        const item = btn.closest(".faq-item");
        const wasOpen = item.dataset.open === "true";
        faq.querySelectorAll(".faq-item").forEach((i) => {
          i.dataset.open = "false";
          i.querySelector(".faq-item__q").setAttribute("aria-expanded", "false");
        });
        if (!wasOpen) {
          item.dataset.open = "true";
          btn.setAttribute("aria-expanded", "true");
        }
      });
    });
  });

  // Demo forms: never submit credentials; show local state only
  document.querySelectorAll("form[data-demo-form]").forEach((form) => {
    form.addEventListener("submit", (e) => {
      e.preventDefault();
      const mode = form.getAttribute("data-demo-form");
      if (mode === "registro-error") {
        window.location.search = "?demo=error";
        return;
      }
      if (mode === "registro") {
        // empty submit -> success path in demo
        window.location.href = "06-perfil.html?demo=sin-matricula";
        return;
      }
      if (mode === "login") {
        // Demo: cualquier email y contraseña entran como alumno con matrícula vigente.
        const email = ((form.querySelector('input[type="email"]') || {}).value || "").toLowerCase();
        if (email.includes("error")) { window.location.search = "?demo=error"; return; }
        if (email.includes("caducada")) { window.location.href = "06-perfil.html?demo=caducada"; return; }
        if (email.includes("sinacceso")) { window.location.href = "06-perfil.html?demo=sin-matricula"; return; }
        window.location.href = "07-mis-cursos.html";
        return;
      }
      if (mode === "login-ok") {
        window.location.href = "07-mis-cursos.html";
        return;
      }
      if (mode === "reset-request") {
        window.location.href = "04b-recuperacion-enviado.html";
        return;
      }
      if (mode === "reset-new") {
        window.location.href = "04d-recuperacion-listo.html";
        return;
      }
      if (mode === "opinion") {
        window.location.search = "?demo=pendiente";
        return;
      }
      if (mode === "idioma") {
        const sel = form.querySelector("#idioma");
        const note = document.getElementById("idioma-ok");
        if (note) {
          note.hidden = false;
          note.textContent = "Idioma de demostración actualizado a «" + (sel ? sel.value : "") + "» (no se guarda).";
        }
        return;
      }
    });
  });

  // Legal scope switcher (client-only demo)
  document.querySelectorAll("[data-scope]").forEach((btn) => {
    btn.addEventListener("click", (e) => {
      e.preventDefault();
      const scope = btn.getAttribute("data-scope");
      const url = new URL(window.location.href);
      url.searchParams.set("ambito", scope);
      window.location.href = url.toString();
    });
  });
  const ambito = params.get("ambito") || "latam";
  document.querySelectorAll("[data-scope]").forEach((btn) => {
    if (btn.getAttribute("data-scope") === ambito) btn.setAttribute("aria-current", "true");
    else btn.removeAttribute("aria-current");
  });
  document.querySelectorAll("[data-ambito-panel]").forEach((panel) => {
    panel.hidden = panel.getAttribute("data-ambito-panel") !== ambito;
  });

  // Certificate download placeholder
  document.querySelectorAll("[data-demo-download]").forEach((btn) => {
    btn.addEventListener("click", (e) => {
      if (btn.getAttribute("aria-disabled") === "true" || btn.disabled) {
        e.preventDefault();
        return;
      }
      e.preventDefault();
      alert("Demostración: aquí se descargaría el PDF del certificado. No hay archivo real en esta maqueta.");
    });
  });
  document.querySelectorAll("[data-demo-pdf]").forEach((btn) => {
    btn.addEventListener("click", (e) => {
      e.preventDefault();
      alert("Demostración: descarga de PDF con marca de agua (nombre, correo, fecha). Sin archivo real.");
    });
  });
})();
