"""Ayudantes para hacer tareas en paralelo.

Lo que espera a la red (descargas) o usa varios núcleos (backtests).

Las descargas usan hilos: casi todo el tiempo se va en esperar
respuestas, así que bajar 4 especies a la vez tarda más o menos lo mismo
que bajar una. Los backtests de una validación usan procesos (cada uno
con su propio Python) porque son cálculo puro; si algo falla al
repartirlos, se corren en serie.
"""

from __future__ import annotations

import logging
import os

# solo para reconocer el error PickleError: no se lee nada con pickle
import pickle  # nosec B403
from collections.abc import Callable, Iterable
from concurrent.futures import ProcessPoolExecutor, ThreadPoolExecutor, as_completed

log = logging.getLogger(__name__)


def threads[T, R](
    items: Iterable[T],
    fn: Callable[[T], R],
    workers: int = 4,
    progress: Callable[[float, str], None] | None = None,
    label: Callable[[T], str] = str,
) -> list[R]:
    """Aplica `fn` a cada elemento con `workers` hilos.

    Devuelve los resultados en el orden original.

    `fn` no debería lanzar excepciones (cada tarea arma su propio
    resultado con el error); si lanza, la excepción se propaga al
    terminar.
    """
    items = list(items)
    if not items:
        return []
    if workers <= 1 or len(items) == 1:
        out = []
        for i, it in enumerate(items):
            if progress:
                progress(i / len(items), f"Procesando: {label(it)} ({i + 1} de {len(items)})")
            out.append(fn(it))
        return out
    results: dict[int, R] = {}
    with ThreadPoolExecutor(
        max_workers=min(workers, len(items)), thread_name_prefix="descarga"
    ) as pool:
        futures = {pool.submit(fn, it): i for i, it in enumerate(items)}
        for done, fut in enumerate(as_completed(futures), 1):
            i = futures[fut]
            results[i] = fut.result()
            if progress:
                progress(done / len(items), f"Listo: {label(items[i])} ({done} de {len(items)})")
    return [results[i] for i in range(len(items))]


def cpu_workers(n_tasks: int) -> int:
    """Procesos razonables para `n_tasks` backtests.

    Deja un núcleo libre para la interfaz.

    La variable de entorno HORNERO_PROCESOS fija la cantidad (1 = todo
    en serie).
    """
    forced = os.environ.get("HORNERO_PROCESOS", "").strip()
    if forced.isdigit() and int(forced) > 0:
        return max(1, min(n_tasks, int(forced)))
    return max(1, min(n_tasks, (os.cpu_count() or 2) - 1, 8))


def processes(
    tasks: list,
    fn: Callable,
    initializer: Callable | None = None,
    initargs: tuple = (),
    progress: Callable[[float], None] | None = None,
    min_tasks: int = 6,
    serial_fn: Callable | None = None,
) -> list:
    """Corre `fn(task)` en varios procesos; resultados en orden.

    Con pocas tareas, un solo núcleo o cualquier error al arrancar los
    procesos, corre todo en serie con `serial_fn(task)` (o `initializer`
    + `fn`), así el resultado es siempre el mismo.
    """
    n = len(tasks)
    workers = cpu_workers(n)

    def serial():
        run = serial_fn
        if run is None:
            if initializer:
                initializer(*initargs)
            run = fn
        out = []
        for i, t in enumerate(tasks):
            out.append(run(t))
            if progress:
                progress((i + 1) / n)
        return out

    if n < min_tasks or workers < 2:
        return serial()
    try:
        results: dict[int, object] = {}
        with ProcessPoolExecutor(
            max_workers=workers, initializer=initializer, initargs=initargs
        ) as pool:
            futures = {pool.submit(fn, t): i for i, t in enumerate(tasks)}
            for done, fut in enumerate(as_completed(futures), 1):
                try:
                    results[futures[fut]] = fut.result()
                except Exception as e:
                    if _raised_by_task(
                        e
                    ):  # la tarea misma falló: correrla de nuevo daría lo mismo
                        for f in futures:
                            f.cancel()
                        raise TaskError(e) from e
                    raise
                if progress:
                    progress(done / n)
        return [results[i] for i in range(n)]
    except TaskError as e:
        raise e.original from None
    except (
        OSError,
        RuntimeError,
        ImportError,
        AttributeError,
        TypeError,
        pickle.PickleError,
    ) as e:
        # p. ej. un proceso que no pudo arrancar (BrokenProcessPool es
        #   RuntimeError) o algo no serializable
        log.warning("No pude repartir el cálculo en procesos (%s); sigo en serie", e)
        return serial()


class TaskError(Exception):
    """Envuelve una excepción lanzada por la función de una tarea.

    No por el reparto en procesos.
    """

    def __init__(self, original: BaseException):
        """Guarda la excepción original de la tarea."""
        super().__init__(str(original))
        self.original = original


def _raised_by_task(e: BaseException) -> bool:
    """Dice si la excepción salió de la función del proceso hijo.

    Esas traen el «traceback remoto» como causa. No poder mandar la
    tarea al otro proceso no cuenta: en serie sí va a andar.
    """
    return type(e.__cause__).__name__ == "_RemoteTraceback" and not isinstance(
        e, pickle.PickleError
    )
