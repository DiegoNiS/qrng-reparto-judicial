"""Interfaz del sistema de sorteo cuantico verificable.

Ejecutar en la Mac (con el entorno activado):   streamlit run app.py
Usa la cuenta de IBM Quantum guardada en esta computadora. No se despliega.
"""
import json, os
from datetime import datetime

import pandas as pd
import streamlit as st

import sistema
from qrng_demo import N_QUBITS, von_neumann
from sistema import FUENTES, JUZGADOS, ModuloSorteo

BASE = os.path.dirname(os.path.abspath(__file__))
st.set_page_config(page_title="Sorteo cuántico verificable de expedientes", page_icon="⚛️", layout="wide")


def mod():
    return ModuloSorteo()


def leer_resumen():
    ruta = os.path.join(BASE, "resultados", "resumen.json")
    return json.load(open(ruta)) if os.path.exists(ruta) else {}


def tabla_shots(brutos, max_shots=8):
    filas = [brutos[i:i + N_QUBITS] for i in range(0, min(len(brutos), max_shots * N_QUBITS), N_QUBITS)]
    return pd.DataFrame(filas, columns=[f"q{N_QUBITS - 1 - j}" for j in range(N_QUBITS)],
                        index=[f"shot {i}" for i in range(len(filas))])


def trios_markdown(usados):
    partes = usados.split("-")
    txt = [f"~~`{t}` = {int(t, 2)}~~ (descartado)" for t in partes[:-1]]
    txt.append(f"**`{partes[-1]}` = {int(partes[-1], 2)}** ✅")
    return " → ".join(txt)


m = mod()

# ------------------------------------------------------------------ barra lateral
with st.sidebar:
    st.header("⚙️ Configuración")
    usuario = st.selectbox("Usuario que opera", ["mesa_partes_1", "mesa_partes_2", "administrador_modulo"])
    fuente = st.radio("Fuente de bits cuánticos", list(FUENTES), format_func=FUENTES.get, index=0)
    timeout = st.slider("Espera máxima de IBM (segundos)", 30, 600, 120, step=30,
                        help="Si IBM no responde en este tiempo, se usa el respaldo clásico seguro (CSPRNG).")
    if fuente == "ibm_vivo":
        st.info("Usa la cuenta de IBM Quantum guardada en esta Mac. Puede haber cola de espera.")
    st.divider()
    cab = m.reg.cabeza()
    st.caption(f"Registro: {cab['entradas']} entradas")
    st.caption(f"Hash de cierre: `{cab['hash_cierre'][:16]}…`")
    if st.button("🔄 Reiniciar demo", help="Guarda el registro actual como respaldo y empieza uno nuevo"):
        sello_t = datetime.now().strftime("%Y%m%d_%H%M%S")
        for nombre in ["registro.jsonl", "puntero_ibm_guardados.json", "cierres.jsonl"]:
            ruta = os.path.join(sistema.ESTADO, nombre)
            if os.path.exists(ruta):
                os.replace(ruta, os.path.join(sistema.ESTADO, f"respaldo_{sello_t}_{nombre}"))
        st.rerun()

st.title("⚛️ Sorteo cuántico y verificable de expedientes judiciales")
st.caption("Trabajo Final TAIS 2026B · Generación cuántica de números aleatorios para aplicaciones de software")

t1, t2, t3, t4, t5 = st.tabs(["1. El problema", "2. La parte cuántica", "3. Sorteo",
                              "4. Juzgados y prevención", "5. Registro y verificación"])

