"""Interfaz web del sistema de sorteo cuantico verificable.

Ejecutar en la Mac (con el entorno activado):   python3 app.py
Se abre en el navegador: http://localhost:8501
Usa la cuenta de IBM Quantum guardada en esta computadora. No se despliega.
Solo usa la biblioteca estandar de Python + sistema.py (sin Streamlit).
"""
import json, os, sys, threading, uuid, webbrowser
from datetime import datetime
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlparse

import sistema
from qrng_demo import N_QUBITS, von_neumann
from sistema import FUENTES, JUZGADOS, ModuloSorteo

BASE = os.path.dirname(os.path.abspath(__file__))
WEB = os.path.join(BASE, "web")
PUERTO = int(os.environ.get("PUERTO", "8501"))
USUARIOS = ["mesa_partes_1", "mesa_partes_2", "administrador_modulo"]
CANDADO = threading.Lock()
TAREAS = {}


def mod():
    return ModuloSorteo()


def cierres_ruta():
    return os.path.join(sistema.ESTADO, "cierres.jsonl")


def siguiente_exp(m):
    n = sum(e["tipo"] in ("sorteo", "prevencion") for e in m.reg.entradas) + 1
    return f"EXP-2026-{n:04d}"


def detalle_sorteo(e):
    brutos = [int(b) for b in e["bits_brutos"]]
    limpios = von_neumann(brutos)
    trios = e["bits_usados"].split("-")
    lista = None
    for x in mod().reg.entradas:
        if x["n"] == e["sello_n"]:
            lista, hash_sello = x["lista_sellada"], x["hash_sello"]
    return {
        "n": e["n"], "expediente": e["expediente"], "juzgado": e["juzgado"], "nombre": JUZGADOS[e["juzgado"]],
        "fuente": e["fuente"], "job_id": e["job_id"], "backend": e["backend"], "aviso": e.get("aviso"),
        "fecha_hora": e["fecha_hora"], "usuario": e["usuario"], "hash_sello": hash_sello, "lista": lista,
        "brutos": len(brutos), "limpios": len(limpios),
        "shots": [brutos[i:i + N_QUBITS] for i in range(0, 4 * N_QUBITS, N_QUBITS)],
        "trios": [{"bits": t, "valor": int(t, 2), "descartado": k < len(trios) - 1} for k, t in enumerate(trios)],
    }


def estado():
    m = mod()
    activos = m.activos()
    conteo = {j: 0 for j in JUZGADOS}
    ultimos = []
    for e in m.reg.entradas:
        if e["tipo"] in ("sorteo", "prevencion"):
            conteo[e["juzgado"]] += 1
            ultimos.append({"n": e["n"], "expediente": e["expediente"], "juzgado": e["juzgado"],
                            "tipo": e["tipo"], "fuente": e.get("fuente", "prevencion"),
                            "hora": e["fecha_hora"][11:19]})
    ok, rota = m.reg.verificar_cadena()
    cierre = None
    if os.path.exists(cierres_ruta()):
        lineas = [json.loads(l) for l in open(cierres_ruta()) if l.strip()]
        if lineas:
            cierre = {**lineas[-1], "ok": m.reg.verificar_contra_cierre(lineas[-1])}
    return {
        "usuarios": USUARIOS, "fuentes": FUENTES,
        "juzgados": [{"id": j, "nombre": n, "activo": j in activos, "conteo": conteo[j]} for j, n in JUZGADOS.items()],
        "ultimos": ultimos[-6:][::-1], "entradas": len(m.reg.entradas), "cadena_ok": ok, "cadena_rota": rota,
        "alertas": len(m.alertas()),
        "intentos": sum(e["tipo"] == "intento_rechazado" for e in m.reg.entradas),
        "siguiente": siguiente_exp(m), "cabeza": m.reg.cabeza(), "cierre": cierre,
    }


def eventos(limite=8):
    m = mod()
    out = []
    for e in m.reg.entradas[::-1]:
        if e["tipo"] == "alerta":
            out.append({"clase": "alerta", "titulo": e["regla"], "texto": e["detalle"], "hora": e["fecha_hora"][11:19]})
        elif e["tipo"] == "intento_rechazado":
            accion = {"sorteo": "Sorteo rechazado", "prevencion": "Prevención rechazada"}.get(e["accion"], e["accion"])
            out.append({"clase": "rechazo", "titulo": f"{accion} · {e['expediente']}",
                        "texto": e["motivo"], "hora": e["fecha_hora"][11:19]})
        if len(out) >= limite:
            break
    return out


