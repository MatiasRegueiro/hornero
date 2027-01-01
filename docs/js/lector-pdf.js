// Saca el texto de un PDF con pdf.js, de Mozilla. Son 2 MB: se bajan solo cuando
// hay un recibo nuevo. El trabajo lo hace un programa aparte, pdf.js, para que la
// página no se trabe (ver herramientas/construir.mjs).

import { getDocument, PDFWorker } from "pdfjs-dist";

import { programaPropio } from "./confiable.js";

/** Abre el lector, le pasa a `tarea` cómo leer y al terminar lo cierra. @template T @param {(leer: (bytes: Uint8Array) => Promise<string>) => Promise<T>} tarea */
export async function conLectorDePdf(tarea) {
  const trabajador = new Worker(programaPropio("pdf.js"), { type: "module" });
  const worker = PDFWorker.create({ port: /** @type {any} */ (trabajador) });
  try {
    return await tarea(async (bytes) => {
      const pedido = getDocument({ data: bytes, worker, disableFontFace: true, useSystemFonts: true, verbosity: 0 });
      try {
        const documento = await pedido.promise;
        const paginas = [];
        for (let i = 1; i <= documento.numPages; i += 1) {
          const { items } = await (await documento.getPage(i)).getTextContent();
          paginas.push(items.map((x) => ("str" in x ? x.str : "")).join(" "));
        }
        return paginas.join("\n").replace(/\s+/g, " ");
      } finally {
        await pedido.destroy();
      }
    });
  } finally {
    worker.destroy();
    trabajador.terminate();
  }
}
