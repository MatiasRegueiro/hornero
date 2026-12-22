"""Análisis del contexto.

En qué «régimen» está el mercado y qué estrategias encajan mejor con él.

Mide, siempre con datos que ya se conocían cada día (sin mirar el
futuro):

* la tendencia del mercado argentino en dólares: precio contra la media
  de 200 ruedas, pendiente, «efficiency ratio» (Kaufman, Trading Systems
  and Methods, cap. 1) y coeficiente de Hurst (Ehlers, Cycle Analytics,
  cap. 6; Chan, Algorithmic Trading, cap. 2);
* la volatilidad y su percentil histórico, y la caída desde el último
  máximo;
* la amplitud (cuántas acciones están sobre su media), la dispersión y
  la correlación entre acciones;
* la economía: riesgo país, dólar MEP, inflación, VIX y S&P 500;
* las noticias: el tono de los titulares sobre el mercado contra su
  promedio del último año.

Con eso arma las etiquetas de contexto (CONTEXTOS) y puntúa cada
estrategia según su perfil (PERFILES: en qué contextos le suele ir bien
o mal, según los libros) y, si se pide, según la evidencia: cómo le fue
en los días del pasado con un contexto parecido al de hoy.

Nada de esto es una recomendación de inversión: los contextos cambian
sin aviso (López de Prado, Advances in Financial Machine Learning, cap.
17) y lo que anduvo en el pasado puede no repetirse.
"""

from __future__ import annotations

import logging
import math

import numpy as np
import pandas as pd

from . import calendario

TRADING_DAYS = 252
MIN_RUEDAS_NOTICIAS = 60
ER_TREND = 0.20  # efficiency ratio de 60 ruedas: un paseo al azar ronda 0,13 (1/√60)

# ---- los contextos ---------------------------------------------------
CONTEXTOS: dict[str, dict] = {
    "alcista": {
        "nombre": "Tendencia alcista",
        "explica": "El mercado en dólares viene subiendo de forma sostenida, con pocos vaivenes.",
        "mide": "Precio sobre su media de 200 ruedas, media en subida, suba en 6 meses y "
        "efficiency ratio alto.",
        "refs": [
            "Kaufman, Trading Systems and Methods, cap. 1 (efficiency ratio)",
            "Pedersen, Efficiently Inefficient, cap. 12 (por qué existen las tendencias)",
        ],
    },
    "bajista": {
        "nombre": "Tendencia bajista",
        "explica": "El mercado en dólares viene cayendo de forma sostenida.",
        "mide": "Precio bajo su media de 200 ruedas, media en baja, caída en 6 meses y "
        "efficiency ratio alto.",
        "refs": ["Clenow, Following the Trend (sección «Crisis Alpha»)"],
    },
    "lateral": {
        "nombre": "Mercado lateral",
        "explica": "Sin una dirección clara: sube y baja dentro de un rango, con mucho «ruido».",
        "mide": "Ni alcista ni bajista: efficiency ratio bajo o señales mezcladas. El "
        "coeficiente de Hurst cerca o "
        "debajo de 0,5 lo confirma («modo ciclo»).",
        "refs": [
            "Ehlers, Cycle Analytics for Traders, cap. 6 (modo tendencia y modo ciclo)",
            "Chan, Algorithmic Trading, cap. 2 (reversión a la media)",
        ],
    },
    "vol_alta": {
        "nombre": "Volatilidad alta",
        "explica": "Los precios se mueven mucho más que de costumbre: más riesgo y más "
        "«latigazos».",
        "mide": "Volatilidad de 20 ruedas en el 25 % más alto de los últimos cinco años.",
        "refs": ["Carver, Systematic Trading, cap. 9 (ajustar el tamaño al riesgo)"],
    },
    "vol_baja": {
        "nombre": "Volatilidad baja",
        "explica": "Los precios se mueven poco: mercado tranquilo.",
        "mide": "Volatilidad de 20 ruedas en el 25 % más bajo de los últimos cinco años.",
        "refs": ["Taleb, Fooled by Randomness (la calma no es lo mismo que la seguridad)"],
    },
    "estres": {
        "nombre": "Estrés argentino",
        "explica": "El riesgo país o el dólar MEP suben fuerte: miedo a una crisis de deuda o a "
        "una devaluación.",
        "mide": "Riesgo país +15 % o más en 20 ruedas, o dólar MEP +8 % o más en 20 ruedas.",
        "refs": [
            "Katsanos, Intermarket Trading Strategies (otros mercados confirman o niegan una "
            "señal)"
        ],
    },
    "mejora": {
        "nombre": "Mejora argentina",
        "explica": "El riesgo país viene bajando: entra plata a los activos argentinos.",
        "mide": "Riesgo país −10 % o más en 60 ruedas, sin estrés reciente.",
        "refs": ["Clenow, Stocks on the Move, cap. 6 (no comprar cuando el índice está en baja)"],
    },
    "dispersion": {
        "nombre": "Mucha diferencia entre acciones",
        "explica": "Algunas acciones suben mucho y otras no: elegir bien cuáles tener importa "
        "más.",
        "mide": "Desvío entre los retornos de 6 meses de las acciones, en el 30 % más alto de su "
        "historia.",
        "refs": ["Gray y Vogel, Quantitative Momentum (elegir las acciones con más momentum)"],
    },
    "correlacion": {
        "nombre": "Todo se mueve junto",
        "explica": "Las acciones suben y bajan juntas: diversificar entre ellas ayuda poco.",
        "mide": "Correlación media de 60 ruedas entre las acciones mayor a 0,6.",
        "refs": [
            "López de Prado, Advances in Financial Machine Learning, cap. 16 (carteras y "
            "correlaciones)"
        ],
    },
    "noticias": {
        "nombre": "Noticias fuertes",
        "explica": "Hay muchas más noticias que de costumbre o un tono muy distinto al habitual.",
        "mide": "Titulares sobre el mercado de los últimos 10 días: cantidad 1,5 veces la "
        "habitual o tono a más "
        "de 1 desvío de su promedio del último año.",
        "refs": ["Chan, Algorithmic Trading, cap. 6 (noticias y sentimiento)"],
    },
}

