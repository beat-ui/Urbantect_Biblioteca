import streamlit as st
import json
import os
import re
from streamlit_js_eval import streamlit_js_eval

# ==================== CONFIGURACIÓN DE PÁGINA ====================
st.set_page_config(
    page_title="Libreria Urbantect",
    layout="wide",
    initial_sidebar_state="expanded"
)


# ==================== FUNCIONES DE ARCHIVO ====================
def obtener_ruta_app():
    return os.path.dirname(os.path.abspath(__file__))

def cargar_datos():
    json_path = os.path.join(obtener_ruta_app(), "inventario_libros.json")
    if os.path.exists(json_path):
        try:
            with open(json_path, "r", encoding="utf-8") as f:
                return json.load(f)
        except Exception as e:
            st.error(f"Error al cargar: {e}")
            return []
    return []

def guardar_datos(libros):
    json_path = os.path.join(obtener_ruta_app(), "inventario_libros.json")
    try:
        with open(json_path, "w", encoding="utf-8") as f:
            json.dump(libros, f, indent=4, ensure_ascii=False)
        return True
    except Exception as e:
        st.error(f"Error al guardar: {e}")
        return False

# ==================== ORDENAMIENTO LCC ====================
def ordenar_lcc(lcc):
    if not lcc:
        return ("", 0, "", 0, 0)
    lcc = lcc.strip().upper()
    patron = r'^([A-Z]+)\s+(\d+)\s+([A-Z0-9]+)(?:\s+(\d{4}))?$'
    match = re.match(patron, lcc)
    if match:
        letras = match.group(1)
        numero_clasif = int(match.group(2))
        letras_num = match.group(3)
        anio = int(match.group(4)) if match.group(4) else 0
        match_final = re.match(r'^([A-Z]+)(\d+)$', letras_num)
        if match_final:
            letras_final = match_final.group(1)
            num_final = int(match_final.group(2))
        else:
            letras_final = letras_num
            num_final = 0
        return (letras, numero_clasif, letras_final, num_final, anio)
    return (lcc, 0, "", 0, 0)

def encontrar_posicion_por_lcc(nuevo_libro, libros):
    nueva_clave = ordenar_lcc(nuevo_libro.get("LCC", ""))
    for i, libro_existente in enumerate(libros):
        clave_existente = ordenar_lcc(libro_existente.get("LCC", ""))
        if nueva_clave < clave_existente:
            return i
    return len(libros)