# ------------------------------------------------------------------ 1. problema
with t1:
    st.subheader("El reparto aleatorio de demandas fue manipulado desde dentro")
    st.markdown("""
En el Poder Judicial, cada demanda se asigna **al azar** entre los juzgados de igual competencia para que nadie elija a su juez.
Las resoluciones disciplinarias documentan tres formas de burlar ese sorteo:
""")
    st.dataframe(pd.DataFrame([
        ["Inv. Def. 7153-2014-LIMA", "Apagar 4 de 5 juzgados unos segundos, ingresar la demanda y volver a encenderlos",
         "75 manipulaciones y 83 expedientes (2012–2014)", "Destitución (2019)"],
        ["Inv. Def. 2013-2019-Cañete", "Usar «prevención» para saltarse el sorteo y reasignar el caso",
         "Expediente de 2017", "Destitución (publicada en 2024)"],
        ["Inv. Def. 8927-2022-Lima", "«Prevención» falsa y uso del usuario de otra servidora",
         "15 + 14 expedientes (2021–2022)", "Destitución (publicada en 2025)"],
    ], columns=["Caso", "Qué hicieron", "Magnitud", "Sanción"]), hide_index=True, width="stretch")
    st.markdown("""
**En todos los casos la manipulación se descubrió meses o años después**, revisando registros del sistema.

**Lo que propone este sistema:**
1. 🔒 **Sella** la lista de juzgados y los datos del expediente **antes** del sorteo.
2. ⚛️ Pide los bits a una **computadora cuántica de IBM**: el resultado no se puede predecir ni recalcular.
3. 📜 Guarda todo en un **registro encadenado**: borrar o cambiar una entrada se detecta.
4. 🚨 Detecta en el momento el patrón **apagar–sortear–encender** y la **prevención falsa**.
5. ✅ Cualquier tercero puede **verificar** cada sorteo.
""")

# ------------------------------------------------------------------ 2. parte cuantica
with t2:
    st.subheader("De un qubit a un bit verdaderamente aleatorio")
    c1, c2 = st.columns([1, 1])
    with c1:
        fig = os.path.join(BASE, "figuras", "fig3_circuito.png")
        if os.path.exists(fig):
            st.image(fig, caption="8 qubits, cada uno con puerta Hadamard y medición", width="stretch")
    with c2:
        st.markdown("""
**1. Superposición.** Cada qubit empieza en |0⟩. La puerta de Hadamard lo deja en""")
        st.latex(r"H|0\rangle = \tfrac{1}{\sqrt{2}}\left(|0\rangle + |1\rangle\right)")
        st.markdown("""
**2. Medición.** Al medir, el qubit da 0 o 1 con probabilidad 1/2 cada uno (regla de Born).
El resultado no sale de una fórmula ni de una semilla: es una propiedad del sistema cuántico.

**3. Un *shot*** es una ejecución del circuito: entrega 8 bits, uno por qubit.

**4. Von Neumann por qubit.** El hardware real tiene un pequeño sesgo por qubit. Se toma el **mismo qubit en dos shots
seguidos**: `01 → 0`, `10 → 1`, y `00` / `11` se descartan. Así el sesgo desaparece.
""")
    st.divider()
    st.markdown("#### Pruébalo")
    a, b = st.columns(2)
    if a.button("🎲 Medir 8 shots en el simulador"):
        brutos, _ = sistema.bits_simulador(8)
        st.session_state["demo_bits"] = (brutos, "Simulador cuántico de Qiskit")
    if b.button("🖥️ Ver 8 shots reales de ibm_kingston"):
        ruta = sistema.BITS_IBM_GUARDADOS
        if os.path.exists(ruta):
            with open(ruta) as f:
                brutos = [int(l) for l in f.readlines()[1:1 + 8 * N_QUBITS]]
            st.session_state["demo_bits"] = (brutos, "Hardware IBM ibm_kingston (Job dch8rs2sm80s73dtdbv0)")
        else:
            st.warning("No hay bits de IBM guardados.")
    if "demo_bits" in st.session_state:
        brutos, origen = st.session_state["demo_bits"]
        st.caption(origen)
        x, y = st.columns(2)
        x.markdown("**Bits medidos** (fila = shot, columna = qubit)")
        x.dataframe(tabla_shots(brutos), width="stretch")
        filas = []
        for t in range(0, 8, 2):
            for j in range(N_QUBITS):
                p = f"{brutos[t * N_QUBITS + j]}{brutos[(t + 1) * N_QUBITS + j]}"
                filas.append([f"shots {t}-{t + 1}", f"q{N_QUBITS - 1 - j}", p,
                              "0" if p == "01" else "1" if p == "10" else "descartado"])
        y.markdown("**Von Neumann** (mismo qubit, shots seguidos)")
        y.dataframe(pd.DataFrame(filas, columns=["Par", "Qubit", "Bits", "Resultado"]),
                    hide_index=True, width="stretch", height=300)
        st.success(f"Bits limpios: {''.join(map(str, von_neumann(brutos)))}")

    R = leer_resumen()
    if "hardware_ibm" in R:
        st.divider()
        st.markdown("#### Lo que mostró el hardware real")
        hw = R["hardware_ibm"]
        g1, g2 = st.columns([1, 1])
        sesgo = pd.DataFrame({"% de unos": hw["unos_por_qubit_pct"]}).sort_index()
        g1.bar_chart(sesgo, y="% de unos", height=260)
        g1.caption("Porcentaje de unos por qubit en ibm_kingston (ideal: 50 %). El qubit 4 dio 48.06 %.")
        filas = []
        for k in ["simulador_aer", "simulador_ruido", "hardware_ibm", "prng_python"]:
            if k in R:
                r = R[k]
                filas.append([r["nombre"], f"{r['unos_limpios_pct']:.2f}", f"{r['p_freq']:.3f}",
                              f"{r['p_blq']:.3f}", f"{r['p_run']:.3f}", f"{r['p_chi2']:.3f}"])
        g2.dataframe(pd.DataFrame(filas, columns=["Fuente", "% unos", "Frecuencia p", "Bloques p",
                                                  "Rachas p", "Reparto p"]),
                     hide_index=True, width="stretch")
        g2.caption("Resultados del experimento (500 expedientes, pruebas NIST SP 800-22). Todos p ≥ 0.01.")