# ---- en qué contextos le suele ir bien o mal a cada estrategia -------
# peso: +2 ideal, +1 favorable, −1 desfavorable, −2 muy desfavorable (lo
# que no figura es neutro)
PERFILES: dict[str, dict[str, tuple[int, str]]] = {
    "comprar_mantener": {
        "alcista": (2, "toma toda la suba sin pagar costos"),
        "mejora": (2, "la mejora argentina empuja a todo el mercado"),
        "bajista": (-2, "no tiene ninguna defensa ante una caída larga"),
        "estres": (-2, "aguanta toda la caída de una crisis"),
        "vol_alta": (-1, "las caídas grandes duelen sin salida"),
    },
    "cartera_fija": {
        "lateral": (1, "rebalancear vende caro y compra barato cuando los precios van y vienen"),
        "alcista": (1, "participa de la suba con la parte en acciones"),
        "bajista": (-1, "el rebalanceo compra más de lo que sigue cayendo"),
        "correlacion": (-1, "si todo se mueve junto, repartir entre activos ayuda poco"),
        "estres": (-1, "en las crisis argentinas acciones y bonos caen juntos"),
    },
    "cartera_on": {
        "vol_alta": (1, "la renta fija en dólares se mueve mucho menos que las acciones"),
        "bajista": (1, "los cupones siguen llegando aunque las acciones caigan"),
        "lateral": (1, "cobra intereses aunque el mercado no vaya a ningún lado"),
        "alcista": (-1, "en las subas fuertes rinde mucho menos que las acciones"),
        "estres": (
            -1,
            "si sube el riesgo argentino, también bajan los precios de las ON (aunque menos que "
            "los bonos)",
        ),
    },
    "paridad_riesgo": {
        "vol_alta": (1, "le da menos peso a lo que se volvió más riesgoso"),
        "lateral": (1, "rebalancea entre activos que se turnan"),
        "correlacion": (-2, "sin correlaciones bajas no hay riesgo que repartir"),
        "estres": (-1, "en una crisis las correlaciones se van a 1"),
    },
    "minima_varianza": {
        "vol_alta": (2, "busca justamente la combinación que menos se mueve"),
        "bajista": (1, "suele caer menos que el mercado"),
        "estres": (1, "se refugia en lo más tranquilo"),
        "alcista": (-1, "en las subas fuertes se queda atrás"),
        "correlacion": (-1, "con todo correlacionado hay poco para combinar"),
    },
    "hrp": {
        "vol_alta": (1, "reparte el riesgo y le da menos peso a lo volátil"),
        "dispersion": (1, "aprovecha que hay grupos de acciones que se comportan distinto"),
        "correlacion": (-1, "si todo se mueve junto, los grupos se desdibujan"),
    },
    "baja_volatilidad": {
        "bajista": (2, "las acciones tranquilas suelen caer menos"),
        "vol_alta": (1, "se queda con lo más estable"),
        "estres": (1, "defensiva en momentos de miedo"),
        "alcista": (-1, "las subas fuertes las lideran las acciones más riesgosas"),
        "mejora": (-1, "en los rallies argentinos suben más los bancos y las de más riesgo"),
    },
    "barbell_taleb": {
        "vol_alta": (1, "la pérdida máxima está acotada al lado riesgoso"),
        "estres": (1, "la mayor parte está a salvo"),
        "alcista": (1, "el lado riesgoso captura las subas explosivas"),
        "lateral": (-1, "sin subas grandes, el lado riesgoso se desgasta"),
    },
    "intermercado": {
        "alcista": (2, "necesita que el mundo y la acción vayan para arriba"),
        "dispersion": (1, "elige las acciones que le ganan a la referencia"),
        "lateral": (-1, "la fuerza relativa cruza su media muchas veces y genera costos"),
    },
    "momentum_rotacion": {
        "alcista": (2, "los líderes de la suba siguen liderando un tiempo"),
        "dispersion": (2, "cuanto más se separan las acciones, más gana el ranking"),
        "lateral": (-1, "los líderes cambian seguido y la rotación paga costos"),
        "vol_alta": (-1, "en los rebotes bruscos el momentum se da vuelta («crash del momentum»)"),
        "correlacion": (-1, "si todas se mueven igual, el ranking no distingue"),
    },
    "reversion_semanal": {
        "lateral": (2, "los excesos de la semana se corrigen"),
        "vol_alta": (1, "hay más sobrerreacciones para aprovechar (pero cuidado con los costos)"),
        "dispersion": (1, "hay más diferencia entre ganadoras y perdedoras de la semana"),
        "bajista": (-1, "comprar lo que más cayó en una caída larga es atajar un cuchillo"),
    },
    "riesgo_pais": {
        "mejora": (2, "está hecha para estar invertida mientras el riesgo país baja"),
        "estres": (1, "se sale cuando el riesgo país sube"),
        "lateral": (-1, "si el riesgo país va y viene, entra y sale de más"),
    },
    "tendencia_macro": {
        "alcista": (2, "sigue la tendencia de las acciones"),
        "estres": (1, "frena y reduce cuando el dólar o el riesgo país se disparan"),
        "lateral": (-1, "sin tendencia, las medias se cruzan seguido"),
    },
    "momentum_noticias": {
        "noticias": (2, "vive de las noticias fuertes y de que el mercado reaccione de a poco"),
        "dispersion": (1, "las noticias de cada empresa la separan del resto"),
    },
    "cambio_de_mes": {
        "vol_alta": (-1, "con mucho ruido, unos pocos días de calendario pesan poco")
    },
    "clasificador_ml": {
        "noticias": (1, "si el modelo usa noticias, un flujo fuerte le da información"),
        "lateral": (-1, "con poca señal en los precios, el modelo aprende más ruido"),
    },
    "lanzamiento_cubierto": {
        "lateral": (2, "cobra la prima y la acción no se escapa del strike"),
        "vol_alta": (1, "las primas son más caras (pero la acción también puede caer más)"),
        "alcista": (-1, "resigna lo que la acción sube por encima del strike"),
        "bajista": (-1, "la prima cubre poco de la caída"),
    },
    "bandas_bollinger": {
        "lateral": (2, "los precios rebotan dentro de un rango"),
        "bajista": (-2, "compra caídas que siguen cayendo"),
    },
    "rsi_corto": {
        "alcista": (1, "compra los retrocesos cortos dentro de una suba"),
        "lateral": (1, "los bajones de dos o tres días suelen rebotar"),
        "vol_alta": (1, "los retrocesos son más marcados"),
        "bajista": (-2, "los bajones no rebotan en una caída larga"),
    },
    "retroceso_tendencia": {
        "alcista": (2, "compra los retrocesos fuertes de una tendencia que sigue"),
        "vol_alta": (1, "hay retrocesos más grandes para aprovechar"),
        "lateral": (-1, "sin tendencia, el filtro casi no la deja operar"),
        "bajista": (-1, "el retroceso puede ser el comienzo de una caída grande"),
    },
    "rotacion_pares": {
        "lateral": (1, "la relación entre los dos bonos va y viene"),
        "estres": (
            -2,
            "en una crisis la relación entre ley local y ley Nueva York puede cambiar para "
            "siempre",
        ),
    },
    "tendencia_ema": {
        "alcista": (2, "se sube a la tendencia y la sigue"),
        "bajista": (1, "se queda afuera y evita la caída"),
        "lateral": (-2, "compra arriba y vende abajo una y otra vez («latigazos»)"),
    },
    "ruptura_donchian": {
        "alcista": (2, "los máximos nuevos marcan tendencias que siguen"),
        "bajista": (1, "no compra y sale con el stop"),
        "lateral": (-2, "muchas rupturas falsas"),
    },
    "momentum_serie_temporal": {
        "alcista": (2, "tiene lo que vale más que hace 6 y 12 meses"),
        "bajista": (1, "se va saliendo de lo que cae"),
        "lateral": (-1, "entra y sale cerca de los mismos precios"),
        "correlacion": (-1, "todas las especies entran y salen juntas"),
    },
    "ewmac_carver": {
        "alcista": (2, "varias velocidades de tendencia a favor"),
        "bajista": (1, "el pronóstico baja a cero y se sale"),
        "vol_alta": (1, "achica las posiciones cuando sube el riesgo"),
        "lateral": (-1, "los pronósticos van y vienen y generan costos"),
    },
    "tendencia_ehlers": {
        "alcista": (1, "sigue la tendencia con poco retraso"),
        "bajista": (1, "sale rápido cuando la tendencia se da vuelta"),
        "lateral": (-1, "da señales falsas con mucho ruido"),
    },
}


