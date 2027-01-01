import assert from "node:assert/strict";
import { test } from "node:test";
import { deflateRawSync } from "node:zlib";

import { faltantes, fechaDelNombre } from "../docs/js/faltantes.js";
import { leerAnio } from "../docs/js/planillas.js";
import { mesDelRecibo, netoDelRecibo, porTrabajo, sumarRecibos } from "../docs/js/recibos.js";
import { leerPlanilla } from "../docs/js/xlsx.js";

// --- Recibos ---------------------------------------------------------------------------

test("el mes sale del nombre del recibo", () => {
  assert.equal(mesDelRecibo("2026-12.pdf"), "2026-12");
  assert.equal(mesDelRecibo("2026-12 Aguinaldo.PDF"), "2026-12");
  assert.equal(mesDelRecibo("2024-11 Complementario de 2024-04.pdf"), "2024-11");
  assert.equal(mesDelRecibo("2025 - 12.pdf"), "2025-12");
  for (const otro of ["2026-13.pdf", "2026-12.docx", "Recibo 2026-12.pdf", "2026-123.pdf", "~2026-12.pdf"]) assert.equal(mesDelRecibo(otro), "", otro);
});

test("el neto tiene que ser la resta de los otros montos", () => {
  assert.equal(netoDelRecibo("SUELDO 800,00 EXTRA 1.200,50 TOTAL HABERES $2.000,50 TOTAL DESCUENTOS $500,25 NETO A PAGAR *** $ 1.500,25 BANCO"), 1500.25);
  assert.equal(netoDelRecibo("Total Haberes Total Descuentos 3.000,00 1.000,00 Neto a Cobrar: *** $ 2.000,00 Acreditado"), 2000);
  assert.equal(netoDelRecibo("TOTAL 81.000,77 TOTAL DESCUENTOS 0,00 PESOS OCHENTA Y UN MIL NETO: $ 81.000,77."), 81000.77);
  assert.throws(() => netoDelRecibo("TOTAL HABERES $2.000,50 TOTAL DESCUENTOS $500,25 NETO A PAGAR $ 1.400,25"), /no dan el neto/);
  assert.throws(() => netoDelRecibo("Resumen de cuenta, saldo $ 1.000,00"), /no dice el neto/);
});

const recibo = (mes, neto, huella = `${mes}${neto}`) => ({ mes, neto, huella, firma: "1" });

test("los recibos de un mes se suman y los repetidos se cuentan una vez", () => {
  const r = sumarRecibos(null, { "A/2026-12.pdf": recibo("2026-12", 100.1), "A/2026-12 Aguinaldo.pdf": recibo("2026-12", 50.2), "A/2026 - 12.pdf": recibo("2026-12", 100.1), "B/2026-11.pdf": recibo("2026-11", 7) });
  assert.deepEqual(r.meses, [{ mes: "2026-11", monto: 7 }, { mes: "2026-12", monto: 150.3 }]);
});

test("un sueldo cargado sin recibo no se pierde", () => {
  const guardado = { origen: "x", meses: [{ mes: "2023-09", monto: 300 }, { mes: "2023-10", monto: 90.004 }] };
  const primera = sumarRecibos(guardado, { "A/2023-09.pdf": recibo("2023-09", 200), "A/2023-10.pdf": recibo("2023-10", 90) });
  assert.deepEqual(primera.sinRecibo, { "2023-09": 100 });
  assert.deepEqual(primera.meses, [{ mes: "2023-09", monto: 300 }, { mes: "2023-10", monto: 90 }]);
  // La segunda vez ya se sabe qué no tiene recibo: uno nuevo se suma.
  const segunda = sumarRecibos(primera, { "A/2023-10 Extra.pdf": recibo("2023-10", 10) });
  assert.deepEqual(segunda.meses, [{ mes: "2023-09", monto: 300 }, { mes: "2023-10", monto: 100 }]);
  // Si aparece el que faltaba, no se cuenta dos veces.
  const tercera = sumarRecibos(segunda, { "B/2023-09.pdf": recibo("2023-09", 100) });
  assert.deepEqual(tercera.sinRecibo, {});
  assert.deepEqual(tercera.meses, segunda.meses);
  assert.deepEqual(sumarRecibos(tercera, { "B/2023-09.pdf": recibo("2023-09", 100) }).meses, segunda.meses);
});

