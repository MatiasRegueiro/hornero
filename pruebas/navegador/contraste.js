// Mide el contraste de cada texto visible contra su fondo real, también sobre los
// degradés, que axe no sabe medir. Devuelve los que no llegan a lo que pide WCAG AA.
() => {
  const lienzo = document.createElement("canvas").getContext("2d", { willReadFrequently: true });
  const rgba = (color) => {
    lienzo.clearRect(0, 0, 1, 1);
    lienzo.fillStyle = color;
    lienzo.fillRect(0, 0, 1, 1);
    const [r, g, b, a] = lienzo.getImageData(0, 0, 1, 1).data;
    return [r, g, b, a / 255];
  };
  const sobre = ([r, g, b, a], [x, y, z]) => [r * a + x * (1 - a), g * a + y * (1 - a), b * a + z * (1 - a), 1];
  const luz = (c) => {
    const [r, g, b] = c.map((v) => (v / 255 <= 0.04045 ? v / 255 / 12.92 : ((v / 255 + 0.055) / 1.055) ** 2.4));
    return 0.2126 * r + 0.7152 * g + 0.0722 * b;
  };
  const contraste = (a, b) => {
    const [x, y] = [luz(a), luz(b)].sort((m, n) => n - m);
    return (x + 0.05) / (y + 0.05);
  };
  const fondoDe = (elemento, y) => {
    const capas = [];
    for (let e = elemento; e; e = e.parentElement) {
      const estilo = getComputedStyle(e);
      const colores = estilo.backgroundImage.match(/(rgba?|oklch|color)\([^)]*\)/g);
      if (colores?.length === 2) {
        const r = e.getBoundingClientRect();
        const t = Math.min(1, Math.max(0, (y - r.top) / r.height));
        const [a, b] = colores.map(rgba);
        capas.push(a.map((v, i) => v + (b[i] - v) * t));
        break;
      }
      const color = rgba(estilo.backgroundColor);
      if (color[3] > 0) capas.push(color);
      if (color[3] === 1) break;
    }
    return capas.reduceRight((abajo, capa) => sobre(capa, abajo), [255, 255, 255, 1]);
  };
  const malos = [];
  const textos = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT);
  while (textos.nextNode()) {
    const nodo = textos.currentNode;
    const e = nodo.parentElement;
    if (!nodo.data.trim() || !e.checkVisibility({ opacityProperty: true, visibilityProperty: true }) || e.closest("[disabled], option, .oculto")) continue;
    const rango = document.createRange();
    rango.selectNodeContents(nodo);
    const r = rango.getBoundingClientRect();
    if (!r.width || !r.height) continue;
    const estilo = getComputedStyle(e);
    const grande = parseFloat(estilo.fontSize) >= 24 || (parseFloat(estilo.fontSize) >= 18.66 && Number(estilo.fontWeight) >= 700);
    const fondo = fondoDe(e, (r.top + r.bottom) / 2);
    const tinta = sobre(rgba(e.closest("svg") ? estilo.fill : estilo.color), fondo);
    const valor = contraste(tinta, fondo);
    if (valor < (grande ? 3 : 4.5)) malos.push(`${valor.toFixed(2)} «${nodo.data.trim().slice(0, 40)}» ${e.tagName}.${e.getAttribute("class") ?? ""}`);
  }
  // Las porciones de la torta y los puntos de color piden 3 a 1.
  for (const e of document.querySelectorAll("#torta path, .dot, .barra b")) {
    if (!e.checkVisibility()) continue;
    const estilo = getComputedStyle(e);
    const fondo = fondoDe(e.parentElement, e.getBoundingClientRect().top);
    const valor = contraste(sobre(rgba(e.tagName === "path" ? estilo.fill : estilo.backgroundColor), fondo), fondo);
    if (valor < 3) malos.push(`${valor.toFixed(2)} forma ${e.tagName}.${e.getAttribute("class") ?? ""} ${e.closest("tr, div")?.textContent.slice(0, 20)}`);
  }
  return [...new Set(malos)];
}