def perfil(sid: str) -> list[dict]:
    """Perfil de contextos de una estrategia, para mostrar.

    Lo neutro no se lista.
    """
    return [
        {"contexto": k, "nombre": CONTEXTOS[k]["nombre"], "peso": w, "por_que": why}
        for k, (w, why) in sorted(PERFILES.get(sid, {}).items(), key=lambda kv: -kv[1][0])
    ]


# ---- medidas ---------------------------------------------------------
def efficiency_ratio(s: pd.Series, n: int = 60) -> pd.Series:
    """Kaufman: movimiento neto / suma de los movimientos de cada rueda.

    1 = línea recta, ~0 = puro ruido.
    """
    net = (s - s.shift(n)).abs()
    path = s.diff().abs().rolling(n, min_periods=n).sum()
    return net / path.replace(0, np.nan)


def hurst(s: pd.Series, lags: range = range(2, 21)) -> float:
    """Coeficiente de Hurst (Chan, cap. 2).

    Se estima por cómo crecen las diferencias a distintos plazos.

    0,5 = paseo al azar; más de 0,5 = tendencia («modo tendencia» de
    Ehlers); menos = vuelve a la media. Usa la raíz del promedio de los
    cuadrados (no el desvío): el desvío le resta la deriva y haría que
    una tendencia limpia parezca ruido.
    """
    x = np.log(s.dropna().to_numpy(dtype=float))
    if len(x) < max(lags) * 5:
        return float("nan")
    tau = [math.sqrt(float(np.mean((x[lag:] - x[:-lag]) ** 2))) for lag in lags]
    if min(tau) <= 0:
        return float("nan")
    return float(np.polyfit(np.log(list(lags)), np.log(tau), 1)[0])


