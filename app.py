"""Tablero de videojuegos con la API de RAWG.

Evaluación EC.03.02 - Herramientas de Visualización, UPQ.
API propia de la evaluación EC.02.02 (práctica P12) y EP.03.01.
Fuente de datos: RAWG Video Games Database API (https://api.rawg.io/api/games).
La llave se lee únicamente de st.secrets["rawg_key"]; nunca va en el código.
Se pide gratis en https://rawg.io/apidocs (Get API Key).
"""

import datetime as dt
import os

import matplotlib.pyplot as plt
import pandas as pd
import requests
import streamlit as st

GRIS = "#B9C3D1"
AZUL = "#1C4C9A"
CUALI = ["#E69F00", "#56B4E9", "#009E73", "#0072B2"]
API = "https://api.rawg.io/api"
MIN_REGISTROS = 200

st.set_page_config(page_title="Tablero de videojuegos (RAWG)", layout="wide")


def leer_key():
    try:
        if "rawg_key" in st.secrets:
            return str(st.secrets["rawg_key"]).strip()
    except Exception:
        pass
    if os.environ.get("RAWG_KEY"):
        return os.environ["RAWG_KEY"].strip()
    return None


KEY = leer_key()

if not KEY:
    st.error("Falta la llave de RAWG.")
    st.markdown(
        "1. Pídela gratis en https://rawg.io/apidocs (Get API Key).\n"
        "2. Crea la carpeta `.streamlit` junto a este archivo.\n"
        "3. Dentro, un archivo `secrets.toml` con la línea:\n"
        '   `rawg_key="TU_LLAVE_AQUI"`\n'
        "4. Vuelve a cargar esta página."
    )
    st.stop()


@st.cache_data(ttl=3600, show_spinner=False)
def consultar_generos(key):
    respuesta = requests.get(
        f"{API}/genres", params={"key": key, "page_size": 40}, timeout=30
    )
    respuesta.raise_for_status()
    return [(g["slug"], g["name"]) for g in respuesta.json()["results"]]


def normalizar_juegos(resultados):
    """Convierte la lista 'results' de RAWG en un DataFrame limpio."""
    filas = []
    for j in resultados:
        filas.append(
            {
                "nombre": j.get("name"),
                "released": pd.to_datetime(j.get("released"), errors="coerce"),
                "rating": pd.to_numeric(j.get("rating"), errors="coerce"),
                "ratings_count": pd.to_numeric(
                    j.get("ratings_count"), errors="coerce"
                ),
                "playtime": pd.to_numeric(j.get("playtime"), errors="coerce"),
                "genres": ", ".join(g["name"] for g in j.get("genres", [])),
                "genre_main": (j.get("genres") or [{}])[0].get("name"),
            }
        )
    df = pd.DataFrame(filas)
    df = df.drop_duplicates(subset=["nombre", "released"])
    return df


@st.cache_data(ttl=3600, show_spinner=False)
def consultar_juegos(key, genero, inicio, fin, orden, paginas):
    params = {
        "key": key,
        "page_size": 40,
        "dates": f"{inicio},{fin}",
        "ordering": orden,
    }
    if genero:
        params["genres"] = genero
    resultados = []
    url = f"{API}/games"
    for _ in range(paginas):
        try:
            respuesta = requests.get(url, params=params, timeout=60)
        except requests.RequestException:
            raise ConnectionError(
                "No se pudo contactar la API de RAWG. Revisa tu conexión."
            )
        if respuesta.status_code in (401, 403):
            raise PermissionError(
                "La llave de RAWG no fue aceptada. Revisa el valor de "
                "rawg_key en los Secrets."
            )
        if respuesta.status_code == 429:
            raise PermissionError(
                "Demasiadas peticiones a RAWG. Espera un momento y recarga."
            )
        respuesta.raise_for_status()
        datos = respuesta.json()
        resultados.extend(datos.get("results", []))
        siguiente = datos.get("next")
        if not siguiente:
            break
        url, params = siguiente, None
    if not resultados:
        raise ValueError("RAWG no devolvió juegos con esos filtros.")
    return normalizar_juegos(resultados)


with st.sidebar:
    st.header("Qué consultar")
    try:
        generos = consultar_generos(KEY)
    except Exception:
        generos = []
    opciones_genero = {"Todos": ""} | {
        nombre: slug for slug, nombre in generos
    }
    genero_elegido = st.selectbox("Género", list(opciones_genero.keys()))
    rango = st.date_input(
        "Lanzados entre",
        value=(dt.date(2020, 1, 1), dt.date(2025, 12, 31)),
        min_value=dt.date(2010, 1, 1),
        max_value=dt.date.today(),
    )
    orden = st.selectbox(
        "Ordenar por",
        ["-added", "-rating", "-released", "-metacritic"],
        format_func=lambda o: {
            "-added": "Más populares",
            "-rating": "Mejor rating",
            "-released": "Más recientes",
            "-metacritic": "Mejor Metacritic",
        }[o],
    )
    rating_min = st.slider(
        "Rating mínimo", min_value=0.0, max_value=5.0, value=0.0, step=0.5
    )
    paginas = st.slider("Páginas de 40 juegos", 1, 8, 6)
    st.caption("Fuente: RAWG Video Games Database API")

if not isinstance(rango, (list, tuple)) or len(rango) != 2:
    st.warning("Elige una fecha de inicio y una fecha de fin.")
    st.stop()
