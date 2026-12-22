import js from "@eslint/js";
import globals from "globals";

const TRABAJADORES = ["docs/js/acceso/argon2-trabajador.js", "docs/js/motor-trabajador.js"];

export default [
  { ignores: ["sitio/**"] },
  js.configs.recommended,
  {
    files: ["docs/js/**/*.js"],
    languageOptions: { ecmaVersion: 2025, sourceType: "module", globals: globals.browser },
  },
  {
    files: ["docs/js/inicio.js"],
    languageOptions: { sourceType: "script" },
  },
  {
    files: TRABAJADORES,
    languageOptions: { globals: globals.worker },
  },
  {
    files: ["herramientas/sw.js"],
    languageOptions: { ecmaVersion: 2025, sourceType: "script", globals: globals.serviceworker },
  },
  {
    files: ["tests/**/*.js", "herramientas/*.mjs", "eslint.config.js"],
    languageOptions: { ecmaVersion: 2025, sourceType: "module", globals: { ...globals.node } },
  },
  {
    rules: {
      eqeqeq: "error",
      "no-implied-eval": "error",
      "no-new-func": "error",
      "no-script-url": "error",
      "prefer-const": "error",
      "no-var": "error",
      "no-restricted-properties": [
        "error",
        { property: "innerHTML", message: "Usar textContent." },
        { property: "outerHTML", message: "Usar textContent." },
        { property: "insertAdjacentHTML", message: "Usar textContent." },
      ],
      "no-restricted-globals": ["error", "eval"],
    },
  },
];
