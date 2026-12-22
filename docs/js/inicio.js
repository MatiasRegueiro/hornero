// Se ejecuta antes de dibujar la página: aplica el tema elegido (o el del
// dispositivo), sin parpadeo, y no deja que Hornero se muestre dentro de otra
// página.
"use strict";

(() => {
  const raiz = document.documentElement;
  if (window.top !== window.self) raiz.dataset.enMarco = "";

  const oscuro = matchMedia("(prefers-color-scheme: dark)");
  function aplicarTema() {
    let tema = null;
    try {
      tema = JSON.parse(localStorage.getItem("hornero:tema"));
    } catch {
      // Sin almacenamiento: se usa el del dispositivo.
    }
    if (tema !== "claro" && tema !== "oscuro") tema = oscuro.matches ? "oscuro" : "claro";
    raiz.dataset.tema = tema;
    document.querySelector('meta[name="theme-color"]').content = tema === "oscuro" ? "#0f1829" : "#e9eef2";
  }
  aplicarTema();
  oscuro.addEventListener("change", aplicarTema);
  window.addEventListener("hornero:tema", aplicarTema);
})();