inicio, fin = rango
if inicio >= fin:
    st.error("La fecha inicial debe ser anterior a la final.")
    st.stop()

with st.spinner("Consultando RAWG..."):
    try:
        df = consultar_juegos(
            KEY,
            opciones_genero[genero_elegido],
            str(inicio),
            str(fin),
            orden,
            paginas,
        )
    except PermissionError as e:
        st.error(str(e))
        st.stop()
    except ValueError as e:
        st.warning(str(e))
        st.stop()
    except (ConnectionError, requests.exceptions.RequestException) as e:
        st.error(f"No se pudo consultar RAWG: {e}")
        st.stop()

limpio = df.dropna(subset=["rating"]).copy()
limpio = limpio[limpio["rating"] >= rating_min]
if limpio.empty:
    st.warning("Ningún juego cumple los filtros elegidos. Afloja el rating mínimo.")
    st.stop()
if len(limpio) < MIN_REGISTROS:
    st.warning(
        f"La consulta devolvió {len(limpio)} juegos después de limpiar, "
        f"menos de los {MIN_REGISTROS} que pide la evaluación. Sube el número "
        "de páginas o amplía el rango de fechas."
    )

st.title("Tablero de videojuegos (RAWG)")
st.caption(
    f"Género: {genero_elegido} · lanzados del {inicio} al {fin} · "
    f"consultado el {dt.datetime.now():%d/%m/%Y %H:%M}"
)

mejor = limpio.sort_values("rating", ascending=False).iloc[0]
c1, c2, c3, c4 = st.columns(4)
c1.metric("Juegos consultados", len(limpio))
c2.metric("Rating promedio", f"{limpio['rating'].mean():.2f} / 5")
c3.metric("Mejor valorado", mejor["nombre"], delta=f"{mejor['rating']:.2f} / 5")
c4.metric(
    "Horas de juego promedio",
    f"{limpio['playtime'].mean():.1f} h"
    if limpio["playtime"].notna().any()
    else "sin dato",
)

st.divider()
st.caption("Datos: RAWG — https://rawg.io")

pct_3_4 = 100 * ((limpio["rating"] >= 3) & (limpio["rating"] < 4)).mean()
fig1, ax1 = plt.subplots(figsize=(6, 3.8))
ax1.hist(limpio["rating"], bins=15, color=AZUL)
ax1.set_title(f"El {pct_3_4:.0f}% de los juegos tiene rating entre 3 y 4")
ax1.set_xlabel("Rating (0 a 5)")
ax1.set_ylabel("Juegos")
st.pyplot(fig1)

por_genero = (
    limpio.dropna(subset=["genre_main"])
    .groupby("genre_main")["rating"]
    .agg(["mean", "count"])
)
por_genero = por_genero[por_genero["count"] >= 3].sort_values(
    "mean", ascending=False
).head(8)
top_genero = por_genero.index[0] if not por_genero.empty else "—"
fig2, ax2 = plt.subplots(figsize=(6, 3.8))
ax2.barh(
    por_genero.index[::-1], por_genero["mean"][::-1], color=CUALI[2]
)
ax2.set_xlim(0, 5)
ax2.set_title(f"Los juegos de {top_genero} tienen el mejor rating promedio")
ax2.set_xlabel("Rating promedio (0 a 5)")
st.pyplot(fig2)

corr = limpio["rating"].corr(limpio["playtime"])
if abs(corr) < 0.3:
    titulo_rel = "Jugar más horas no significa mejor rating"
else:
    titulo_rel = (
        "A más horas de juego, mejor rating"
        if corr > 0
        else "A más horas de juego, peor rating"
    )
top5 = (
    limpio["genre_main"].value_counts().head(5).index.tolist()
)
limpio["genero_graf"] = limpio["genre_main"].where(
    limpio["genre_main"].isin(top5), "Otros"
)
fig3, ax3 = plt.subplots(figsize=(6, 3.8))
for i, g in enumerate(limpio["genero_graf"].dropna().unique()):
    sub = limpio[limpio["genero_graf"] == g]
    ax3.scatter(
        sub["playtime"], sub["rating"], color=CUALI[i % len(CUALI)],
        label=g, s=28,
    )
ax3.set_title(titulo_rel)
ax3.set_xlabel("Horas de juego promedio (h)")
ax3.set_ylabel("Rating (0 a 5)")
ax3.legend(title="Género principal")
st.pyplot(fig3)

limpio["anio"] = limpio["released"].dt.year
por_anio = limpio.dropna(subset=["anio"]).groupby("anio").size()
anio_top = int(por_anio.idxmax()) if not por_anio.empty else "—"
fig4, ax4 = plt.subplots(figsize=(6, 3.8))
ax4.bar(por_anio.index.astype(str), por_anio.values, color=CUALI[1])
ax4.set_title(f"El año {anio_top} concentró la mayor cantidad de lanzamientos")
ax4.set_xlabel("Año de lanzamiento")
ax4.set_ylabel("Juegos")
st.pyplot(fig4)

with st.expander("Ver y descargar los datos"):
    st.dataframe(df)
    st.download_button(
        "Descargar CSV",
        df.to_csv(index=False).encode("utf-8"),
        file_name=f"rawg_{genero_elegido}_{inicio}_{fin}.csv",
        mime="text/csv",
    )