def labels(market: pd.Series) -> pd.DataFrame:
    """Etiquetas de tendencia y volatilidad para cada día.

    Con datos hasta ese día.
    """
    m = market.dropna()
    sma = m.rolling(200, min_periods=150).mean()
    slope = sma.pct_change(20)
    ret = m.pct_change(120)
    er = efficiency_ratio(m, 60)
    up = (m > sma) & (slope > 0) & (ret > 0) & (er >= ER_TREND)
    down = (m < sma) & (slope < 0) & (ret < 0) & (er >= ER_TREND)
    trend = pd.Series(np.where(up, "alcista", np.where(down, "bajista", "lateral")), index=m.index)
    trend[sma.isna() | er.isna()] = None
    vol = np.log(m).diff().rolling(20, min_periods=15).std() * math.sqrt(TRADING_DAYS)
    pct = vol.rolling(5 * TRADING_DAYS, min_periods=TRADING_DAYS).rank(pct=True)
    vlab = pd.Series(
        np.where(pct > 0.75, "alta", np.where(pct < 0.25, "baja", "normal")), index=m.index
    )
    vlab[pct.isna()] = None
    return pd.DataFrame(
        {
            "tendencia": trend,
            "volatilidad": vlab,
            "vol": vol,
            "vol_pct": pct,
            "er": er,
            "media200": sma,
        }
    )


