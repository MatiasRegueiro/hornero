// Cómo se clasifica cada instrumento. Es un catálogo general de lo que se puede
// comprar en IOL, no una lista de tenencias. Los ETF van según el mandato del
// fondo, y los FCI según el tipo que informa IOL (revisado el 31/12/2026).
// Cada clasificación se puede cambiar desde Tenencias.

/** Clase → [nombre, color, qué es]. Los colores están en estilos.css. */
export const CLASES = {
  cedears: ["CEDEARs", "--c1", "Acciones y fondos de bolsas del exterior, que se compran en la bolsa argentina. Siguen al dólar. Los de oro van aparte."],
  acciones: ["Acciones argentinas", "--c7", "Empresas que cotizan en la bolsa argentina, y los fondos que las compran."],
  oro: ["Oro y materias primas", "--c2", "Oro, plata, petróleo y otros. Se compran con CEDEARs o con fondos."],
  fijaPesos: ["Renta fija en pesos", "--c4", "Préstamos en pesos al Estado o a empresas: letras, bonos, cauciones y los fondos que los compran."],
  fijaDolares: ["Renta fija en dólares", "--c5", "Préstamos en dólares al Estado o a empresas: bonos, ON y los fondos que los compran."],
  mixta: ["Renta mixta", "--c3", "Fondos que mezclan acciones y renta fija."],
  efectivo: ["Efectivo", "--c6", "Pesos sin invertir en IOL."],
  otra: ["Sin clasificar", "--c6", "Se puede clasificar desde el detalle de cada tenencia."],
};

export const REGIONES = {
  eeuu: ["EE.UU.", "--c1"],
  desarrollados: ["Desarrollados sin EE.UU.", "--c3"],
  emergentes: ["Emergentes", "--c2"],
  argentina: ["Argentina", "--c4"],
  mundo: ["Todo el mundo", "--c5"],
  otra: ["Oro y otros", "--c6"],
};

/** @typedef {keyof typeof CLASES} Clase */
/** @typedef {keyof typeof REGIONES} Region */
/** @typedef {{ clase: Clase, region: Region }} Clasificacion */

/** @type {[Clase, Region, string][]} */
const ETF = [
  ["cedears", "eeuu", "SPY IVV QQQ DIA IWM VIG XLF XLE XLK XLV XLU XLP XLY XLI XLB XLC XLRE SH PSQ TQQQ SPXL ARKK SMH IBB IVW IVE RSP ITA USMV"],
  ["cedears", "desarrollados", "VEA EFA IEUR EWJ"],
  ["cedears", "emergentes", "IEMG EEM EWZ FXI INDA EWY ILF MCHI"],
  ["cedears", "mundo", "ACWI URTH"],
  ["oro", "otra", "GLD SLV GDX USO COPX URA"],
  ["otra", "otra", "IBIT ETHA"],
];

/** @type {[Clase, Region, string][]} */
const FONDOS = [
  ["acciones", "argentina", "CONIOLA PRTAVAB"],
  ["fijaPesos", "argentina", "CNXPOPA PRCPPEB PRPLPEB PRFAHOB PRMCAPB ADRDOLA ADBAICA IOLCAMA ADBARFA BAVPESA"],
  ["fijaDolares", "argentina", "ADCGLOA ADCUSAD IOLDOLD BAVBALDA"],
  ["mixta", "argentina", "PRREMIB IOLPORA GESESTRA"],
  ["otra", "argentina", "CONRETO"],
  ["oro", "otra", "PCOMAGB"],
];

/** @type {Map<string, Clasificacion>} */
const CATALOGO = new Map(
  [...ETF, ...FONDOS].flatMap(([clase, region, lista]) => lista.split(" ").map((s) => /** @type {[string, Clasificacion]} */ ([s, { clase, region }]))),
);

/** @type {[RegExp, string][]} */
const TIPOS = [
  [/cedear/i, "CEDEAR"],
  [/fondo/i, "Fondo"],
  [/obligacion|\bON\b/i, "ON"],
  [/letra|lecap|boncap/i, "Letra"],
  [/bono|titulo|título/i, "Bono"],
  [/cauci/i, "Caución"],
  [/accion/i, "Acción"],
];

/** @param {string} tipo El tipo que informa IOL. */
export const tipoCorto = (tipo) => TIPOS.find(([patron]) => patron.test(tipo))?.[1] ?? "Otro";

/** Lo que se sabe de un instrumento sin que lo hayas corregido. @param {{ simbolo: string, tipo: string, moneda: string }} instrumento @returns {Clasificacion} */
export function clasificar({ simbolo, tipo, moneda }) {
  const conocida = CATALOGO.get(simbolo);
  if (conocida) return conocida;
  const corto = tipoCorto(tipo);
  if (corto === "Acción") return { clase: "acciones", region: "argentina" };
  if (corto === "CEDEAR") return { clase: "cedears", region: "otra" };
  if (["ON", "Bono", "Letra", "Caución"].includes(corto)) {
    return { clase: moneda === "USD" ? "fijaDolares" : "fijaPesos", region: "argentina" };
  }
  return { clase: "otra", region: "argentina" };
}

/** En qué moneda queda tu plata: los pesos caen si sube el dólar. @param {Clase} clase */
export const atadoAlDolar = (clase) => ["cedears", "oro", "fijaDolares"].includes(clase);