# ---------------------------------------------------------------- tareas en segundo plano
def lanzar(fn):
    tid = uuid.uuid4().hex[:10]
    t = {"estado": "corriendo", "pasos": [], "resultado": None, "error": None}
    TAREAS[tid] = t

    def paso(etapa, d=None):
        if etapa == "sello":
            t["pasos"].append({"etapa": "sello", "hash": d["hash_sello"], "lista": d["lista_sellada"]})
        elif etapa == "ibm_enviado":
            t["pasos"].append({"etapa": "enviado", "job_id": d["job_id"], "backend": d["backend"]})
        elif etapa == "ibm_estado":
            t["pasos"].append({"etapa": "estado_ibm", "estado": d})
        elif etapa == "bits":
            t["pasos"].append({"etapa": "bits", "n": len(d["brutos"]), "fuente": d["meta"]["fuente"],
                               "job_id": d["meta"].get("job_id", "-"), "aviso": d["aviso"]})
        elif etapa == "resultado":
            t["pasos"].append({"etapa": "resultado"})
        else:
            t["pasos"].append({"etapa": etapa, **(d or {})})

    def correr():
        try:
            t["resultado"] = fn(paso)
            t["estado"] = "listo"
        except Exception as ex:
            t["error"], t["estado"] = str(ex), "error"
    threading.Thread(target=correr, daemon=True).start()
    return tid


def tarea_sorteo(d):
    def fn(paso):
        with CANDADO:
            e = mod().sortear(d["expediente"], d.get("materia", "civil"), d["usuario"], d["fuente"],
                              int(d.get("timeout", 120)), paso)
        return detalle_sorteo(e)
    return lanzar(fn)


def tarea_trampa(d):
    def fn(paso):
        with CANDADO:
            m = mod()
            antes = len(m.alertas())
            apagados = [j for j in JUZGADOS if j != "J1" and j in m.activos()]
            for j in apagados:
                m.cambiar_juzgado(j, False, d["usuario"], "ajuste de turno")
            paso("apagados", {"juzgados": apagados})
            e = m.sortear(siguiente_exp(m), "civil", d["usuario"], d["fuente"], int(d.get("timeout", 120)), paso)
            for j in apagados:
                m.cambiar_juzgado(j, True, d["usuario"], "fin de ajuste")
            paso("encendidos", {"juzgados": apagados})
            nuevas = m.alertas()[antes:]
        r = detalle_sorteo(e)
        r["alertas"] = [{"regla": a["regla"], "detalle": a["detalle"]} for a in nuevas]
        return r
    return lanzar(fn)