# ------------------------------------------------------------------ 3. sorteo
with t3:
    st.subheader("Sortear un expediente")
    activos = m.activos()
    if len(activos) < len(JUZGADOS):
        st.warning(f"⚠️ Solo hay {len(activos)} de {len(JUZGADOS)} juzgados activos: {', '.join(activos)}")
    n_sig = sum(e["tipo"] in ("sorteo", "prevencion") for e in m.reg.entradas) + 1
    c1, c2 = st.columns([2, 1])
    exp = c1.text_input("N.º de expediente", value=f"EXP-2026-{n_sig:04d}")
    materia = c2.selectbox("Materia", ["civil", "laboral", "familia"])
    st.caption(f"Fuente: **{FUENTES[fuente]}** · Operador: **{usuario}**")
    if st.button("⚛️ Sortear", type="primary"):
        with st.status("Sorteando…", expanded=True) as caja:
            def paso(etapa, d):
                if etapa == "sello":
                    st.write(f"🔒 **1. Sello guardado** (entrada {d['n']}): `{d['hash_sello'][:32]}…`")
                    st.caption(f"Datos sellados: {d['datos_sellados']}")
                elif etapa == "ibm_enviado":
                    st.write(f"📡 **2. Circuito enviado a IBM Quantum** · procesador `{d['backend']}` · Job `{d['job_id']}`")
                elif etapa == "ibm_estado":
                    st.write(f"⏳ Estado en IBM: **{d}**")
                elif etapa == "bits":
                    meta = d["meta"]
                    if d["aviso"]:
                        st.warning(d["aviso"])
                    st.write(f"⚛️ **3. Bits recibidos:** {len(d['brutos'])} · fuente `{meta['fuente']}` · "
                             f"backend `{meta.get('backend', '-')}` · job `{meta.get('job_id', '-')}`")
                    st.dataframe(tabla_shots(d["brutos"], 4), width="stretch")
            try:
                e = m.sortear(exp, materia, usuario, fuente, timeout, paso)
                limp = von_neumann([int(b) for b in e["bits_brutos"]])
                st.write(f"🧹 **4. Von Neumann por qubit:** {len(limp)} bits limpios")
                st.write(f"🎯 **5. Muestreo por rechazo:** {trios_markdown(e['bits_usados'])}")
                caja.update(label=f"Listo: {e['expediente']} → {e['juzgado']}", state="complete", expanded=True)
                st.session_state["ultimo"] = e
            except ValueError as ex:
                caja.update(label="Sorteo rechazado", state="error")
                st.error(str(ex))
    if "ultimo" in st.session_state:
        e = st.session_state["ultimo"]
        st.success(f"### {e['expediente']} → {e['juzgado']}: {JUZGADOS[e['juzgado']]}")
        if e["fuente"] == "ibm_vivo":
            st.caption(f"Puedes comprobar el Job `{e['job_id']}` en quantum.cloud.ibm.com → Workloads.")

