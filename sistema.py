"""Modulo de sorteo verificable con QRNG (el SISTEMA propuesto).

qrng_demo.py es el EXPERIMENTO (genera bits en lote y los analiza).
Este archivo es el SISTEMA que usaria Mesa de Partes, con los requisitos del caso:

  RF1  asigna cada expediente a un juzgado al azar entre los juzgados activos
  RF2  sella (SHA-256) expediente + lista de juzgados ANTES de pedir los bits
  RF3  pide bits a IBM Quantum (o simulador) y los limpia con von Neumann por qubit
  RF4  elige el juzgado con muestreo por rechazo
  RF5  guarda cada sorteo en el registro
  RF6  registra quien activa o desactiva un juzgado y cuando
  RF7  controla la "prevencion": exige justificacion y expediente vinculado valido
  RF8  si IBM no responde, usa un generador clasico seguro (CSPRNG) y lo anota
  RNF1 cualquier tercero puede verificar un sorteo
  RNF3 registro encadenado: cada entrada incluye el hash de la anterior,
       por lo que borrar o cambiar una entrada rompe la cadena

No modifica nada del experimento: solo reutiliza sus funciones.
"""
import hashlib, json, math, os, secrets, time
from datetime import datetime, timedelta

from qrng_demo import N_QUBITS, elegir, von_neumann

BASE = os.path.dirname(os.path.abspath(__file__))
ESTADO = os.path.join(BASE, "estado")
BITS_IBM_GUARDADOS = os.path.join(BASE, "bits", "hardware_ibm.csv")
META_IBM_GUARDADOS = os.path.join(BASE, "bits", "hardware_ibm.json")

SHOTS_SORTEO = 32            # 32 shots x 8 qubits = 256 bits brutos -> ~64 limpios
VENTANA_MIN = 10             # minutos: apagar y encender un juzgado en este lapso alrededor de un sorteo = alerta
JUZGADOS = {                 # padron oficial de juzgados de igual competencia (ficticio)
    "J1": "1.er Juzgado de Paz Letrado",
    "J2": "2.º Juzgado de Paz Letrado",
    "J3": "3.er Juzgado de Paz Letrado",
    "J4": "4.º Juzgado de Paz Letrado",
    "J5": "5.º Juzgado de Paz Letrado",
}
FUENTES = {
    "ibm_vivo": "IBM Quantum en vivo (hardware real)",
    "ibm_guardados": "Bits reales de IBM ya obtenidos (ibm_kingston)",
    "simulador": "Simulador cuántico de Qiskit",
}


def _canon(obj):
    return json.dumps(obj, sort_keys=True, ensure_ascii=False, separators=(",", ":"))


def sha256(texto):
    return hashlib.sha256(texto.encode("utf-8")).hexdigest()


def ahora():
    return datetime.now().replace(microsecond=0)


# ======================================================== fuentes de bits
class FuenteNoDisponible(Exception):
    pass


WORKER = os.path.join(BASE, "cuantico_worker.py")


def _worker(args, al_evento=None, limite_s=300):
    """Ejecuta cuantico_worker.py en un proceso aparte y devuelve (bits, meta)."""
    import subprocess, sys
    proc = subprocess.Popen([sys.executable, WORKER, *map(str, args)], cwd=BASE,
                            stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True)
    t0 = time.time()
    try:
        for linea in proc.stdout:
            try:
                ev = json.loads(linea)
            except ValueError:
                continue
            if ev["evento"] == "bits":
                return [int(b) for b in ev["bits"]], ev["meta"]
            if ev["evento"] == "error":
                raise FuenteNoDisponible(ev["mensaje"])
            if al_evento:
                al_evento(ev)
            if time.time() - t0 > limite_s:
                break
        raise FuenteNoDisponible("el proceso cuantico termino sin devolver bits")
    finally:
        if proc.poll() is None:
            proc.kill()


