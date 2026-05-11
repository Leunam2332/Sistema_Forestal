import streamlit as st
import geopandas as gpd
import folium
from streamlit_folium import st_folium
import tempfile, zipfile, os

st.set_page_config(page_title="Sistema Forestal", layout="wide")

# =========================
# CATÁLOGO
# =========================
catalogo = {
    "Candelilla": "Euphorbia antisyphilitica",
    "Cortadillo": "Nolina cespitifera",
    "Gobernadora": "Larrea tridentata",
    "Hojasén": "Flourensia cernua",
    "Lechuguilla": "Agave lechuguilla",
    "Maguey áspero": "Agave asperrima",
    "Maguey liso": "Agave salmiana",
    "Mariola": "Parthenium incanum",
    "Nopal rastrero": "Opuntia rastrera",
    "Oregano": "Lippia graveolens",
    "Pino piñonero": "Pinus cembroides",
    "S. de grado": "Jatropha dioica",
    "Sotol": "Dasylirion cedrosanum"
}

# =========================
# SESSION
# =========================
if "estudios" not in st.session_state:
    st.session_state.estudios = {}

if "actual" not in st.session_state:
    st.session_state.actual = None

if "editando" not in st.session_state:
    st.session_state.editando = False

# =========================
# PANTALLA INICIO
# =========================
if st.session_state.actual is None:

    st.title("🌲 Sistema Forestal")

    col1, col2 = st.columns(2)

    with col1:
        st.subheader("Crear estudio")

        nombre = st.text_input("Nombre del estudio")

        especies = st.multiselect(
            "Especies",
            sorted(catalogo.keys())
        )

        superficie_total = st.number_input("Superficie total (ha)", min_value=0.0)

        archivo = st.file_uploader(
            "Cargar predio (ZIP SHP, KML, KMZ, GPKG)",
            type=["zip", "kml", "kmz", "gpkg"]
        )

    with col2:
        st.subheader("Abrir estudio")

        if st.session_state.estudios:
            sel = st.selectbox("Estudio", list(st.session_state.estudios.keys()))
            if st.button("Abrir"):
                st.session_state.actual = sel
                st.rerun()

    # =========================
    # PROCESAR SHP
    # =========================
    norte = sur = este = oeste = 0

    if archivo:

        with tempfile.TemporaryDirectory() as tmpdir:

            ruta = os.path.join(tmpdir, archivo.name)

            with open(ruta, "wb") as f:
                f.write(archivo.read())

            if archivo.name.endswith(".zip"):
                with zipfile.ZipFile(ruta, 'r') as zip_ref:
                    zip_ref.extractall(tmpdir)

                for file in os.listdir(tmpdir):
                    if file.endswith(".shp"):
                        gdf = gpd.read_file(os.path.join(tmpdir, file))
                        break
            else:
                gdf = gpd.read_file(ruta)

            gdf = gdf.to_crs(epsg=4326)

            bounds = gdf.total_bounds
            oeste, sur, este, norte = bounds

            st.markdown("### 📍 Límites del predio")

            c1, c2, c3, c4 = st.columns(4)
            c1.metric("Norte", f"{norte:.6f}")
            c2.metric("Sur", f"{sur:.6f}")
            c3.metric("Este", f"{este:.6f}")
            c4.metric("Oeste", f"{oeste:.6f}")

            centro = gdf.geometry.centroid.iloc[0]

            m = folium.Map(location=[centro.y, centro.x], zoom_start=14)

            folium.TileLayer(
                tiles="https://mt1.google.com/vt/lyrs=y&x={x}&y={y}&z={z}",
                attr="Google"
            ).add_to(m)

            folium.GeoJson(gdf).add_to(m)

            st.markdown("### 🗺️ Vista del predio")
            st_folium(m, width=600, height=300)

    # =========================
    # RODALES CAPTURA
    # =========================
    st.markdown("## 🌲 Rodales")

    n_rodales = st.number_input("Número de rodales", min_value=1)

    cols = st.columns(int(n_rodales))
    superficies_rodales = []

    for i in range(int(n_rodales)):

        with cols[i]:

            st.markdown(f"### Rodal {i+1}")

            superficie = st.number_input("Superficie", key=f"rod_{i}")
            superficies_rodales.append(superficie)

            sub = st.selectbox("Subrodales", ["No","Sí"], key=f"sub_{i}")

            if sub == "Sí":

                n = st.selectbox("Cantidad", list(range(1,11)), key=f"nsub_{i}")

                suma = 0

                for j in range(n):
                    s = st.number_input(f"Sub {j+1}", key=f"sub_{i}_{j}")
                    suma += s

                diferencia = suma - superficie

                if abs(diferencia) < 0.01:
                    st.success(f"✔ Subrodales correctos ({superficie:.2f} ha)")
                elif diferencia < 0:
                    st.warning(f"⚠️ Faltan {abs(diferencia):.2f} ha")
                else:
                    st.error(f"❌ Excedente de {diferencia:.2f} ha")

    # =========================
    # VALIDACIÓN TOTAL
    # =========================
    st.markdown("## 📊 Validación de superficie")

    suma_total = sum(superficies_rodales)

    if superficie_total > 0:

        diferencia_total = suma_total - superficie_total

        if abs(diferencia_total) < 0.01:
            st.success(f"✔ Superficie correcta ({superficie_total:.2f} ha)")
        elif diferencia_total < 0:
            st.warning(f"⚠️ Faltan {abs(diferencia_total):.2f} ha")
        else:
            st.error(f"❌ Excedente de {diferencia_total:.2f} ha")

    # =========================
    # CREAR ESTUDIO
    # =========================
    if st.button("Crear estudio"):

        if nombre == "":
            st.warning("⚠️ Ingresa un nombre")
        else:
            st.session_state.estudios[nombre] = {
                "superficie": superficie_total,
                "especies": especies,
                "rodales": [{
                    "id": i+1,
                    "superficie": superficies_rodales[i],
                    "sub": "No",
                    "subrodales": []
                } for i in range(int(n_rodales))],
                "limites": {
                    "Norte": norte,
                    "Sur": sur,
                    "Este": este,
                    "Oeste": oeste
                }
            }

            st.session_state.actual = nombre
            st.rerun()