def market_series(
    merval: pd.Series | None, mep: pd.Series | None, stocks_usd: dict[str, pd.Series]
) -> tuple[pd.Series | None, str]:
    """Mercado argentino en dólares.

    El Merval / MEP o, si no está, el promedio de tus acciones.
    """
    if merval is not None and not merval.empty and mep is not None and not mep.empty:
        idx = merval.index.union(mep.index)
        usd = (
            (merval.reindex(idx).ffill() / mep.reindex(idx).ffill()).reindex(merval.index).dropna()
        )
        if len(usd) > 250:
            return usd, "Merval en dólares MEP"
    rets = pd.DataFrame({k: v.pct_change() for k, v in stocks_usd.items()}).dropna(how="all")
    if rets.shape[1] >= 3 and len(rets) > 250:
        return (
            1 + rets.mean(axis=1).fillna(0)
        ).cumprod(), f"promedio de {rets.shape[1]} acciones en dólares"
    return None, ""


def cross_section(stocks_usd: dict[str, pd.Series]) -> dict:
    """Amplitud, dispersión y correlación media entre acciones.

    La dispersión viene con su percentil.
    """
    px = pd.DataFrame(stocks_usd).sort_index().ffill(limit=5)
    px = px.loc[:, px.notna().sum() > 260]
    if px.shape[1] < 4:
        return {}
    above = (px.iloc[-1] > px.rolling(200, min_periods=150).mean().iloc[-1]).mean()
    r126 = px.pct_change(126, fill_method=None)
    disp = r126.std(axis=1).dropna()
    rets = px.pct_change(fill_method=None).iloc[-60:]
    c = rets.corr().to_numpy()
    corr = float(np.nanmean(c[np.triu_indices_from(c, 1)]))
    return {
        "especies": int(px.shape[1]),
        "amplitud": float(above),
        "dispersion": float(disp.iloc[-1]) if len(disp) else float("nan"),
        "dispersion_pct": float((disp <= disp.iloc[-1]).mean())
        if len(disp) > 250
        else float("nan"),
        "correlacion": corr,
    }


def _chg(s: pd.Series | None, n: int) -> float:
    """Variación en `n` ruedas.

    Las series del dólar y del riesgo país traen también fines de semana
    y feriados, que no cuentan.
    """
    if s is None or s.dropna().empty:
        return float("nan")
    s = s.dropna()
    dias = calendario.ruedas(s.index[0], s.index[-1])
    s = s.reindex(s.index.union(dias)).ffill().reindex(dias).dropna()
    if len(s) <= n:
        return float("nan")
    return float(s.iloc[-1] / s.iloc[-1 - n] - 1)


def macro_snapshot(get) -> dict:
    """`get(id)` devuelve la serie (fechada cuando se conoce) o None."""
    out = {}
    rp, mep, inf, vix, spx = (
        get(k) for k in ("riesgo_pais", "dolar_mep", "inflacion_mensual", "vix", "sp500")
    )
    if rp is not None and len(rp) > 60:
        out["riesgo_pais"] = {
            "valor": float(rp.iloc[-1]),
            "cambio_20": _chg(rp, 20),
            "cambio_60": _chg(rp, 60),
            "fecha": str(rp.index[-1].date()),
        }
    if mep is not None and len(mep) > 20:
        out["dolar_mep"] = {
            "valor": float(mep.iloc[-1]),
            "cambio_20": _chg(mep, 20),
            "cambio_60": _chg(mep, 60),
            "fecha": str(mep.index[-1].date()),
        }
    if inf is not None and len(inf) > 3:
        out["inflacion"] = {
            "valor": float(inf.iloc[-1]),
            "anterior": float(inf.iloc[-2]),
            "promedio_3": float(inf.iloc[-3:].mean()),
            "fecha": str(inf.index[-1].date()),
        }
    if vix is not None and len(vix) > 260:
        out["vix"] = {
            "valor": float(vix.iloc[-1]),
            "percentil": float((vix.iloc[-5 * TRADING_DAYS :] <= vix.iloc[-1]).mean()),
            "fecha": str(vix.index[-1].date()),
        }
    if spx is not None and len(spx) > 210:
        out["sp500"] = {
            "sobre_media200": bool(spx.iloc[-1] > spx.rolling(200).mean().iloc[-1]),
            "cambio_120": _chg(spx, 120),
            "fecha": str(spx.index[-1].date()),
        }
    return out