# ---------------------------------------------------------------- servidor
class H(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def _json(self, obj, codigo=200):
        cuerpo = json.dumps(obj, ensure_ascii=False).encode()
        self.send_response(codigo)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Length", str(len(cuerpo)))
        self.end_headers()
        self.wfile.write(cuerpo)

    def _cuerpo(self):
        n = int(self.headers.get("Content-Length", 0))
        return json.loads(self.rfile.read(n) or b"{}")

    def _archivo(self, ruta, tipo):
        if not os.path.exists(ruta):
            return self._json({"error": "no existe"}, 404)
        datos = open(ruta, "rb").read()
        self.send_response(200)
        self.send_header("Content-Type", tipo)
        self.send_header("Content-Length", str(len(datos)))
        self.end_headers()
        self.wfile.write(datos)

    def do_GET(self):
        u = urlparse(self.path)
        q = {k: v[0] for k, v in parse_qs(u.query).items()}
        try:
            if u.path in ("/", "/index.html"):
                return self._archivo(os.path.join(WEB, "index.html"), "text/html; charset=utf-8")
            if u.path == "/app.js":
                return self._archivo(os.path.join(WEB, "app.js"), "application/javascript; charset=utf-8")
            if u.path == "/estilos.css":
                return self._archivo(os.path.join(WEB, "estilos.css"), "text/css; charset=utf-8")
            if u.path == "/circuito.png":
                return self._archivo(os.path.join(BASE, "figuras", "fig3_circuito.png"), "image/png")
            if u.path == "/api/estado":
                return self._json(estado())
            if u.path == "/api/eventos":
                return self._json(eventos())
            if u.path.startswith("/api/tarea/"):
                t = TAREAS.get(u.path.rsplit("/", 1)[-1])
                return self._json(t or {"estado": "error", "error": "tarea desconocida"})
            if u.path == "/api/registro":
                m = mod()
                ent = m.reg.entradas[::-1]
                pag, tam = int(q.get("pagina", 0)), 9
                filas = [{"n": e["n"], "tipo": e["tipo"], "hora": e["fecha_hora"][11:19],
                          "ref": e.get("expediente") or e.get("juzgado") or e.get("regla", ""),
                          "juzgado": e.get("juzgado", "") if e["tipo"] in ("sorteo", "prevencion") else "",
                          "usuario": e.get("usuario", ""), "hash": e["hash_entrada"][:10]}
                         for e in ent[pag * tam:(pag + 1) * tam]]
                sorteos = [{"n": e["n"], "expediente": e["expediente"], "juzgado": e["juzgado"]}
                           for e in m.reg.entradas if e["tipo"] == "sorteo"][::-1]
                return self._json({"filas": filas, "pagina": pag, "paginas": max(1, -(-len(ent) // tam)),
                                   "sorteos": sorteos})
            if u.path == "/api/verificar":
                m = mod()
                n, alterar = int(q["n"]), q.get("alterar") == "1"
                ent = m.reg.entradas
                if alterar:
                    ent = json.loads(json.dumps(ent))
                    x = ent[n - 1]
                    x["juzgado"] = next(j for j in JUZGADOS if j != x["juzgado"])
                checks = [{"nombre": a, "ok": b, "detalle": c} for a, b, c in m.verificar_sorteo(n, ent)]
                return self._json({"checks": checks, "valido": all(c["ok"] for c in checks
                                                                   if not c["nombre"].startswith("Participaron"))})
            if u.path == "/api/medir":
                fuente = q.get("fuente", "simulador")
                if fuente == "ibm_guardados":
                    with open(sistema.BITS_IBM_GUARDADOS) as f:
                        lineas = f.readlines()[1:]
                    ini = int(q.get("desde", 0)) % (len(lineas) // N_QUBITS - 8)
                    brutos = [int(l) for l in lineas[ini * N_QUBITS:(ini + 8) * N_QUBITS]]
                    origen = "ibm_kingston · job dch8rs2sm80s73dtdbv0"
                else:
                    brutos, meta = sistema.bits_simulador(8)
                    origen = "Simulador cuántico de Qiskit"
                shots = [brutos[i:i + N_QUBITS] for i in range(0, 8 * N_QUBITS, N_QUBITS)]
                pares = []
                for t in range(0, 8, 2):
                    for j in range(N_QUBITS):
                        a, b = shots[t][j], shots[t + 1][j]
                        pares.append({"q": N_QUBITS - 1 - j, "par": f"{a}{b}",
                                      "sale": (str(a) if a != b else None)})
                return self._json({"origen": origen, "shots": shots, "pares": pares,
                                   "limpios": "".join(map(str, von_neumann(brutos)))})
            if u.path == "/api/experimento":
                ruta = os.path.join(BASE, "resultados", "resumen.json")
                R = json.load(open(ruta)) if os.path.exists(ruta) else {}
                filas = [{"fuente": R[k]["nombre"], "unos": R[k]["unos_limpios_pct"], "freq": R[k]["p_freq"],
                          "blq": R[k]["p_blq"], "run": R[k]["p_run"], "chi2": R[k]["p_chi2"]}
                         for k in ["simulador_aer", "simulador_ruido", "hardware_ibm", "prng_python"] if k in R]
                hw = R.get("hardware_ibm", {})
                return self._json({"filas": filas, "sesgo": hw.get("unos_por_qubit_pct", {}),
                                   "job": hw.get("job_id"), "limpio_hw": hw.get("unos_limpios_pct")})
            return self._json({"error": "ruta desconocida"}, 404)
        except Exception as ex:
            return self._json({"error": str(ex)}, 400)

    def do_POST(self):
        u = urlparse(self.path)
        try:
            d = self._cuerpo()
            if u.path == "/api/sortear":
                return self._json({"tarea": tarea_sorteo(d)})
            if u.path == "/api/trampa":
                return self._json({"tarea": tarea_trampa(d)})
            if u.path == "/api/juzgado":
                with CANDADO:
                    m = mod()
                    m.cambiar_juzgado(d["juzgado"], d["juzgado"] not in m.activos(), d["usuario"], d.get("motivo", ""))
                return self._json({"ok": True})
            if u.path == "/api/prevencion":
                with CANDADO:
                    e = mod().registrar_prevencion(d["expediente"], "civil", d["juzgado"], d.get("vinculado", ""),
                                                   d.get("justificacion", ""), d["usuario"])
                return self._json({"ok": True, "expediente": e["expediente"], "juzgado": e["juzgado"],
                                   "nombre": JUZGADOS[e["juzgado"]]})
            if u.path == "/api/cierre":
                with CANDADO:
                    os.makedirs(sistema.ESTADO, exist_ok=True)
                    with open(cierres_ruta(), "a") as f:
                        f.write(json.dumps({**mod().reg.cabeza(),
                                            "publicado": datetime.now().isoformat(sep=" ", timespec="seconds")}) + "\n")
                return self._json({"ok": True})
            if u.path == "/api/reiniciar":
                with CANDADO:
                    sello = datetime.now().strftime("%Y%m%d_%H%M%S")
                    for nombre in ["registro.jsonl", "puntero_ibm_guardados.json", "cierres.jsonl"]:
                        ruta = os.path.join(sistema.ESTADO, nombre)
                        if os.path.exists(ruta):
                            os.replace(ruta, os.path.join(sistema.ESTADO, f"respaldo_{sello}_{nombre}"))
                return self._json({"ok": True})
            return self._json({"error": "ruta desconocida"}, 404)
        except ValueError as ex:
            return self._json({"error": str(ex)}, 400)
        except Exception as ex:
            return self._json({"error": f"{type(ex).__name__}: {ex}"}, 500)


if __name__ == "__main__":
    srv = ThreadingHTTPServer(("127.0.0.1", PUERTO), H)
    url = f"http://localhost:{PUERTO}"
    print(f"Sorteo cuantico verificable en {url}  (Ctrl+C para detener)")
    if "--sin-navegador" not in sys.argv:
        threading.Timer(1.0, lambda: webbrowser.open(url)).start()
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass
