import js from "@eslint/js";
import globals from "globals";

export default [
  js.configs.recommended,
  {
    files: ["docs/js/**/*.js"],
    languageOptions: { ecmaVersion: 2024, sourceType: "module", globals: globals.browser },
  },
  {
    files: ["docs/js/inicio.js"],
    languageOptions: { sourceType: "script" },
  },
  {
    files: ["docs/js/argon2-trabajador.js"],
    languageOptions: { globals: globals.worker },
  },
  {
    files: ["pruebas/**/*.js", "herramientas/*.mjs", "eslint.config.js"],
    languageOptions: { ecmaVersion: 2024, sourceType: "module", globals: { ...globals.node } },
  },
  {
    files: ["pruebas/navegador/*.js"], // Corre dentro de la página.
    languageOptions: { globals: globals.browser },
    rules: { "no-unused-expressions": "off" },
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