def news_snapshot(daily: pd.DataFrame | None) -> dict:
    """De `noticias.daily_news(db, "MERCADO", ...)`.

    Cantidad y tono de los últimos 10 días contra el año. Se compara
    solo con las ruedas desde que hay titulares guardados: contar como
    cero los meses anteriores hacía que siempre pareciera haber muchas
    noticias. Con menos de `MIN_RUEDAS_NOTICIAS`, no se compara.
    """
    if daily is None or daily.empty or daily["n_noticias"].sum() < 30:
        return {}
    d = daily.iloc[-TRADING_DAYS:]
    d = d.loc[d.index[(d["n_noticias"] > 0).to_numpy().argmax()] :]
    n10 = float(d["n_noticias"].iloc[-10:].sum())
    if len(d) < MIN_RUEDAS_NOTICIAS:
        return {"titulares_10d": int(n10), "ruedas": len(d)}
    base = float(d["n_noticias"].mean()) * 10
    s = d["sentimiento"]
    s10 = float(s.iloc[-10:].mean()) if s.iloc[-10:].notna().any() else float("nan")
    sd = float(s.std()) if s.notna().sum() > 30 else float("nan")
    z = (
        (s10 - float(s.mean())) / sd
        if sd and math.isfinite(sd) and sd > 0 and math.isfinite(s10)
        else float("nan")
    )
    return {
        "titulares_10d": int(n10),
        "ruedas": len(d),
        "relacion_volumen": n10 / base if base > 0 else float("nan"),
        "tono_10d": s10,
        "tono_z": z,
    }


def active(snapshot: dict) -> list[str]:
    """Qué contextos están activos hoy, a partir de las medidas."""
    out = []
    t = snapshot.get("mercado", {})
    if t.get("tendencia"):
        out.append(t["tendencia"])
    if t.get("volatilidad") == "alta":
        out.append("vol_alta")
    elif t.get("volatilidad") == "baja":
        out.append("vol_baja")
    mac = snapshot.get("macro", {})
    rp, mep = mac.get("riesgo_pais", {}), mac.get("dolar_mep", {})
    stress = (rp.get("cambio_20", 0) or 0) >= 0.15 or (mep.get("cambio_20", 0) or 0) >= 0.08
    if stress:
        out.append("estres")
    elif (rp.get("cambio_60", 0) or 0) <= -0.10:
        out.append("mejora")
    cs = snapshot.get("acciones", {})
    if (cs.get("dispersion_pct") or 0) >= 0.70:
        out.append("dispersion")
    if (cs.get("correlacion") or 0) > 0.60:
        out.append("correlacion")
    nw = snapshot.get("noticias", {})
    z, vr = nw.get("tono_z"), nw.get("relacion_volumen")
    if (vr is not None and math.isfinite(vr) and vr >= 1.5) or (
        z is not None and math.isfinite(z) and abs(z) >= 1
    ):
        out.append("noticias")
    return out


def evidence(returns: pd.Series, lab: pd.DataFrame, today: dict) -> dict:
    """Cómo le fue a una estrategia en días con un contexto parecido.

    La etiqueta de cada día es la de la rueda anterior (la que se
    conocía al decidir), así no hay información del futuro. Si hay menos
    de 60 días con la misma tendencia y volatilidad, usa solo la
    tendencia.
    """
    r = returns.dropna()
    lab = lab.shift(1).reindex(r.index)
    t, v = today.get("tendencia"), today.get("volatilidad")
    mask = (lab["tendencia"] == t) & (lab["volatilidad"] == v)
    scope = "tendencia y volatilidad"
    if mask.sum() < 60:
        mask, scope = lab["tendencia"] == t, "solo tendencia"
    out = {
        "dias": int(mask.sum()),
        "parecido": scope,
        "desde": str(lab["tendencia"].first_valid_index().date()) if len(lab.dropna()) else None,
    }
    if mask.sum() >= 60:
        x = r[mask]
        sd = x.std()
        out.update(
            {
                "retorno": float((1 + x).prod() - 1),  # de todos esos días juntos
                "sharpe": float(x.mean() / sd * math.sqrt(TRADING_DAYS)) if sd > 0 else 0.0,
            }
        )
    last = r.iloc[-126:]
    out["ultimos_6m"] = float((1 + last).prod() - 1) if len(last) > 60 else None
    return out


