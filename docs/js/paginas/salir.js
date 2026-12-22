// Salir: borra de este dispositivo la sesión y la copia de los datos.

import { borrarTodo } from "../base/almacen.js";

export async function cerrarSesion() {
  await borrarTodo();
  location.hash = "";
  location.reload();
}
