// Se ejecuta antes de dibujar la página: aplica el tema sin parpadeo y no deja
// que Hornero se muestre dentro de otra página ni en otra dirección.
"use strict";

(() => {
  const raiz = document.documentElement;
  const propia = ["hornero.dev.ar", "localhost", "127.0.0.1"].includes(location.hostname);
  if (window.top !== window.self || !propia) raiz.dataset.ajena = "";

  function aplicarTema() {
    let tema = null;
    try {
      tema = JSON.parse(localStorage.getItem("hornero:tema") ?? "null");
    } catch {
      // Sin almacenamiento: se usa el del sistema.
    }
    if (tema === "light" || tema === "dark") raiz.dataset.theme = tema;
    else delete raiz.dataset.theme;
  }
  aplicarTema();
  addEventListener("hornero:tema", aplicarTema);
})();