def bits_simulador(shots=SHOTS_SORTEO):
    """Simulador de referencia de Qiskit (StatevectorSampler), en un proceso aparte."""
    return _worker(["simulador", shots], limite_s=120)


def bits_ibm_vivo(shots=SHOTS_SORTEO, timeout_s=120, al_evento=None):
    """Envia el circuito a IBM Quantum con la cuenta guardada en esta computadora
    y espera el resultado. Si pasa timeout_s en la cola, cancela y lanza FuenteNoDisponible."""
    return _worker(["ibm", shots, timeout_s], al_evento, limite_s=timeout_s + 120)


def bits_ibm_guardados(shots=SHOTS_SORTEO):
    """Toma el siguiente bloque de shots de los bits reales de ibm_kingston (sin repetir)."""
    if not os.path.exists(BITS_IBM_GUARDADOS):
        raise FuenteNoDisponible("no hay bits de IBM guardados (corre correr_hardware_ibm.py)")
    with open(BITS_IBM_GUARDADOS) as f:
        todos = [int(l.strip()) for l in f.readlines()[1:] if l.strip()]
    meta_orig = json.load(open(META_IBM_GUARDADOS)) if os.path.exists(META_IBM_GUARDADOS) else {}
    os.makedirs(ESTADO, exist_ok=True)
    ruta_ptr = os.path.join(ESTADO, "puntero_ibm_guardados.json")
    ptr = json.load(open(ruta_ptr))["shot"] if os.path.exists(ruta_ptr) else 0
    ini, fin = ptr * N_QUBITS, (ptr + shots) * N_QUBITS
    if fin > len(todos):
        raise FuenteNoDisponible("se agotaron los bits de IBM guardados")
    json.dump({"shot": ptr + shots}, open(ruta_ptr, "w"))
    return todos[ini:fin], {"fuente": "ibm_guardados", "job_id": meta_orig.get("job_id", "-"),
                            "backend": meta_orig.get("backend", "-"), "shot_inicio": ptr, "shots": shots}


def bits_respaldo_csprng(shots=SHOTS_SORTEO):
    """RF8: generador clasico seguro del sistema operativo (no cuantico)."""
    n = shots * N_QUBITS
    v = secrets.randbits(n)
    return [(v >> (n - 1 - i)) & 1 for i in range(n)], {"fuente": "respaldo_csprng", "job_id": "-",
                                                        "backend": "secrets (sistema operativo)", "shots": shots}


# ======================================================== registro encadenado
class Registro:
    """Registro de solo agregar. Cada entrada guarda el hash de la anterior."""

    def __init__(self, ruta=None):
        self.ruta = ruta or os.path.join(ESTADO, "registro.jsonl")
        os.makedirs(os.path.dirname(self.ruta), exist_ok=True)
        self.entradas = []
        if os.path.exists(self.ruta):
            with open(self.ruta, encoding="utf-8") as f:
                self.entradas = [json.loads(l) for l in f if l.strip()]

    @staticmethod
    def hash_entrada(e):
        return sha256(_canon({k: v for k, v in e.items() if k != "hash_entrada"}))

    def agregar(self, tipo, datos, cuando=None):
        e = {"n": len(self.entradas) + 1, "tipo": tipo,
             "fecha_hora": (cuando or ahora()).isoformat(sep=" "),
             "hash_anterior": self.entradas[-1]["hash_entrada"] if self.entradas else "0" * 64, **datos}
        e["hash_entrada"] = self.hash_entrada(e)
        with open(self.ruta, "a", encoding="utf-8") as f:
            f.write(_canon(e) + "\n")
        self.entradas.append(e)
        return e

    def cabeza(self, entradas=None):
        """Hash de cierre: numero de entradas y hash de la ultima. Se publica periodicamente
        (por ejemplo, cada dia) para que nadie pueda borrar entradas del final sin que se note."""
        ent = entradas if entradas is not None else self.entradas
        return {"entradas": len(ent), "hash_cierre": ent[-1]["hash_entrada"] if ent else "0" * 64}

    def verificar_contra_cierre(self, cierre_publicado, entradas=None):
        """La entrada numero cierre['entradas'] debe existir y tener el hash publicado."""
        ent = entradas if entradas is not None else self.entradas
        k = cierre_publicado["entradas"]
        return k <= len(ent) and (k == 0 or ent[k - 1]["hash_entrada"] == cierre_publicado["hash_cierre"])

    def verificar_cadena(self, entradas=None):
        """Devuelve (ok, n_de_la_primera_entrada_rota)."""
        previo = "0" * 64
        for i, e in enumerate(entradas if entradas is not None else self.entradas, start=1):
            if e.get("n") != i or e.get("hash_anterior") != previo or self.hash_entrada(e) != e.get("hash_entrada"):
                return False, i
            previo = e["hash_entrada"]
        return True, None