test("el sueldo se separa por trabajo y las partes siempre suman lo cobrado", () => {
  const de = (trabajo, mes, neto, extra = "") => ({ [`Recibos de haberes - ${trabajo}/${mes.slice(0, 4)}/${mes}${extra}.pdf`]: recibo(mes, neto) });
  const guardado = {
    recibos: { ...de("Museo", "2026-01", 100), ...de("Museo", "2026-02", 110.1), ...de("Museo", "2026-02", 110.1, " bis"), ...de("Radio", "2026-02", 50.2), ...de("Radio", "2026-02", 9, " Extra") },
    sinRecibo: { "2026-01": 30 },
  };
  const cobrado = { "2026-01": 130, "2026-02": 169.3 };
  // Sin más datos, cada uno con el nombre de su carpeta. El repetido va una vez.
  assert.deepEqual(porTrabajo(guardado, cobrado), { nombres: ["Museo", "Radio", "Sin recibo"], meses: { "2026-01": { Museo: 100, "Sin recibo": 30 }, "2026-02": { Museo: 110.1, Radio: 59.2 } } });
  // Con la lista de trabajos: su nombre, su orden y de quién es lo que no tiene recibo.
  const trabajos = [{ carpeta: "Radio", nombre: "La radio", sinRecibo: true }, { carpeta: "Museo" }, { carpeta: "Teatro" }];
  const separado = porTrabajo(guardado, cobrado, trabajos);
  assert.deepEqual(separado.nombres, ["La radio", "Museo"]);
  assert.deepEqual(separado.meses["2026-01"], { Museo: 100, "La radio": 30 });
  // Un mes cambiado a mano no se reparte: no se sabe de cuál es.
  assert.deepEqual(porTrabajo(guardado, { ...cobrado, "2026-02": 500 }, trabajos).meses["2026-02"], { "Sin recibo": 500 });
  // Sin recibos hay una sola parte, y más de tres se juntan.
  assert.deepEqual(porTrabajo(null, { "2026-01": 7 }), { nombres: ["Sin recibo"], meses: { "2026-01": { "Sin recibo": 7 } } });
  const cuatro = porTrabajo({ recibos: { ...de("A", "2026-01", 1), ...de("B", "2026-01", 2), ...de("C", "2026-01", 3), ...de("D", "2026-01", 4) } }, { "2026-01": 10 });
  assert.deepEqual(cuatro, { nombres: ["A", "B", "Otros"], meses: { "2026-01": { A: 1, B: 2, Otros: 7 } } });
});

// --- Planillas -------------------------------------------------------------------------

/** Un .zip mínimo, comprimido o no. */
function zip(archivos) {
  const partes = [];
  const indice = [];
  let lugar = 0;
  for (const [nombre, texto] of Object.entries(archivos)) {
    const [n, crudo] = [Buffer.from(nombre), Buffer.from(texto)];
    const metodo = nombre.includes("rels") ? 0 : 8;
    const datos = metodo ? deflateRawSync(crudo) : crudo;
    const local = Buffer.alloc(30);
    local.writeUInt32LE(0x04034b50, 0);
    local.writeUInt16LE(n.length, 26);
    const entrada = Buffer.alloc(46);
    entrada.writeUInt32LE(0x02014b50, 0);
    entrada.writeUInt16LE(metodo, 10);
    entrada.writeUInt32LE(datos.length, 20);
    entrada.writeUInt32LE(crudo.length, 24);
    entrada.writeUInt16LE(n.length, 28);
    entrada.writeUInt32LE(lugar, 42);
    partes.push(local, n, datos);
    indice.push(entrada, n);
    lugar += 30 + n.length + datos.length;
  }
  const centro = Buffer.concat(indice);
  const fin = Buffer.alloc(22);
  fin.writeUInt32LE(0x06054b50, 0);
  fin.writeUInt16LE(Object.keys(archivos).length, 10);
  fin.writeUInt32LE(centro.length, 12);
  fin.writeUInt32LE(lugar, 16);
  return new Uint8Array(Buffer.concat([...partes, centro, fin]));
}