# ==================== VISUALIZADOR DE ESTANTERÍA ====================
def parsear_ubicacion(texto_ubicacion):
    """
    Extrae: (seccion, estanteria, nivel_y, posicion_x)
    Soporta rangos en sección (L-N, C-G, J-K), decimales en X (ej. 36.5), Y de 0 a 5,
    y formatos como: "(30.5, 5)", "Sección L-N, Estantería 3, (36.5, 0)", "S:A E:3 X:30.5 Y:0"
    """
    if not texto_ubicacion:
        return "General", "?", None, None

    txt = str(texto_ubicacion).upper()

    # Buscar Sección (soporta simples como "A", "1" o rangos como "L-N", "C-G", "J-K")
    match_sec = re.search(r'\b(?:SECCI[OÓ]N|SEC|S)\s*[:=-]\s*([A-Z0-9]+(?:\s*-\s*[A-Z0-9]+)?)\b', txt)
    if not match_sec:
        match_sec = re.search(r'\b(?:SECCI[OÓ]N|SEC)\s+([A-Z0-9]+(?:\s*-\s*[A-Z0-9]+)?)\b', txt)
    seccion = re.sub(r'\s+', '', match_sec.group(1)) if match_sec else "General"

    # Buscar Estantería (ej. E3, EST 3, ESTANTERIA 3)
    match_est = re.search(r'\b(?:ESTANTER[IÍ]A|ESTANTE|EST|E)\s*[:=-]?\s*(\d+)\b', txt)
    estanteria = int(match_est.group(1)) if match_est else None

    # Buscar X (acepta decimales) e Y (entero 0 a 5)
    match_x = re.search(r'\b(?:POS|X)\s*[:=-]?\s*(\d+(?:\.\d+)?)', txt)
    match_y = re.search(r'\b(?:NIVEL|Y)\s*[:=-]?\s*(\d+)', txt)

    x = float(match_x.group(1)) if match_x else None
    y = int(match_y.group(1)) if match_y else None

    # Si no encontró X/Y con letra, buscar patrón de coordenadas (x, y)
    if x is None or y is None:
        match_coord = re.search(r'\(?\s*(\d+(?:\.\d+)?)\s*,\s*(\d+)\s*\)?', txt)
        if match_coord:
            x = float(match_coord.group(1))
            y = int(match_coord.group(2))

    # Si no especificaron estantería pero sí hay X, calcularla automáticamente
    if estanteria is None and x is not None and x >= 1:
        estanteria = int((x - 1) // 14) + 1

    estanteria_str = str(estanteria) if estanteria is not None else "?"
    return seccion, estanteria_str, y, x

def dibujar_estanteria_svg(seccion, estanteria, nivel_y, pos_x, titulo_libro):
    """
    Genera un SVG de estantería de 6 niveles (Y: 0 a 5) con 14 libros por nivel.
    Diseño adaptable automáticamente a modo claro y modo oscuro de Streamlit.
    """
    ancho = 760
    alto = 425
    margen_izq = 80
    margen_sup = 30
    ancho_estante = 640
    alto_nivel = 50
    num_niveles = 6       # Niveles: 0, 1, 2, 3, 4, 5
    libros_por_nivel = 14

    # Determinar el rango de X según la estantería (1-14, 15-28, 29-42, 43-56, 57-70, 71-84...)
    try:
        num_est = int(estanteria)
        x_inicio = (num_est - 1) * libros_por_nivel + 1
    except (ValueError, TypeError):
        num_est = 1
        x_inicio = 1
    x_fin = x_inicio + libros_por_nivel - 1

    # Validar Y (0 a 5, donde 0 es el nivel de abajo y 5 el de arriba)
    y_valido = nivel_y if (nivel_y is not None and 0 <= nivel_y <= 5) else None

    # Validar X dentro del rango de esa estantería (permite decimales como 36.5)
    x_en_rango = (pos_x is not None and x_inicio - 0.5 <= pos_x <= x_fin + 0.5)

    # Formatear X para mostrar sin ".0" si es entero
    x_texto = f"{pos_x:g}" if pos_x is not None else "?"

    # Colores adaptables (funcionan en modo claro y oscuro)
    svg = f'''
<div style="background: rgba(128, 128, 128, 0.08); border: 1px solid rgba(128, 128, 128, 0.30); border-radius: 12px; padding: 16px; max-width: 820px; margin: 10px 0 18px 0;">
  <div style="display: flex; justify-content: space-between; align-items: center; margin-bottom: 12px; border-bottom: 1px solid rgba(128, 128, 128, 0.25); padding-bottom: 10px; flex-wrap: wrap; gap: 8px;">
    <div>
      <span style="background: #1f77b4; color: #ffffff; padding: 4px 10px; border-radius: 6px; font-weight: 600; font-size: 13px;">SECCIÓN {seccion}</span>
      <span style="background: #2ca02c; color: #ffffff; padding: 4px 10px; border-radius: 6px; font-weight: 600; font-size: 13px; margin-left: 6px;">ESTANTERÍA #{estanteria} ({x_inicio}–{x_fin})</span>
    </div>
    <div style="font-size: 13px; color: var(--text-color, inherit);">
      <b>Coordenadas:</b> X={x_texto}, Y={nivel_y if nivel_y is not None else '?'}
    </div>
  </div>

  <svg width="100%" viewBox="0 0 {ancho} {alto}" xmlns="http://www.w3.org/2000/svg" style="display: block;">
    <!-- Marco exterior de la estantería -->
    <rect x="{margen_izq}" y="{margen_sup - 8}" width="{ancho_estante}" height="{alto_nivel * num_niveles + 16}" fill="rgba(139, 90, 43, 0.14)" stroke="#8b5a2b" stroke-width="9" rx="5"/>
'''

    ancho_espacio = ancho_estante / libros_por_nivel

    # Dibujar los 6 niveles de arriba hacia abajo: 5, 4, 3, 2, 1, 0
    for idx in range(num_niveles):
        nivel_actual = 5 - idx
        y_pos = margen_sup + (idx * alto_nivel)

        # Etiqueta del nivel (Eje Y: 0 a 5)
        color_lbl = "#ff4b4b" if nivel_actual == y_valido else "currentColor"
        peso_lbl = "bold" if nivel_actual == y_valido else "normal"
        opacidad_lbl = "1" if nivel_actual == y_valido else "0.75"
        svg += f'<text x="{margen_izq - 16}" y="{y_pos + 30}" font-size="13" font-weight="{peso_lbl}" fill="{color_lbl}" opacity="{opacidad_lbl}" text-anchor="end">Nivel {nivel_actual}</text>'

        # Repisa horizontal
        svg += f'<line x1="{margen_izq}" y1="{y_pos + alto_nivel}" x2="{margen_izq + ancho_estante}" y2="{y_pos + alto_nivel}" stroke="#8b5a2b" stroke-width="6"/>'

        # Dibujar los 14 libros de relleno de la repisa
        for col in range(libros_por_nivel):
            num_x = x_inicio + col
            x_libro = margen_izq + (col * ancho_espacio) + 4
            ancho_libro = ancho_espacio - 8

            es_entero_exacto = (
                nivel_actual == y_valido
                and x_en_rango
                and abs(pos_x - num_x) < 0.01
            )

            if es_entero_exacto:
                svg += f'''
    <rect x="{x_libro}" y="{y_pos + 6}" width="{ancho_libro}" height="{alto_nivel - 9}" fill="#ff4b4b" stroke="#990000" stroke-width="2" rx="2"/>
    <circle cx="{x_libro + ancho_libro/2}" cy="{y_pos + 24}" r="3.5" fill="#ffffff"/>
    <polygon points="{x_libro + ancho_libro/2 - 6},{y_pos - 2} {x_libro + ancho_libro/2 + 6},{y_pos - 2} {x_libro + ancho_libro/2},{y_pos + 5}" fill="#ff4b4b"/>'''
            else:
                svg += f'<rect x="{x_libro}" y="{y_pos + 12}" width="{ancho_libro}" height="{alto_nivel - 15}" fill="rgba(148, 163, 184, 0.35)" stroke="rgba(148, 163, 184, 0.65)" stroke-width="1" rx="2"/>'

        # Si X tiene decimal (ej. 36.5), dibujar marcador rojo entre los dos libros
        if nivel_actual == y_valido and x_en_rango and (pos_x % 1 != 0):
            offset = (pos_x - x_inicio) + 0.5
            x_centro = margen_izq + (offset * ancho_espacio)
            ancho_marc = ancho_espacio * 0.48
            svg += f'''
    <rect x="{x_centro - ancho_marc/2}" y="{y_pos + 5}" width="{ancho_marc}" height="{alto_nivel - 8}" fill="#ff4b4b" stroke="#990000" stroke-width="2" rx="2"/>
    <circle cx="{x_centro}" cy="{y_pos + 23}" r="3" fill="#ffffff"/>
    <polygon points="{x_centro - 6},{y_pos - 3} {x_centro + 6},{y_pos - 3} {x_centro},{y_pos + 4}" fill="#ff4b4b"/>'''

    # Etiquetas del Eje X (rango exacto de la estantería: ej. 29 al 42)
    y_numeros = margen_sup + alto_nivel * num_niveles + 30
    for col in range(libros_por_nivel):
        num_x = x_inicio + col
        x_centro = margen_izq + (col * ancho_espacio) + (ancho_espacio / 2)
        cerca = (pos_x is not None and abs(pos_x - num_x) <= 0.5)
        color_x = "#ff4b4b" if cerca else "currentColor"
        peso_x = "bold" if cerca else "normal"
        opacidad_x = "1" if cerca else "0.75"
        svg += f'<text x="{x_centro}" y="{y_numeros}" font-size="12" font-weight="{peso_x}" fill="{color_x}" opacity="{opacidad_x}" text-anchor="middle">{num_x}</text>'

    # Título del eje X separado para que no se encime con los números
    svg += f'<text x="{margen_izq + ancho_estante/2}" y="{y_numeros + 28}" font-size="13" font-weight="bold" fill="currentColor" opacity="0.85" text-anchor="middle">Posición en Estantería #{estanteria} (Eje X: {x_inicio}–{x_fin})</text>'
    svg += '</svg>'

    # Pie informativo
    if y_valido is not None and x_en_rango:
        svg += f'<div style="margin-top: 10px; font-size: 13px; color: var(--text-color, inherit);">📍 <b>Ubicación visual:</b> {titulo_libro} está en el marcador rojo (<b>Nivel Y={y_valido}, Posición X={x_texto}</b> en la Estantería #{estanteria}).</div>'
    else:
        svg += '<div style="margin-top: 10px; font-size: 12px; color: #f59e0b;">⚠️ Coordenadas fuera de rango o no detectadas. Niveles válidos: <b>Y de 0 a 5</b>. Ejemplo: <code>(30.5, 5)</code> o <code>S:L-N E:3 X:30.5 Y:0</code></div>'

    svg += '</div>'
    return svg

# ==================== ESTADO DE LA SESIÓN ====================
if "libros" not in st.session_state:
    st.session_state.libros = cargar_datos()

if "modo" not in st.session_state:
    st.session_state.modo = "Consultar"

if "libro_en_edicion" not in st.session_state:
    st.session_state.libro_en_edicion = None

if "mensaje_exito" not in st.session_state:
    st.session_state.mensaje_exito = None

if "libro_seleccionado_id" not in st.session_state:
    st.session_state.libro_seleccionado_id = None

# ==================== ENCABEZADO ====================
st.title("INVENTARIO DE LA BIBLIOTECA")

col_a, col_b = st.columns([3, 1])
with col_a:
    st.caption(f"Total de libros en inventario: **{len(st.session_state.libros)}**")
with col_b:
    modo_actual = st.session_state.modo
    color = "🔵" if modo_actual == "Consultar" else "🟢"
    st.markdown(f"### {color} MODO {modo_actual.upper()}")

if st.session_state.mensaje_exito:
    st.success(st.session_state.mensaje_exito)
    st.session_state.mensaje_exito = None

# ==================== BARRA LATERAL ====================
with st.sidebar:
    st.header("Panel de Control")

    nuevo_modo = st.radio(
        "Modo de operación:",
        ("Consultar", "Modificar"),
        index=0 if st.session_state.modo == "Consultar" else 1
    )

    if nuevo_modo != st.session_state.modo:
        st.session_state.modo = nuevo_modo
        st.session_state.libro_en_edicion = None
        st.rerun()

    st.divider()

    if st.session_state.modo == "Modificar":
        st.subheader("Registrar Nuevo Libro")

        with st.form("form_registro", clear_on_submit=True):
            titulo = st.text_input("Título *")
            autor = st.text_input("Autor *")
            lcc = st.text_input("LCC *")
            isbn = st.text_input("ISBN")
            materia = st.text_input("Materia")
            anio = st.text_input("Año")
            editorial = st.text_input("Editorial")
            ubicacion = st.text_input("Ubicación", placeholder="Ej: S:L-N E:3 X:30.5 Y:0")

            submitted = st.form_submit_button("Registrar Libro")

            if submitted:
                if not titulo or not autor or not lcc:
                    st.error("Título, Autor y LCC son obligatorios.")
                else:
                    nuevo_libro = {
                        "Titulo": titulo,
                        "Autor": autor,
                        "ISBN": isbn,
                        "Materia": materia,
                        "Año": anio,
                        "Editorial": editorial,
                        "LCC": lcc,
                        "Ubicacion": ubicacion,
                        "id": len(st.session_state.libros) + 1
                    }
                    pos = encontrar_posicion_por_lcc(nuevo_libro, st.session_state.libros)
                    st.session_state.libros.insert(pos, nuevo_libro)

                    for i, l in enumerate(st.session_state.libros, 1):
                        l["id"] = i

                    if guardar_datos(st.session_state.libros):
                        st.session_state.mensaje_exito = f"Libro '{titulo}' registrado correctamente."
                        st.rerun()

# ==================== BÚSQUEDA ====================
st.subheader("Búsqueda de Libros")

col1, col2, col3 = st.columns([1, 3, 1])
with col1:
    criterio = st.selectbox(
        "Buscar por:",
        ["Titulo", "Autor", "ISBN", "Materia", "Editorial", "Año", "LCC", "Ubicacion"]
    )
with col2:
    termino = st.text_input("Término de búsqueda", placeholder="Escribe aquí...")
with col3:
    st.write("")
    st.write("")
    if st.button("Mostrar Todos", use_container_width=True):
        termino = ""

termino_global = st.text_input("Búsqueda global (en todos los campos)", placeholder="Escribe aquí...")

# ==================== FILTRADO ====================
libros_filtrados = st.session_state.libros

if termino:
    libros_filtrados = [
        libro for libro in libros_filtrados
        if termino.lower() in str(libro.get(criterio, "")).lower()
    ]

if termino_global:
    resultados = []
    for libro in libros_filtrados:
        for k, v in libro.items():
            if k != "id" and termino_global.lower() in str(v).lower():
                resultados.append(libro)
                break
    libros_filtrados = resultados

# ==================== TABLA ====================
st.subheader(f"Libros Registrados ({len(libros_filtrados)} encontrados)")
st.caption("Haz clic en una fila de la tabla para seleccionar un libro.")

if libros_filtrados:
    datos_tabla = []
    for i, libro in enumerate(libros_filtrados, 1):
        datos_tabla.append({
            "No.": i,
            "LCC": libro.get("LCC", ""),
            "Titulo": libro.get("Titulo", ""),
            "Autor": libro.get("Autor", ""),
            "ISBN": libro.get("ISBN", ""),
            "Materia": libro.get("Materia", ""),
            "Año": libro.get("Año", ""),
            "Editorial": libro.get("Editorial", ""),
            "Ubicacion": libro.get("Ubicacion", ""),
        })

    altura_pantalla = streamlit_js_eval(js_expressions='window.innerHeight', key='altura_ventana')

    if altura_pantalla:
        altura_dataframe = int(altura_pantalla) - 450
        if altura_dataframe < 300:
            altura_dataframe = 300
    else:
        altura_dataframe = 600

    # Tabla con selección por clic
    evento = st.dataframe(
        datos_tabla,
        use_container_width=True,
        hide_index=True,
        height=altura_dataframe,
        on_select="rerun",
        selection_mode="single-row",
        key="tabla_libros",
        column_config={
            "No.": st.column_config.NumberColumn("No.", width="small"),
            "LCC": st.column_config.TextColumn("LCC", width="small"),
            "Titulo": st.column_config.TextColumn("Título", width="large"),
            "Autor": st.column_config.TextColumn("Autor", width="medium"),
            "ISBN": st.column_config.TextColumn("ISBN", width="small"),
            "Materia": st.column_config.TextColumn("Materia", width="medium"),
            "Año": st.column_config.TextColumn("Año", width="small"),
            "Editorial": st.column_config.TextColumn("Editorial", width="medium"),
            "Ubicacion": st.column_config.TextColumn("Ubicación", width="small"),
        }
    )

    # Detectar si el usuario hizo clic en alguna fila
    filas_seleccionadas = evento.selection.rows
    if filas_seleccionadas:
        idx_fila = filas_seleccionadas[0]
        libro_sel = libros_filtrados[idx_fila]
        st.session_state.libro_seleccionado_id = libro_sel.get("id")
        st.success(f"Libro seleccionado: **{libro_sel.get('Titulo', '')}**")
else:
    st.warning("No se encontraron libros.")

# ==================== ACCIONES SOBRE LIBRO SELECCIONADO ====================
libro_sel = None
if st.session_state.libro_seleccionado_id is not None:
    for l in st.session_state.libros:
        if l.get("id") == st.session_state.libro_seleccionado_id:
            libro_sel = l
            break

if libro_sel:
    st.divider()
    st.subheader("Acciones sobre el libro seleccionado")
    st.info(f"Seleccionado: **{libro_sel.get('Titulo', '')}** — {libro_sel.get('Autor', '')}")

    # --- DEMOSTRACIÓN GRÁFICA (ADAPTABLE A MODO CLARO Y OSCURO) ---
    st.markdown("##### Mapa de ubicación en estantería")
    texto_ubi = libro_sel.get("Ubicacion", "")
    sec, est, y_lvl, x_pos = parsear_ubicacion(texto_ubi)

    svg_html = dibujar_estanteria_svg(
        seccion=sec,
        estanteria=est,
        nivel_y=y_lvl,
        pos_x=x_pos,
        titulo_libro=libro_sel.get("Titulo", "")
    )
    st.markdown(svg_html, unsafe_allow_html=True)
    # --------------------------------------------------------------

    if st.session_state.modo == "Consultar":
        col1, col2 = st.columns([1, 1])
        with col1:
            if st.button("Editar este libro", use_container_width=True):
                st.session_state.libro_en_edicion = libro_sel
                st.session_state.modo = "Modificar"
                st.rerun()

    elif st.session_state.modo == "Modificar":
        col1, col2, col3 = st.columns([1, 1, 1])
        with col1:
            if st.button("Editar", use_container_width=True):
                st.session_state.libro_en_edicion = libro_sel
                st.rerun()
        with col2:
            if st.button("Eliminar", use_container_width=True):
                id_libro = libro_sel.get("id")
                st.session_state.libros = [
                    l for l in st.session_state.libros if l.get("id") != id_libro
                ]
                for i, l in enumerate(st.session_state.libros, 1):
                    l["id"] = i
                if guardar_datos(st.session_state.libros):
                    st.session_state.mensaje_exito = f"Libro '{libro_sel.get('Titulo', '')}' eliminado."
                    st.session_state.libro_en_edicion = None
                    st.session_state.libro_seleccionado_id = None
                    st.rerun()

        st.markdown("##### Ordenamiento manual")
        st.caption("Mueve este libro dentro de la lista. Solo funciona cuando ves TODOS los libros (sin filtros).")

        hay_filtros = bool(termino) or bool(termino_global)

        col_u, col_d, col_t, col_b = st.columns(4)

        with col_u:
            if st.button("Subir", use_container_width=True, disabled=hay_filtros):
                idx_real = st.session_state.libros.index(libro_sel)
                if idx_real > 0:
                    st.session_state.libros.pop(idx_real)
                    st.session_state.libros.insert(idx_real - 1, libro_sel)
                    for i, l in enumerate(st.session_state.libros, 1):
                        l["id"] = i
                    if guardar_datos(st.session_state.libros):
                        st.rerun()
                else:
                    st.warning("Ya está en la primera posición.")

        with col_d:
            if st.button("Bajar", use_container_width=True, disabled=hay_filtros):
                idx_real = st.session_state.libros.index(libro_sel)
                if idx_real < len(st.session_state.libros) - 1:
                    st.session_state.libros.pop(idx_real)
                    st.session_state.libros.insert(idx_real + 1, libro_sel)
                    for i, l in enumerate(st.session_state.libros, 1):
                        l["id"] = i
                    if guardar_datos(st.session_state.libros):
                        st.rerun()
                else:
                    st.warning("Ya está en la última posición.")

        with col_t:
            if st.button("Al principio", use_container_width=True, disabled=hay_filtros):
                idx_real = st.session_state.libros.index(libro_sel)
                if idx_real > 0:
                    st.session_state.libros.pop(idx_real)
                    st.session_state.libros.insert(0, libro_sel)
                    for i, l in enumerate(st.session_state.libros, 1):
                        l["id"] = i
                    if guardar_datos(st.session_state.libros):
                        st.rerun()
                else:
                    st.warning("Ya está en la primera posición.")

        with col_b:
            if st.button("Al final", use_container_width=True, disabled=hay_filtros):
                idx_real = st.session_state.libros.index(libro_sel)
                if idx_real < len(st.session_state.libros) - 1:
                    st.session_state.libros.pop(idx_real)
                    st.session_state.libros.append(libro_sel)
                    for i, l in enumerate(st.session_state.libros, 1):
                        l["id"] = i
                    if guardar_datos(st.session_state.libros):
                        st.rerun()
                else:
                    st.warning("Ya está en la última posición.")

        if hay_filtros:
            st.info("Para usar el ordenamiento manual, primero quita los filtros de búsqueda (deja los campos vacíos y presiona 'Mostrar Todos').")

# ==================== FORMULARIO DE EDICIÓN ====================
if st.session_state.libro_en_edicion:
    st.divider()
    st.subheader("Editando libro")

    libro = st.session_state.libro_en_edicion

    with st.form("form_edicion"):
        titulo = st.text_input("Título *", value=libro.get("Titulo", ""))
        autor = st.text_input("Autor *", value=libro.get("Autor", ""))
        lcc = st.text_input("LCC *", value=libro.get("LCC", ""))
        isbn = st.text_input("ISBN", value=libro.get("ISBN", ""))
        materia = st.text_input("Materia", value=libro.get("Materia", ""))
        anio = st.text_input("Año", value=libro.get("Año", ""))
        editorial = st.text_input("Editorial", value=libro.get("Editorial", ""))
        ubicacion = st.text_input("Ubicación", value=libro.get("Ubicacion", ""))

        col_save, col_cancel = st.columns(2)
        with col_save:
            guardar = st.form_submit_button("Guardar cambios", use_container_width=True)
        with col_cancel:
            cancelar = st.form_submit_button("Cancelar", use_container_width=True)

        if guardar:
            if not titulo or not autor or not lcc:
                st.error("Título, Autor y LCC son obligatorios.")
            else:
                libro_actualizado = {
                    "Titulo": titulo,
                    "Autor": autor,
                    "ISBN": isbn,
                    "Materia": materia,
                    "Año": anio,
                    "Editorial": editorial,
                    "LCC": lcc,
                    "Ubicacion": ubicacion,
                    "id": libro.get("id")
                }

                # Solo reordenar si el LCC cambió. Si no, mantiene la posición.
                lcc_cambio = libro_actualizado["LCC"] != libro.get("LCC", "")

                idx = st.session_state.libros.index(libro)
                st.session_state.libros.pop(idx)

                if lcc_cambio:
                    nueva_pos = encontrar_posicion_por_lcc(libro_actualizado, st.session_state.libros)
                    st.session_state.libros.insert(nueva_pos, libro_actualizado)
                else:
                    st.session_state.libros.insert(idx, libro_actualizado)

                for i, l in enumerate(st.session_state.libros, 1):
                    l["id"] = i

                if guardar_datos(st.session_state.libros):
                    st.session_state.mensaje_exito = f"Libro '{titulo}' actualizado correctamente."
                    st.session_state.libro_en_edicion = None
                    st.rerun()

        if cancelar:
            st.session_state.libro_en_edicion = None
            st.rerun()

# ==================== EXPORTAR ====================
st.divider()
if st.button("Exportar/Guardar JSON"):
    if guardar_datos(st.session_state.libros):
        st.session_state.mensaje_exito = f"Datos guardados. Total: {len(st.session_state.libros)} libros."
        st.rerun()