def score(sid: str, contexts: list[str], ev: dict | None = None) -> dict:
    """Puntaje de una estrategia para el contexto de hoy.

    Encaje de su perfil con los contextos de hoy más la evidencia en
    días parecidos, si la hay.
    """
    prof = PERFILES.get(sid, {})
    reasons = [
        {"contexto": CONTEXTOS[c]["nombre"], "peso": prof[c][0], "por_que": prof[c][1]}
        for c in contexts
        if c in prof
    ]
    fit = sum(r["peso"] for r in reasons)
    sharpe = (ev or {}).get("sharpe")
    bonus = max(-2.0, min(2.0, sharpe)) if sharpe is not None and math.isfinite(sharpe) else 0.0
    total = fit + bonus
    verdict = (
        "encaja bien"
        if total >= 2
        else "puede andar"
        if total >= 0.75
        else "neutra"
        if total > -0.75
        else "no encaja"
    )
    return {
        "encaje": fit,
        "evidencia": round(bonus, 2),
        "total": round(total, 2),
        "veredicto": verdict,
        "razones": sorted(reasons, key=lambda r: -abs(r["peso"])),
    }


def summary(snapshot: dict, contexts: list[str]) -> list[str]:
    """Frases simples que describen el contexto de hoy."""
    out = []
    t = snapshot.get("mercado", {})
    if t:
        trend = {
            "alcista": "en tendencia alcista",
            "bajista": "en tendencia bajista",
            "lateral": "lateral, sin una dirección clara",
        }.get(t.get("tendencia"), "sin datos suficientes")
        vol = {
            "alta": "con volatilidad alta",
            "baja": "con volatilidad baja",
            "normal": "con volatilidad normal",
        }.get(t.get("volatilidad"), "")
        out.append(
            f"El mercado argentino en dólares ({t.get('fuente')}) está "
            f"{trend}{', ' + vol if vol else ''}."
        )
    if "estres" in contexts:
        out.append("Hay estrés: el riesgo país o el dólar MEP subieron fuerte en el último mes.")
    elif "mejora" in contexts:
        out.append("El riesgo país viene bajando: el contexto argentino mejora.")
    if "dispersion" in contexts:
        out.append(
            "Las acciones se separan mucho entre sí: elegir cuáles tener pesa más que de "
            "costumbre."
        )
    if "correlacion" in contexts:
        out.append("Las acciones se mueven muy juntas: diversificar entre ellas ayuda poco.")
    if "noticias" in contexts:
        out.append("Las noticias están más intensas que de costumbre.")
    return out


# ---- -----------------------------------------------------------------
# evidencia: un backtest por estrategia (se reparte entre núcleos)
def run_backtest(task: tuple) -> tuple[str, pd.Series | None, str | None]:
    """Task = (id, StrategySpec, velas, registro, ajustes, series).

    Devuelve los retornos diarios en dólares.
    """
    sid, spec, data, registry, cfg, series = task
    from .backtest import Backtest

    try:
        r = Backtest(spec({}), data, registry, cfg, monte_carlo_sims=0, series=series).run()
        return sid, r.equity["equity_usd"].pct_change().dropna(), None
    except (KeyError, ValueError) as e:
        return sid, None, str(e).strip("'\"")
    # noqa: BLE001 - una estrategia con un problema no frena el análisis
    # de las demás
    except Exception as e:
        import traceback

        logging.getLogger("hornero").error(
            "La estrategia %s falló en el análisis de contexto:\n%s", sid, traceback.format_exc()
        )
        return (
            sid,
            None,
            f"no se pudo probar ({type(e).__name__}: {e}); el detalle quedó en logs/app.log",
        )