/** Una planilla con las hojas dadas, en el XML de sus celdas. */
const planilla = (hojas, textos = []) => zip({
  "xl/workbook.xml": `<workbook><workbookPr/><sheets>${Object.keys(hojas).map((n, i) => `<sheet name="${n}" sheetId="${i + 1}" r:id="rId${i + 1}"/>`).join("")}</sheets></workbook>`,
  "xl/_rels/workbook.xml.rels": `<Relationships>${Object.keys(hojas).map((_, i) => `<Relationship Id="rId${i + 1}" Target="worksheets/sheet${i + 1}.xml"/>`).join("")}</Relationships>`,
  "xl/sharedStrings.xml": `<sst>${textos.map((t) => `<si>${t}</si>`).join("")}</sst>`,
  "xl/styles.xml": '<styleSheet><numFmts><numFmt numFmtId="164" formatCode="d/m"/><numFmt numFmtId="165" formatCode="&quot;dias&quot; 0.00"/></numFmts><cellStyleXfs><xf numFmtId="14"/></cellStyleXfs><cellXfs count="4"><xf numFmtId="0"/><xf numFmtId="164"/><xf numFmtId="14"/><xf numFmtId="165"/></cellXfs></styleSheet>',
  ...Object.fromEntries(Object.values(hojas).map((xml, i) => [`xl/worksheets/sheet${i + 1}.xml`, `<worksheet><sheetData>${xml}</sheetData></worksheet>`])),
});

test("una planilla se lee con sus textos, números y fechas", async () => {
  const xml = '<row r="1"><c r="A1" t="s"><v>0</v></c><c r="B1" t="s"><v>1</v></c><c r="AB1"><v>1234.5</v></c></row>'
    + '<row r="2"><c r="A2" s="1"><v>46146</v></c><c r="B2" s="2"><v>46146</v></c><c r="C2" s="3"><v>7</v></c><c r="D2" t="b"><v>1</v></c><c r="E2" t="e"><v>#DIV/0!</v></c><c r="F2" t="str"><f>A1&amp;B1</f><v>a &amp; b</v></c><c r="G2" t="inlineStr"><is><t>suelto</t></is></c><c r="H2" s="1"/></row>';
  const hojas = await leerPlanilla(planilla({ "Año &amp; mes": xml, Otra: "" }, ["<t>Caf&#233; &amp; té</t>", '<r><t>Dos </t></r><r><rPr><b/></rPr><t xml:space="preserve">partes</t></r>']), ["Año & mes"]);
  assert.deepEqual([...hojas.keys()], ["Año & mes"]);
  const hoja = hojas.get("Año & mes");
  assert.equal(hoja.celda(1, 1), "Café & té");
  assert.equal(hoja.celda(1, 2), "Dos partes");
  assert.equal(hoja.celda(1, 28), 1234.5);
  assert.equal(hoja.celda(2, 1).toISOString().slice(0, 10), "2026-05-04");
  assert.equal(hoja.celda(2, 2).toISOString().slice(0, 10), "2026-05-04");
  assert.deepEqual([3, 4, 5, 6, 7, 8].map((c) => hoja.celda(2, c)), [7, true, null, "a & b", "suelto", null]);
  assert.deepEqual([hoja.filas, hoja.columnas], [2, 28]);
  await assert.rejects(leerPlanilla(new Uint8Array(40), ["x"]), /no es una planilla/);
});

const MESES = ["Enero", "Febrero", "Marzo", "Abril", "Mayo", "Junio", "Julio", "Agosto", "Septiembre", "Octubre", "Noviembre", "Diciembre"];
const t = (lugar, texto) => `<c r="${lugar}" t="str"><v>${texto}</v></c>`;
const n = (lugar, numero, estilo = 0) => `<c r="${lugar}" s="${estilo}"><v>${numero}</v></c>`;
const delAnio = (enero) => planilla(Object.fromEntries(MESES.map((mes, i) => [mes, i ? "" : enero])));
const tarjeta = (total) => t("A1", "Visa Sur") + ["Concepto", "Detalle", "Cuota", "Monto", "Total"].map((x, i) => t(`${"ABCDE"[i]}2`, x)).join("")
  + t("A3", "Kiosco") + t("B3", "Helado") + n("D3", 100.005) + n("E3", total)
  + t("A4", "Muebles") + n("C4", 46177, 1) + n("D4", 50) // Cuota 4/6 que Excel guardó como 4 de junio.
  + t("A5", "De otra persona") + t("D5", "ver");