# ------------------------------------------------------------------ 4. juzgados y prevencion
with t4:
    st.subheader("Juzgados activos")
    activos = m.activos()
    st.dataframe(pd.DataFrame([[j, n, "🟢 activo" if j in activos else "🔴 inactivo"] for j, n in JUZGADOS.items()],
                              columns=["Código", "Juzgado", "Estado"]), hide_index=True, width="stretch")
    c1, c2, c3 = st.columns([1, 2, 1])
    jz = c1.selectbox("Juzgado", list(JUZGADOS))
    motivo = c2.text_input("Motivo del cambio", placeholder="Ej.: vacaciones del juez")
    c3.write(""); c3.write("")
    if c3.button("Activar / desactivar"):
        try:
            m.cambiar_juzgado(jz, jz not in activos, usuario, motivo)
            st.rerun()
        except ValueError as ex:
            st.error(str(ex))
    st.caption("Cada cambio queda en el registro con usuario y hora (RF6).")

    st.markdown("#### 🎭 Simular la trampa del caso La Victoria")
    st.caption("Apaga J2–J5, sortea un expediente y vuelve a encender los juzgados en segundos, como en la "
               "Investigación Definitiva 7153-2014-LIMA.")
    if st.button("Ejecutar la trampa"):
        try:
            apagados = [j for j in JUZGADOS if j != "J1" and j in m.activos()]
            for j in apagados:
                m.cambiar_juzgado(j, False, usuario, "ajuste de turno")
            n = sum(x["tipo"] in ("sorteo", "prevencion") for x in m.reg.entradas) + 1
            e = m.sortear(f"EXP-2026-{n:04d}", "civil", usuario, fuente, timeout)
            for j in apagados:
                m.cambiar_juzgado(j, True, usuario, "fin de ajuste")
            st.error(f"El expediente {e['expediente']} cayó en {e['juzgado']}… pero el sistema lo detectó:")
            for a in m.alertas()[-(len(apagados) + 1):]:
                st.warning(f"🚨 **{a['regla']}** — {a['detalle']}")
        except ValueError as ex:
            st.error(str(ex))

    st.divider()
    st.subheader("Prevención (RF7)")
    st.caption("Solo se permite si el expediente vinculado existe y está en el mismo juzgado, con justificación escrita.")
    with st.form("prev"):
        p1, p2, p3 = st.columns(3)
        pexp = p1.text_input("Expediente nuevo", value=f"EXP-2026-{n_sig:04d}")
        pjz = p2.selectbox("Juzgado solicitado", list(JUZGADOS))
        pvin = p3.text_input("Expediente vinculado", placeholder="EXP-2026-0001")
        pjus = st.text_area("Justificación", placeholder="Ej.: demanda conexa con el expediente vinculado, mismas partes")
        if st.form_submit_button("Registrar prevención"):
            try:
                e = m.registrar_prevencion(pexp, "civil", pjz, pvin, pjus, usuario)
                st.success(f"Prevención registrada: {e['expediente']} → {e['juzgado']}")
            except ValueError as ex:
                st.error(f"Rechazada y registrada como intento: {ex}")