# =========================
# PANTALLA ESTUDIO
# =========================
else:

    data = st.session_state.estudios[st.session_state.actual]

    st.title(f"🌲 {st.session_state.actual}")

    if st.button("⬅ Volver"):
        st.session_state.actual = None
        st.rerun()

    st.divider()

    # ESPECIES
    st.subheader("🌱 Especies")

    if st.session_state.editando:
        data["especies"] = st.multiselect(
            "Modificar especies",
            sorted(catalogo.keys()),
            default=data["especies"]
        )

    cols = st.columns(len(data["especies"]) if data["especies"] else 1)

    for i, esp in enumerate(data["especies"]):
        cols[i].markdown(f"**{esp}**<br><i>{catalogo[esp]}</i>", unsafe_allow_html=True)

    st.divider()

    # LIMITES
    st.subheader("📍 Límites del predio")

    col1,col2,col3,col4 = st.columns(4)

    if st.session_state.editando:
        data["limites"]["Norte"] = col1.number_input("Norte", value=data["limites"]["Norte"])
        data["limites"]["Sur"] = col2.number_input("Sur", value=data["limites"]["Sur"])
        data["limites"]["Este"] = col3.number_input("Este", value=data["limites"]["Este"])
        data["limites"]["Oeste"] = col4.number_input("Oeste", value=data["limites"]["Oeste"])
    else:
        col1.info(f"Norte: {data['limites']['Norte']}")
        col2.info(f"Sur: {data['limites']['Sur']}")
        col3.info(f"Este: {data['limites']['Este']}")
        col4.info(f"Oeste: {data['limites']['Oeste']}")

    st.divider()

    # SUPERFICIE
    colA, colB = st.columns([1,3])
    colA.markdown("### 🌍 Superficie")

    if st.session_state.editando:
        data["superficie"] = colB.number_input("", value=float(data["superficie"]))
    else:
        colB.info(f"{data['superficie']} ha")

    # RODALES
    st.subheader("🌲 Rodales")

    cols = st.columns(len(data["rodales"]))
    total = 0

    for i, r in enumerate(data["rodales"]):

        with cols[i]:

            st.markdown(f"### Rodal {r['id']}")

            if st.session_state.editando:

                r["superficie"] = st.number_input(
                    "Superficie",
                    value=float(r["superficie"]),
                    key=f"rod_edit_{i}"
                )

                r["sub"] = st.selectbox(
                    "Subrodales",
                    ["No","Sí"],
                    index=0 if r["sub"]=="No" else 1,
                    key=f"sub_edit_{i}"
                )

            else:
                st.write(f"{r['superficie']} ha")
                st.write(f"Sub: {r['sub']}")

            total += r["superficie"]

    st.divider()

    diferencia = total - data["superficie"]

    if abs(diferencia) < 0.01:
        st.success("✔ Superficie correcta")
    elif diferencia < 0:
        st.warning(f"⚠️ Faltan {abs(diferencia):.2f} ha")
    else:
        st.error(f"❌ Excedente de {diferencia:.2f} ha")

    c1,c2 = st.columns(2)

    if c1.button("✏ Modificar"):
        st.session_state.editando = True
        st.rerun()

    if c2.button("💾 Guardar"):
        st.session_state.editando = False
        st.success("Guardado")
        st.rerun()