const casa = t("A1", "Gastos") + t("A3", "Matías") + n("B3", 900) + t("A4", "Matías (Pan)") + n("B4", 20) + t("A5", "Otra persona") + n("B5", 777)
  + ["Servicios", "Vencimiento", "Cierre", "¿Se pagó?"].map((x, i) => t(`${"DEFG"[i]}6`, x)).join("") + t("D7", "Visa Sur") + n("E7", 46031, 2) + n("F7", 46040, 2) + t("G7", "Sí");

test("de las planillas sale solo lo propio, con sus controles", async () => {
  const { meses, controles } = await leerAnio(2026, delAnio(tarjeta(150)), delAnio(casa), [], "2026-06-01");
  assert.deepEqual(controles.filter((c) => !c.bien), []);
  assert.deepEqual(meses, [{
    mes: "2026-01", casa: 900, compras: [{ concepto: "Pan", monto: 20 }],
    tarjetas: [{ nombre: "Visa Sur", vence: "2026-01-09", cierra: "2026-01-18", pagada: true, consumos: [{ concepto: "Kiosco", detalle: "Helado", monto: 100.01 }, { concepto: "Muebles", detalle: "", monto: 50, cuota: 4, de: 6 }] }],
  }]);
  assert.ok(!JSON.stringify(meses).includes("777"));
  // Sin la planilla de la casa, se conserva lo que ya se sabía.
  const solo = await leerAnio(2026, delAnio(tarjeta(150)), null, meses, "2026-06-01");
  assert.deepEqual(solo.meses, meses);
});

test("si los consumos no suman el total, se nota", async () => {
  const mal = async (...x) => (await leerAnio(2026, ...x, [], "2026-06-01")).controles.filter((c) => !c.bien).map((c) => c.nombre);
  assert.deepEqual(await mal(delAnio(tarjeta(151)), delAnio(casa)), ["los consumos suman el total de cada tarjeta"]);
  assert.deepEqual(await mal(planilla({ Enero: "" }), delAnio(casa)), ["están los doce meses"]);
  assert.deepEqual(await mal(delAnio(tarjeta(150)), delAnio("")), ["cada tarjeta tiene su vencimiento"]);
});

// --- Lo que falta subir ----------------------------------------------------------------

test("se avisa qué falta subir mirando los nombres", () => {
  assert.equal(fechaDelNombre("Estado de Cuenta 01-07-2026.pdf"), "2026-07-01");
  assert.equal(fechaDelNombre("Caja - 2025-12-26.pdf"), "2025-12-26");
  assert.equal(fechaDelNombre("UnifiedReport (18).pdf"), "");
  // Con las dos puntas vale la última: hasta ahí llega.
  assert.equal(fechaDelNombre("Sur 2026-10-01 a 2027-01-01.pdf"), "2027-01-01");
  const de = (rama, mes) => ({ ruta: `Recibos de haberes - ${rama}/2026/${mes}.pdf`, mes });
  const contenido = {
    recibos: [de("Museo", "2026-12"), de("Radio", "2026-11"), de("Viejo", "2025-03")],
    planillas: [{ anio: 2025, casa: null }, { anio: 2030, casa: null }],
    extractos: new Map([["Sur", ["Caja 2026-04-01.pdf", "Caja 2026-08-01.pdf"]], ["Norte", ["01-12-2026.pdf"]], ["Nada", ["otro.pdf"]]]),
  };
  const lista = faltantes(contenido, "2027-01-20");
  assert.deepEqual(lista.map((x) => x.slice(0, 44)), ["El recibo de diciembre de 2026 de Radio.", "Gastos 2030.xlsx, en Servicios\\2030. De ahí ", "Los extractos de Sur desde el 01/08/2026.", "Los extractos de Norte desde el 01/12/2026."]);
});