# ------------------------------------------------------------------ 5. registro y verificacion
with t5:
    st.subheader("Registro encadenado")
    ok, rota = m.reg.verificar_cadena()
    (st.success if ok else st.error)("✅ Registro íntegro" if ok else f"❌ Cadena rota en la entrada {rota}")
    if m.reg.entradas:
        df = pd.DataFrame([{"n": e["n"], "tipo": e["tipo"], "fecha y hora": e["fecha_hora"],
                            "expediente": e.get("expediente", e.get("juzgado", "") if e["tipo"] == "cambio_juzgado" else ""),
                            "juzgado": e.get("juzgado", ""), "usuario": e.get("usuario", ""),
                            "fuente / job": f"{e.get('fuente', '')} {e.get('job_id', '')}".strip(),
                            "detalle": e.get("motivo", e.get("detalle", "")),
                            "hash": e["hash_entrada"][:12] + "…"} for e in m.reg.entradas])
        st.dataframe(df, hide_index=True, width="stretch", height=280)
        st.download_button("⬇️ Descargar registro (JSONL)", open(m.reg.ruta, "rb").read(), "registro.jsonl")

    cierres_ruta = os.path.join(sistema.ESTADO, "cierres.jsonl")
    c1, c2 = st.columns(2)
    if c1.button("📌 Publicar hash de cierre"):
        with open(cierres_ruta, "a") as f:
            f.write(json.dumps({**m.reg.cabeza(), "publicado": datetime.now().isoformat(sep=" ", timespec="seconds")}) + "\n")
    if os.path.exists(cierres_ruta):
        ult = [json.loads(l) for l in open(cierres_ruta) if l.strip()][-1]
        okc = m.reg.verificar_contra_cierre(ult)
        c2.write(("✅" if okc else "❌") + f" Último cierre publicado ({ult['publicado']}): "
                 f"{ult['entradas']} entradas, `{ult['hash_cierre'][:12]}…`")

    alertas = m.alertas()
    st.markdown(f"#### 🚨 Alertas ({len(alertas)})")
    for a in alertas:
        st.warning(f"**{a['regla']}** ({a['fecha_hora']}) — {a['detalle']}")
    rech = [e for e in m.reg.entradas if e["tipo"] == "intento_rechazado"]
    if rech:
        st.markdown(f"#### ⛔ Intentos rechazados ({len(rech)})")
        for e in rech:
            st.info(f"{e['fecha_hora']} · {e['usuario']} · {e['accion']} {e['expediente']}: {e['motivo']}")

    st.divider()
    st.subheader("Verificar un sorteo (lo puede hacer cualquier tercero)")
    sorteos = [e for e in m.reg.entradas if e["tipo"] == "sorteo"]
    if sorteos:
        sel = st.selectbox("Sorteo", sorteos, format_func=lambda e: f"#{e['n']} · {e['expediente']} → {e['juzgado']} ({e['fuente']})")
        alterar = st.checkbox("Simular que alguien alteró este sorteo en el registro (cambia el juzgado en una copia)")
        ent = m.reg.entradas
        if alterar:
            ent = json.loads(json.dumps(m.reg.entradas))
            x = ent[sel["n"] - 1]
            x["juzgado"] = next(j for j in JUZGADOS if j != x["juzgado"])
            st.caption(f"Copia alterada: {x['expediente']} ahora dice {x['juzgado']}. El archivo real no se modifica.")
        for nombre, okv, det in m.verificar_sorteo(sel["n"], ent):
            icono = "✅" if okv else ("⚠️" if nombre.startswith("Participaron") else "❌")
            st.write(f"{icono} **{nombre}** — {det}")
        if st.button("Intentar volver a sortear este expediente"):
            try:
                m.sortear(sel["expediente"], sel["materia"], usuario, fuente, timeout)
            except ValueError as ex:
                st.error(f"⛔ {ex} (quedó registrado como intento)")
    else:
        st.caption("Todavía no hay sorteos.")
