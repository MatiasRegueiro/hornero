"""Entrenamiento de modelos de predicción con varias fuentes de datos.

Qué predicen: si una compra hoy alcanzaría la toma de ganancia antes que
el stop (etiqueta por triple barrera, López de Prado, AFML cap. 3). Con
qué datos:
  * técnicos: indicadores de precio y volumen de la especie (Hilpisch;
    Achelis; AFML cap. 5);
  * mercado: Merval, S&P 500, VIX, emergentes, Brasil, petróleo, soja y
    tasa de EE. UU. (Katsanos);
  * macro: dólar MEP y brecha, riesgo país, inflación, reservas del
    BCRA;
  * noticias: sentimiento con IA de los titulares, tono y volumen de
    GDELT (Chan; Finding Alphas cap. 22).

Modelos: bosque aleatorio, gradient boosting y regresión logística
(scikit-learn; James y otros, ISLR caps. 4 y 8), y redes neuronales
densa y LSTM (Keras sobre PyTorch; Goodfellow y otros, Deep Learning).

Validación honesta: se entrena siempre con el pasado y se mide en el
tramo siguiente (walk-forward), y se purgan del entrenamiento las
observaciones cuya etiqueta termina dentro del tramo de prueba (AFML
cap. 7). La importancia de cada dato se mide permutándolo en el tramo de
prueba (AFML cap. 8, MDA).
"""

from __future__ import annotations

import json
import math
import os
import re
import shutil
import warnings
from datetime import datetime
from pathlib import Path

import numpy as np
import pandas as pd

from . import ml
from .data import velas_en_dolares
from .fuentes import MERCADO_COLS, macro_features_from
from .seguridad import check_fingerprints, safe_child, write_fingerprints

GRUPOS = {
    "tecnicos": "Indicadores de precio y volumen de cada especie",
    "mercado": "Merval y mercados globales (S&P 500, VIX, emergentes, materias primas, tasa de "
    "EE. UU.)",
    "macro": "Argentina: dólar MEP y brecha, riesgo país, inflación y reservas",
    "noticias": "Noticias: sentimiento con IA, tono y volumen de GDELT",
}
TIPOS = {
    "gradiente": "Gradient boosting (scikit-learn)",
    "bosque": "Bosque aleatorio (scikit-learn)",
    "logistica": "Regresión logística (scikit-learn)",
    "red": "Red neuronal densa (Keras sobre PyTorch)",
    "lstm": "Red recurrente LSTM (Keras sobre PyTorch)",
}
NEWS_FIELDS = ("n_noticias", "sentimiento", "tono_gdelt", "tono_z", "volumen_z")
SEQ = 20  # ruedas de historia que ve la LSTM
_folder: Path | None = None


def set_folder(path: str | Path) -> None:
    """Cambia la carpeta de los modelos guardados."""
    global _folder
    _folder = Path(path)
    _folder.mkdir(parents=True, exist_ok=True)


def folder() -> Path:
    """Carpeta de los modelos guardados."""
    if _folder is None:
        raise RuntimeError("No se configuró la carpeta de modelos")
    return _folder


# ---- atributos -------------------------------------------------------
def macro_series_needed(groups) -> list[str]:
    """Series macro que piden los grupos de datos."""
    from .fuentes import SERIES_DE_MODELOS

    need = []
    for sid in SERIES_DE_MODELOS:
        is_market = sid.startswith(MERCADO_COLS)
        if ("mercado" in groups and is_market) or ("macro" in groups and not is_market):
            need.append(sid)
    return need


def series_for_columns(cols: list[str]) -> list[str]:
    """Series macro que hacen falta para estas columnas."""
    from .fuentes import SERIES

    need = set()
    for c in cols:
        if c.startswith("mep_var"):
            need.add("dolar_mep")
        elif c == "brecha":
            need |= {"dolar_mep", "dolar_oficial"}
        elif c.startswith("riesgo_pais"):
            need.add("riesgo_pais")
        elif c == "inflacion_mensual":
            need.add("inflacion_mensual")
        elif c.startswith("reservas"):
            need.add("reservas_bcra")
        elif c.startswith("vix"):
            need.add("vix")
        elif c.startswith("tasa_eeuu"):
            need.add("tasa_eeuu_10a")
        else:
            sid = c.rsplit("_ret_", 1)[0] if "_ret_" in c else None
            if sid in SERIES:
                need.add(sid)
    return sorted(need)