# ======================================================== modulo de sorteo
class ModuloSorteo:
    def __init__(self, ruta_registro=None, reloj=ahora):
        self.reg = Registro(ruta_registro)
        self.reloj = reloj

    # ------------------------------------------------ estado derivado del registro
    def activos(self, hasta_n=None):
        """Juzgados activos, reconstruidos desde los eventos del registro (RF6)."""
        estado = {j: True for j in JUZGADOS}
        for e in self.reg.entradas:
            if hasta_n is not None and e["n"] > hasta_n:
                break
            if e["tipo"] == "cambio_juzgado":
                estado[e["juzgado"]] = e["activo"]
        return [j for j in JUZGADOS if estado[j]]

    def asignacion(self, expediente):
        for e in self.reg.entradas:
            if e["tipo"] in ("sorteo", "prevencion") and e["expediente"] == expediente:
                return e
        return None

    def alertas(self):
        return [e for e in self.reg.entradas if e["tipo"] == "alerta"]

    # ------------------------------------------------ RF6: juzgados
    def cambiar_juzgado(self, juzgado, activo, usuario, motivo):
        if juzgado not in JUZGADOS:
            raise ValueError("juzgado desconocido")
        if (juzgado in self.activos()) == activo:
            raise ValueError("el juzgado ya esta en ese estado")
        if not motivo or len(motivo.strip()) < 5:
            raise ValueError("indica el motivo del cambio")
        t = self.reloj()
        e = self.reg.agregar("cambio_juzgado", {"juzgado": juzgado, "activo": activo,
                                                "usuario": usuario, "motivo": motivo.strip()}, t)
        if activo:
            self._revisar_patron(juzgado, e, t)
        return e

    def _revisar_patron(self, juzgado, e_reactivar, t):
        """Patron del caso La Victoria: apagar un juzgado, sortear y volver a encenderlo
        en pocos minutos. Si ocurre, se registra una alerta."""
        apagado = None
        for x in reversed(self.reg.entradas[:-1]):
            if x["tipo"] == "cambio_juzgado" and x["juzgado"] == juzgado and not x["activo"]:
                apagado = x
                break
        if not apagado:
            return
        t_apag = datetime.fromisoformat(apagado["fecha_hora"])
        if t - t_apag > timedelta(minutes=VENTANA_MIN):
            return
        sorteos = [x for x in self.reg.entradas
                   if x["tipo"] == "sorteo" and apagado["n"] < x["n"] < e_reactivar["n"]]
        if sorteos:
            self.reg.agregar("alerta", {
                "regla": "apagar-sortear-encender",
                "detalle": (f"{juzgado} estuvo desactivado {int((t - t_apag).total_seconds())} s y en ese lapso "
                            f"se sortearon {len(sorteos)} expediente(s): "
                            + ", ".join(f"{x['expediente']}->{x['juzgado']}" for x in sorteos)),
                "usuario_apago": apagado["usuario"], "usuario_encendio": e_reactivar["usuario"],
                "entradas": [apagado["n"]] + [x["n"] for x in sorteos] + [e_reactivar["n"]]}, t)

    # ------------------------------------------------ RF1-RF5, RF8: sorteo
    def sortear(self, expediente, materia, usuario, fuente="simulador", timeout_s=120, al_paso=None):
        paso = al_paso or (lambda *a, **k: None)
        expediente = expediente.strip().upper()
        previo = self.asignacion(expediente)
        if previo:
            self.reg.agregar("intento_rechazado", {
                "accion": "sorteo", "expediente": expediente, "usuario": usuario,
                "motivo": f"el expediente ya fue asignado a {previo['juzgado']} (entrada {previo['n']}); "
                          "no se permite volver a sortear"}, self.reloj())
            raise ValueError(f"{expediente} ya fue asignado a {previo['juzgado']}. No se puede volver a sortear.")
        lista = self.activos()
        if not lista:
            raise ValueError("no hay juzgados activos")

        # 1) sello previo, guardado ANTES de pedir los bits (RF2)
        t = self.reloj()
        datos_sello = f"{expediente}|{materia}|{','.join(lista)}|{t.isoformat(sep=' ')}"
        sello = self.reg.agregar("sello", {"expediente": expediente, "materia": materia, "usuario": usuario,
                                           "lista_sellada": lista, "datos_sellados": datos_sello,
                                           "hash_sello": sha256(datos_sello)}, t)
        paso("sello", sello)
        if len(lista) < len(JUZGADOS):
            self.reg.agregar("alerta", {
                "regla": "lista-reducida",
                "detalle": f"sorteo de {expediente} con {len(lista)} de {len(JUZGADOS)} juzgados activos "
                           f"({', '.join(lista)})", "entradas": [sello["n"]]}, t)

        # 2) bits cuanticos DESPUES del sello (RF3), con respaldo (RF8)
        brutos, meta, aviso = None, None, None
        try:
            if fuente == "ibm_vivo":
                def al_evento(ev):
                    if ev["evento"] == "enviado":
                        paso("ibm_enviado", ev["meta"])
                    elif ev["evento"] == "estado":
                        paso("ibm_estado", ev["estado"])
                brutos, meta = bits_ibm_vivo(SHOTS_SORTEO, timeout_s, al_evento)
            elif fuente == "ibm_guardados":
                brutos, meta = bits_ibm_guardados()
            else:
                brutos, meta = bits_simulador()
        except Exception as ex:
            aviso = f"{FUENTES.get(fuente, fuente)} no disponible: {ex}. Se uso el respaldo CSPRNG."
            brutos, meta = bits_respaldo_csprng()
        paso("bits", {"meta": meta, "brutos": brutos, "aviso": aviso})

        # 3) von Neumann por qubit y muestreo por rechazo (RF3, RF4)
        limpios = von_neumann(brutos)
        idx, usados, pos = elegir(limpios, 0, len(lista))
        juzgado = lista[idx]
        e = self.reg.agregar("sorteo", {
            "expediente": expediente, "materia": materia, "usuario": usuario, "sello_n": sello["n"],
            "fuente": meta["fuente"], "job_id": meta.get("job_id", "-"), "backend": meta.get("backend", "-"),
            "meta_bits": meta, "bits_brutos": "".join(map(str, brutos)),
            "bits_usados": usados, "pos_fin": pos, "juzgado": juzgado, "aviso": aviso}, self.reloj())
        paso("resultado", e)
        return e

    # ------------------------------------------------ RF7: prevencion
    def registrar_prevencion(self, expediente, materia, juzgado, expediente_vinculado, justificacion, usuario):
        expediente = expediente.strip().upper()
        vinc = (expediente_vinculado or "").strip().upper()
        motivo = None
        if self.asignacion(expediente):
            motivo = f"{expediente} ya tiene juzgado asignado"
        elif not justificacion or len(justificacion.strip()) < 20:
            motivo = "la justificacion es obligatoria (minimo 20 caracteres)"
        else:
            base = self.asignacion(vinc) if vinc else None
            if not base:
                motivo = f"el expediente vinculado {vinc or '(vacio)'} no existe en el registro (prevencion falsa)"
            elif base["juzgado"] != juzgado:
                motivo = (f"el expediente vinculado {vinc} esta en {base['juzgado']}, no en {juzgado} "
                          "(prevencion falsa)")
        if motivo:
            self.reg.agregar("intento_rechazado", {"accion": "prevencion", "expediente": expediente,
                                                   "juzgado_pedido": juzgado, "expediente_vinculado": vinc,
                                                   "usuario": usuario, "motivo": motivo}, self.reloj())
            raise ValueError(motivo)
        return self.reg.agregar("prevencion", {"expediente": expediente, "materia": materia, "juzgado": juzgado,
                                               "expediente_vinculado": vinc, "justificacion": justificacion.strip(),
                                               "usuario": usuario}, self.reloj())

    # ------------------------------------------------ RNF1: verificacion por terceros
    def verificar_sorteo(self, n_sorteo, entradas=None):
        """Devuelve una lista de (comprobacion, ok, detalle)."""
        ent = entradas if entradas is not None else self.reg.entradas
        por_n = {e["n"]: e for e in ent}
        s = por_n.get(n_sorteo)
        if not s or s["tipo"] != "sorteo":
            return [("Existe el sorteo", False, f"no hay sorteo en la entrada {n_sorteo}")]
        out = []
        ok_cad, rota = self.reg.verificar_cadena(ent)
        out.append(("Registro integro (cadena de hashes)", ok_cad,
                    "sin alteraciones" if ok_cad else f"la cadena se rompe en la entrada {rota}"))
        sello = por_n.get(s["sello_n"])
        ok = bool(sello) and sello["tipo"] == "sello" and sello["n"] < s["n"] and sello["expediente"] == s["expediente"]
        out.append(("El sello se guardo antes de pedir los bits", ok,
                    f"sello en la entrada {s['sello_n']}, sorteo en la {s['n']}"))
        if not ok:
            return out
        ok = sha256(sello["datos_sellados"]) == sello["hash_sello"]
        out.append(("El hash del sello coincide", ok, sello["hash_sello"][:16] + "..."))
        activos_entonces = [j for j in JUZGADOS
                            if j in self._activos_en(ent, sello["n"])]
        ok = sello["lista_sellada"] == activos_entonces
        out.append(("La lista sellada es la de juzgados activos en ese momento", ok,
                    ", ".join(sello["lista_sellada"])))
        completa = sello["lista_sellada"] == list(JUZGADOS)
        out.append(("Participaron todos los juzgados del padron", completa,
                    "si" if completa else f"faltaron {', '.join(j for j in JUZGADOS if j not in sello['lista_sellada'])}"))
        brutos = [int(b) for b in s["bits_brutos"]]
        limpios = von_neumann(brutos)
        trios = s["bits_usados"].split("-")
        ok = "".join(trios) == "".join(map(str, limpios[:s["pos_fin"]]))
        out.append(("Los bits usados salen de los bits brutos (von Neumann)", ok, s["bits_usados"]))
        n_j = len(sello["lista_sellada"])
        ok = all(int(t, 2) >= n_j for t in trios[:-1]) and int(trios[-1], 2) < n_j
        out.append(("Los descartes son legitimos (muestreo por rechazo)", ok,
                    f"{len(trios) - 1} trio(s) descartado(s)"))
        ok = sello["lista_sellada"][int(trios[-1], 2)] == s["juzgado"] if int(trios[-1], 2) < n_j else False
        out.append(("Los bits eligen el juzgado registrado", ok, f"{trios[-1]} = {int(trios[-1], 2)} -> {s['juzgado']}"))
        return out

    @staticmethod
    def _activos_en(entradas, hasta_n):
        estado = {j: True for j in JUZGADOS}
        for e in entradas:
            if e["n"] > hasta_n:
                break
            if e["tipo"] == "cambio_juzgado":
                estado[e["juzgado"]] = e["activo"]
        return [j for j in JUZGADOS if estado[j]]