def features_for_symbol(
    df: pd.DataFrame,
    groups,
    macro: dict[str, pd.Series] | None = None,
    news: pd.DataFrame | None = None,
) -> pd.DataFrame:
    """Atributos por rueda de una especie.

    Solo con información conocida al cierre de esa rueda.
    """
    parts = []
    if "tecnicos" in groups:
        parts.append(ml.features(df))
    if macro and ("mercado" in groups or "macro" in groups):
        m = macro_features_from(macro, df.index)
        keep = [
            c
            for c in m.columns
            if (c.startswith(MERCADO_COLS) and "mercado" in groups)
            or (not c.startswith(MERCADO_COLS) and "macro" in groups)
        ]
        parts.append(m[keep])
    if "noticias" in groups:
        n = (news if news is not None else pd.DataFrame(index=df.index)).reindex(df.index)
        f = pd.DataFrame(index=df.index)
        cnt = n["n_noticias"].fillna(0) if "n_noticias" in n else pd.Series(0.0, index=df.index)
        sent = n["sentimiento"] if "sentimiento" in n else pd.Series(np.nan, index=df.index)
        f["noticias_hoy"] = np.log1p(cnt)
        f["noticias_5"] = np.log1p(cnt.rolling(5, min_periods=1).sum())
        f["sentimiento_hoy"] = sent.fillna(0.0)  # sin noticias = neutral
        w = (sent.notna()).astype(float).rolling(5, min_periods=1).sum()
        f["sentimiento_5"] = (
            sent.fillna(0).rolling(5, min_periods=1).sum() / w.replace(0, np.nan)
        ).fillna(0.0)
        for c in ("tono_z", "volumen_z"):
            f[f"gdelt_{c}"] = n[c] if c in n else np.nan
        parts.append(f)
    if not parts:
        raise ValueError("Elegí al menos un grupo de datos")
    return pd.concat(parts, axis=1)


def build_dataset(
    data: dict[str, pd.DataFrame],
    symbols: list[str],
    groups,
    horizon: int = 10,
    barrier: float = 2.0,
    macro: dict[str, pd.Series] | None = None,
    news: dict[str, pd.DataFrame] | None = None,
    min_history: int = 260,
    mep: pd.Series | None = None,
    en_dolares=(),
) -> pd.DataFrame:
    """Tabla con una fila por especie y rueda.

    Columnas: atributos, etiqueta, fin de la etiqueta y retorno futuro.
    Los precios en pesos se pasan a dólares con `mep`; `en_dolares` son
    las especies que ya cotizan en dólares.
    """
    frames = []
    for s in symbols:
        df = data.get(s.upper())
        if df is not None and mep is not None and s.upper() not in en_dolares:
            df = velas_en_dolares(df, mep)
        if df is None or len(df) < min_history:
            continue
        f = features_for_symbol(df, groups, macro, (news or {}).get(s.upper()))
        tb = ml.triple_barrier(df, horizon, barrier, barrier)
        f["_etiqueta"] = tb["label"]
        f["_fin"] = tb["end"]
        f["_peso"] = ml.uniqueness_weights(tb)  # AFML cap. 4: etiquetas superpuestas pesan menos
        f["_retorno"] = df["close"].shift(-horizon) / df["close"] - 1
        f["_especie"] = s.upper()
        f["_fecha"] = df.index
        frames.append(f.iloc[min_history // 2 :])  # descarta el arranque (indicadores incompletos)
    if not frames:
        raise ValueError("No hay especies con historia suficiente (mínimo un año de velas)")
    out = pd.concat(frames, ignore_index=True)
    return out.sort_values(["_fecha", "_especie"]).reset_index(drop=True)


def feature_columns(ds: pd.DataFrame, min_coverage: float = 0.5) -> list[str]:
    """Columnas de atributos con datos suficientes."""
    cols = [c for c in ds.columns if not c.startswith("_")]
    cov = ds[cols].notna().mean()
    return [c for c in cols if cov[c] >= min_coverage and ds[c].nunique(dropna=True) > 1]


# ---- modelos ---------------------------------------------------------
def make_sklearn(kind: str, light: bool = False):
    """Modelos de scikit-learn con imputación de faltantes.

    `light=True` es la versión para reentrenar muchas veces dentro de un
    backtest: menos árboles y un solo núcleo (los backtests de una
    validación ya corren en paralelo, uno por núcleo).
    """
    from sklearn.impute import SimpleImputer
    from sklearn.pipeline import make_pipeline
    from sklearn.preprocessing import StandardScaler

    if kind == "gradiente":
        from sklearn.ensemble import HistGradientBoostingClassifier

        return HistGradientBoostingClassifier(
            max_depth=3,
            learning_rate=0.05,
            max_iter=150 if light else 200,
            min_samples_leaf=50,
            l2_regularization=1.0,
            class_weight="balanced",
            random_state=7,
        )
    if kind == "logistica":
        from sklearn.linear_model import LogisticRegression

        return make_pipeline(
            SimpleImputer(strategy="median"),
            StandardScaler(),
            LogisticRegression(C=0.3, max_iter=1000, class_weight="balanced"),
        )
    if kind == "bosque":
        from sklearn.ensemble import RandomForestClassifier

        return make_pipeline(
            SimpleImputer(strategy="median"),
            RandomForestClassifier(
                n_estimators=100 if light else 300,
                max_depth=5,
                min_samples_leaf=50,
                max_features="sqrt",
                class_weight="balanced_subsample",
                n_jobs=1 if light else -1,
                random_state=7,
            ),
        )
    raise ValueError(f"Modelo desconocido: «{kind}» (usá gradiente, bosque o logistica)")


def _keras():
    os.environ.setdefault("KERAS_BACKEND", "torch")
    warnings.filterwarnings("ignore", category=DeprecationWarning, module="keras")
    try:
        import keras
    except ImportError:
        raise RuntimeError(
            "Faltan las librerías de redes neuronales (keras y torch): abrí «Instalar "
            "Hornero.bat» para repararlo."
        ) from None
    return keras


class KerasModel:
    """Red densa o LSTM con preprocesamiento propio.

    Misma interfaz que scikit-learn (fit / predict_proba).
    """

    def __init__(self, kind: str, epochs: int = 40, seed: int = 7):
        """Red de Keras: densa («red») o LSTM («lstm»)."""
        self.kind, self.epochs, self.seed = kind, epochs, seed
        self.net = None
        self.imputer = self.scaler = None
        self.history: dict = {}

    def _prep(self, x: np.ndarray, fit: bool) -> np.ndarray:
        from sklearn.impute import SimpleImputer
        from sklearn.preprocessing import StandardScaler

        flat = x.reshape(-1, x.shape[-1])
        if fit:
            self.imputer = SimpleImputer(strategy="median", keep_empty_features=True).fit(flat)
            self.scaler = StandardScaler().fit(self.imputer.transform(flat))
        out = np.clip(self.scaler.transform(self.imputer.transform(flat)), -6, 6)
        return out.reshape(x.shape).astype("float32")

    def _build(self, shape):
        keras = _keras()
        keras.utils.set_random_seed(self.seed)
        kl = keras.layers
        if self.kind == "lstm":
            layers = [
                keras.Input(shape),
                kl.LSTM(32),
                kl.Dropout(0.3),
                kl.Dense(16, activation="relu"),
            ]
        else:
            layers = [
                keras.Input(shape),
                kl.Dense(64, activation="relu"),
                kl.Dropout(0.3),
                kl.Dense(32, activation="relu"),
                kl.Dropout(0.2),
            ]
        net = keras.Sequential(layers + [kl.Dense(1, activation="sigmoid")])
        net.compile(
            optimizer=keras.optimizers.Adam(1e-3),
            loss="binary_crossentropy",
            metrics=[keras.metrics.AUC(name="auc")],
        )
        return net

    def fit(self, x: np.ndarray, y: np.ndarray, sample_weight=None, dates=None, ends=None):
        """Entrena con el 85 % más viejo y valida con el 15 % más nuevo.

        Frena el entrenamiento (early stopping) cuando no mejora en la
        validación.

        Con `dates` y `ends`, la separación es por fecha y se purgan del
        entrenamiento las filas cuya etiqueta termina dentro del tramo
        de validación (AFML cap. 7); si no, el último 15 % de las filas.
        """
        keras = _keras()
        y = np.asarray(y, int)
        pos = max(float(np.mean(y)), 1e-3)
        w = np.where(y == 1, 0.5 / pos, 0.5 / max(1 - pos, 1e-3))  # clases balanceadas
        if sample_weight is not None:
            w = w * np.nan_to_num(np.asarray(sample_weight, float), nan=1.0)
        n = len(y)
        if dates is not None and ends is not None:
            d = pd.to_datetime(pd.Series(dates)).to_numpy()
            e = pd.to_datetime(pd.Series(ends)).to_numpy()
            cut = np.sort(np.unique(d))[int(len(np.unique(d)) * 0.85)]
            val = d >= cut
            tr = (d < cut) & (e < cut)
        else:
            k = int(n * 0.85)
            val = np.arange(n) >= k
            tr = ~val
        if tr.sum() < 50 or val.sum() < 20:  # muy pocos datos: sin validación
            tr, val = np.ones(n, bool), np.zeros(n, bool)
        xs = self._prep(x[tr], fit=True)  # el preprocesado se ajusta solo con entrenamiento
        self.net = self._build(xs.shape[1:])
        stop = keras.callbacks.EarlyStopping(
            monitor="val_loss" if val.any() else "loss", patience=5, restore_best_weights=True
        )
        vdata = (
            (self._prep(x[val], fit=False), y[val].astype("float32"), w[val])
            if val.any()
            else None
        )
        h = self.net.fit(
            xs,
            y[tr].astype("float32"),
            sample_weight=w[tr],
            epochs=self.epochs,
            batch_size=256,
            validation_data=vdata,
            callbacks=[stop],
            verbose=0,
            shuffle=True,
        )
        self.history = {k: [float(v) for v in vals] for k, vals in h.history.items()}
        return self

    def predict_proba(self, x: np.ndarray) -> np.ndarray:
        """Probabilidades de cada clase."""
        p = self.net.predict(self._prep(x, fit=False), verbose=0, batch_size=1024).ravel()
        return np.column_stack([1 - p, p])

    # guardado sin h5py (no tiene versión para Python 3.15): estructura
    # en JSON + pesos en NumPy
    def save(self, path: Path) -> None:
        """Guarda la red en JSON y los pesos en NumPy."""
        import joblib

        (path / "red.json").write_text(self.net.to_json(), encoding="utf-8")
        np.savez(path / "pesos.npz", *self.net.get_weights())
        joblib.dump(
            {"imputer": self.imputer, "scaler": self.scaler, "kind": self.kind},
            path / "preproceso.joblib",
        )

    @classmethod
    def load(cls, path: Path) -> KerasModel:
        """Carga una red guardada con `save`."""
        import joblib

        keras = _keras()
        pre = joblib.load(path / "preproceso.joblib")
        m = cls(pre["kind"])
        m.imputer, m.scaler = pre["imputer"], pre["scaler"]
        m.net = keras.models.model_from_json((path / "red.json").read_text(encoding="utf-8"))
        with np.load(path / "pesos.npz") as z:
            m.net.set_weights([z[f"arr_{i}"] for i in range(len(z.files))])
        return m


def _fit(model, x, y, w, dates, ends):
    """Entrena con pesos por unicidad.

    La red además recibe las fechas para validar sin superposición.
    """
    if isinstance(model, KerasModel):
        return model.fit(x, y, sample_weight=w, dates=dates.to_numpy(), ends=ends.to_numpy())
    return ml.fit_weighted(model, x, y, w)


def make_model(kind: str, epochs: int = 40):
    """Modelo nuevo del tipo pedido."""
    return KerasModel(kind, epochs) if kind in ("red", "lstm") else make_sklearn(kind)


def sequences(
    ds: pd.DataFrame, cols: list[str], length: int = SEQ
) -> tuple[np.ndarray, np.ndarray]:
    """Ventanas de `length` ruedas por especie (para la LSTM).

    Devuelve (X 3D, posiciones de las filas).
    """
    xs, rows = [], []
    for _, g in ds.groupby("_especie", sort=False):
        g = g.sort_values("_fecha")
        v = g[cols].to_numpy(float)
        idx = g.index.to_numpy()
        for i in range(length - 1, len(g)):
            xs.append(v[i - length + 1 : i + 1])
            rows.append(idx[i])
    if not xs:
        return np.empty((0, length, len(cols))), np.empty(0, int)
    order = np.argsort(rows, kind="stable")
    return np.stack(xs)[order], np.asarray(rows)[order]


# ---- validación walk-forward purgada ---------------------------------
def walk_forward_splits(
    dates: pd.Series, ends: pd.Series, n_splits: int = 5, min_train: float = 0.35
):
    """Tramos de prueba consecutivos.

    Se entrena con todo lo anterior cuya etiqueta ya terminó.
    """
    days = np.sort(dates.unique())
    start = int(len(days) * min_train)
    edges = np.linspace(start, len(days), n_splits + 1).astype(int)
    for k in range(n_splits):
        t0, t1 = days[edges[k]], days[min(edges[k + 1], len(days)) - 1]
        test = (dates >= t0) & (dates <= t1)
        train = (dates < t0) & (ends < t0)  # purga
        if train.sum() > 200 and test.sum() > 50:
            yield np.flatnonzero(train.to_numpy()), np.flatnonzero(test.to_numpy())


def metrics(
    y: np.ndarray, p: np.ndarray, fwd: np.ndarray | None = None, threshold: float = 0.55
) -> dict:
    """Métricas fuera de muestra de las probabilidades."""
    from sklearn.metrics import brier_score_loss, log_loss, roc_auc_score

    y = y.astype(int)
    pc = np.clip(p, 1e-6, 1 - 1e-6)
    sel = p >= threshold
    out = {
        "observaciones": int(len(y)),
        "tasa_base": float(y.mean()),
        "auc": float(roc_auc_score(y, p)) if len(np.unique(y)) == 2 else None,
        "exactitud": float(((p >= 0.5) == y).mean()),
        "log_loss": float(log_loss(y, pc, labels=[0, 1])),
        "log_loss_base": float(
            log_loss(y, np.full(len(y), np.clip(y.mean(), 1e-6, 1 - 1e-6)), labels=[0, 1])
        ),
        "brier": float(brier_score_loss(y, pc)),
        "senales": int(sel.sum()),
        "aciertos_senales": float(y[sel].mean()) if sel.any() else None,
    }
    if fwd is not None:
        f = np.asarray(fwd, float)
        ok = np.isfinite(f)
        out["retorno_medio_todas"] = float(f[ok].mean()) if ok.any() else None
        out["retorno_medio_senales"] = float(f[ok & sel].mean()) if (ok & sel).any() else None
    return out


def verdict(m: dict) -> tuple[str, str]:
    """Lectura en lenguaje simple de las métricas fuera de muestra."""
    auc = m.get("auc") or 0.5
    better_ll = m["log_loss"] < m["log_loss_base"]
    lift = (m.get("aciertos_senales") or 0) - m["tasa_base"]
    if auc >= 0.56 and better_ll and lift > 0.03:
        return "ok", (
            "El modelo distingue algo mejor que el azar fuera de muestra. Aun así, validalo con "
            "un "
            "backtest con costos antes de usarlo."
        )
    if auc >= 0.52 and lift > 0:
        return "warn", (
            "Apenas mejor que tirar una moneda. Es lo habitual con precios diarios: puede no "
            "alcanzar para cubrir los costos."
        )
    return "bad", (
        "No predice mejor que el azar fuera de muestra. Usarlo sería operar ruido (López de "
        "Prado, "
        "AFML cap. 1: la mayoría de los descubrimientos en finanzas son falsos)."
    )


def permutation_importance(
    model, x: np.ndarray, y: np.ndarray, cols: list[str], repeats: int = 3, seed: int = 7
) -> list[dict]:
    """Caída del AUC al mezclar cada atributo en el tramo de prueba.

    MDA, AFML cap. 8.
    """
    from sklearn.metrics import roc_auc_score

    if len(np.unique(y)) < 2:
        return []
    rng = np.random.default_rng(seed)
    base = roc_auc_score(y, model.predict_proba(x)[:, 1])
    out = []
    for j, c in enumerate(cols):
        drops = []
        for _ in range(repeats):
            xp = x.copy()
            perm = rng.permutation(len(xp))
            if xp.ndim == 3:
                xp[:, :, j] = xp[perm, :, j]
            else:
                xp[:, j] = xp[perm, j]
            drops.append(base - roc_auc_score(y, model.predict_proba(xp)[:, 1]))
        out.append(
            {"atributo": c, "importancia": float(np.mean(drops)), "desvio": float(np.std(drops))}
        )
    return sorted(out, key=lambda r: r["importancia"], reverse=True)


# ---- entrenamiento completo ------------------------------------------
def train(
    ds: pd.DataFrame,
    kind: str,
    name: str,
    groups,
    horizon: int,
    barrier: float,
    symbols: list[str],
    n_splits: int = 5,
    epochs: int = 40,
    threshold: float = 0.55,
    progress=None,
) -> dict:
    """Entrena, mide fuera de muestra y guarda el modelo."""
    ds = ds[ds["_etiqueta"].notna()].reset_index(drop=True)
    cols = feature_columns(ds)
    if len(ds) < 600 or not cols:
        raise ValueError(
            f"Muy pocos datos para entrenar ({len(ds)} filas). Sumá especies o más historia."
        )
    if kind == "lstm":
        x_all, rows = sequences(ds, cols)
        ds = ds.loc[rows].reset_index(drop=True)
    else:
        x_all = ds[cols].to_numpy(float)
    y_all = ds["_etiqueta"].to_numpy(int)
    w_all = ds["_peso"].fillna(1.0).to_numpy(float) if "_peso" in ds else np.ones(len(ds))
    dates, ends = ds["_fecha"], pd.to_datetime(ds["_fin"])
    folds, oos_p, oos_i = [], [], []
    splits = list(walk_forward_splits(dates, ends, n_splits))
    if not splits:
        raise ValueError("No alcanzan los datos para validar fuera de muestra")
    last_model = last_test = None
    for k, (tr, te) in enumerate(splits):
        if progress:
            progress(
                0.05 + 0.75 * k / len(splits),
                f"Entrenando y probando tramo {k + 1} de {len(splits)}",
            )
        model = _fit(
            make_model(kind, epochs),
            x_all[tr],
            y_all[tr],
            w_all[tr],
            dates.iloc[tr],
            ends.iloc[tr],
        )
        p = model.predict_proba(x_all[te])[:, 1]
        m = metrics(y_all[te], p, ds["_retorno"].to_numpy()[te], threshold)
        m.update(
            {
                "tramo": k + 1,
                "desde": str(dates.iloc[te[0]].date()),
                "hasta": str(dates.iloc[te[-1]].date()),
                "entrenamiento": int(len(tr)),
            }
        )
        folds.append(m)
        oos_p.append(p)
        oos_i.append(te)
        last_model, last_test = model, te
    p_all, i_all = np.concatenate(oos_p), np.concatenate(oos_i)
    summary = metrics(y_all[i_all], p_all, ds["_retorno"].to_numpy()[i_all], threshold)
    level, text = verdict(summary)
    if progress:
        progress(0.82, "Midiendo qué datos importan")
    importance = permutation_importance(last_model, x_all[last_test], y_all[last_test], cols)
    if progress:
        progress(0.9, "Entrenando el modelo final con todos los datos")
    final = _fit(make_model(kind, epochs), x_all, y_all, w_all, dates, ends)
    mid = re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")[:40] or kind
    mid = f"{datetime.now():%Y%m%d-%H%M%S}-{mid}"
    path = folder() / mid
    path.mkdir(parents=True, exist_ok=True)
    if kind in ("red", "lstm"):
        final.save(path)
    else:
        import joblib

        joblib.dump(final, path / "modelo.joblib")
    curve = pd.DataFrame({"fecha": dates.iloc[i_all].to_numpy(), "p": p_all, "y": y_all[i_all]})
    curve = curve.groupby("fecha").agg(p=("p", "mean"), y=("y", "mean"))
    meta = {
        "id": mid,
        "nombre": name,
        "tipo": kind,
        "tipo_nombre": TIPOS[kind],
        "grupos": list(groups),
        "moneda": "USD",  # se entrena con precios en dólares MEP
        "horizonte": horizon,
        "barrera": barrier,
        "especies": symbols,
        "columnas": cols,
        "umbral": threshold,
        "desde": str(dates.min().date()),
        "hasta": str(dates.max().date()),
        "entrenado_hasta": str(ends.max().date()),
        "filas": int(len(ds)),
        "creado": datetime.now().isoformat(timespec="seconds"),
        "fuera_de_muestra": summary,
        "tramos": folds,
        "importancia": importance,
        "veredicto": level,
        "veredicto_texto": text,
        "curva": {
            "fechas": [str(d.date()) for d in curve.index][-1500:],
            "probabilidad": curve["p"].round(4).tolist()[-1500:],
            "acierto": curve["y"].round(4).tolist()[-1500:],
        },
    }
    (path / "meta.json").write_text(
        json.dumps(_clean(meta), ensure_ascii=False, indent=1), encoding="utf-8"
    )
    write_fingerprints(path)  # para no cargar después archivos cambiados por otro
    return meta


def _clean(o):
    if isinstance(o, dict):
        return {k: _clean(v) for k, v in o.items()}
    if isinstance(o, list):
        return [_clean(v) for v in o]
    if isinstance(o, float) and not math.isfinite(o):
        return None
    if isinstance(o, (np.floating, np.integer)):
        return _clean(o.item())
    return o


# ---- modelos guardados -----------------------------------------------
def list_models() -> list[dict]:
    """Modelos guardados, del más nuevo al más viejo."""
    out = []
    for f in sorted(folder().glob("*/meta.json"), reverse=True):
        try:
            m = json.loads(f.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        out.append(
            {
                k: m.get(k)
                for k in (
                    "id",
                    "nombre",
                    "tipo",
                    "tipo_nombre",
                    "grupos",
                    "horizonte",
                    "especies",
                    "desde",
                    "hasta",
                    "entrenado_hasta",
                    "creado",
                    "veredicto",
                )
            }
            | {"auc": (m.get("fuera_de_muestra") or {}).get("auc")}
        )
    return out


def meta(mid: str) -> dict:
    """Datos guardados de un modelo."""
    p = _safe(mid) / "meta.json"
    if not p.exists():
        raise FileNotFoundError(f"No existe el modelo «{mid}»")
    return json.loads(p.read_text(encoding="utf-8"))


def delete(mid: str) -> None:
    """Borra un modelo guardado."""
    p = _safe(mid)
    if p.exists():
        shutil.rmtree(p)


def _safe(mid: str) -> Path:
    try:
        return safe_child(folder(), mid)
    except ValueError:
        raise ValueError("Nombre de modelo inválido") from None


class SavedModel:
    """Modelo guardado listo para predecir dentro de una estrategia."""

    def __init__(self, mid: str):
        """Carga un modelo guardado si sus huellas coinciden."""
        self.meta = meta(mid)
        path = _safe(mid)
        check_fingerprints(path)  # los .joblib son pickles: solo si no cambiaron
        if self.meta["tipo"] in ("red", "lstm"):
            self.model = KerasModel.load(path)
        else:
            import joblib

            self.model = joblib.load(path / "modelo.joblib")
        self.cols = self.meta["columnas"]

    def proba_last(self, feats: pd.DataFrame) -> float | None:
        """Probabilidad para la última rueda de `feats`.

        Atributos de una especie hasta hoy.
        """
        f = feats.reindex(columns=self.cols)
        if self.meta["tipo"] == "lstm":
            if len(f) < SEQ:
                return None
            x = f.iloc[-SEQ:].to_numpy(float)[None, :, :]
        else:
            x = f.iloc[[-1]].to_numpy(float)
        if np.isnan(x).all():
            return None
        return float(self.model.predict_proba(x)[0, 1])
