"""P4 - Demo QRNG para reparto verificable de expedientes.

Uso:
  python qrng_demo.py generar      # genera bits (Aer ideal, Aer con ruido, PRNG)
  python qrng_demo.py analizar     # von Neumann, NIST, reparto, registro, trampa
Si existe bits/hardware_ibm.csv (de correr_hardware_ibm.py), se analiza tambien.
"""
import csv, hashlib, json, math, os, random, sys
from datetime import datetime, timedelta
from scipy.special import erfc
from scipy.stats import chi2, chisquare

BASE = os.path.dirname(os.path.abspath(__file__))
BITS = os.path.join(BASE, "bits")
OUT = os.path.join(BASE, "resultados")
os.makedirs(BITS, exist_ok=True); os.makedirs(OUT, exist_ok=True)

N_QUBITS = 8          # qubits por circuito, cada uno con H + medicion
SHOTS = 5000          # ejecuciones del circuito -> 8 x 5000 = 40 000 bits brutos
SEED = 2026
JUZGADOS = ["J1", "J2", "J3", "J4", "J5"]
N_EXP = 500


# ---------------------------------------------------------------- generacion
def circuito():
    from qiskit import QuantumCircuit
    qc = QuantumCircuit(N_QUBITS, N_QUBITS)
    qc.h(range(N_QUBITS))
    qc.measure(range(N_QUBITS), range(N_QUBITS))
    return qc


def shots_a_bits(memoria):
    # cada shot es una cadena de N_QUBITS bits; se concatenan en orden de ejecucion
    return [int(b) for s in memoria for b in s]


def guardar(nombre, bits, meta):
    with open(os.path.join(BITS, nombre + ".csv"), "w", newline="") as f:
        w = csv.writer(f); w.writerow(["bit"]); w.writerows([[b] for b in bits])
    with open(os.path.join(BITS, nombre + ".json"), "w") as f:
        json.dump(meta, f, indent=2)


def generar():
    from qiskit import transpile
    from qiskit_aer import AerSimulator
    from qiskit_aer.noise import NoiseModel
    from qiskit_ibm_runtime.fake_provider import FakeBrisbane

    qc = circuito()
    # 1) Simulador ideal (Qiskit Aer)
    sim = AerSimulator()
    job = sim.run(transpile(qc, sim), shots=SHOTS, memory=True, seed_simulator=SEED)
    bits = shots_a_bits(job.result().get_memory())
    guardar("simulador_aer", bits, {"fuente": "Qiskit Aer (ideal)", "job_id": job.job_id(),
            "qubits": N_QUBITS, "shots": SHOTS, "seed_simulator": SEED})

    # 2) Simulador con modelo de ruido de un dispositivo IBM (no es hardware real)
    fake = FakeBrisbane()
    simr = AerSimulator.from_backend(fake)
    qcr = transpile(qc, simr, initial_layout=list(range(N_QUBITS)), seed_transpiler=SEED)
    job = simr.run(qcr, shots=SHOTS, memory=True, seed_simulator=SEED)
    bits = shots_a_bits(job.result().get_memory())
    guardar("simulador_ruido", bits, {"fuente": "Qiskit Aer + modelo de ruido FakeBrisbane",
            "job_id": job.job_id(), "qubits": N_QUBITS, "shots": SHOTS, "seed_simulator": SEED})

    # 3) PRNG clasico (Mersenne Twister de Python)
    rng = random.Random(SEED)
    bits = [rng.getrandbits(1) for _ in range(N_QUBITS * SHOTS)]
    guardar("prng_python", bits, {"fuente": "PRNG Python random (Mersenne Twister)",
            "job_id": "-", "seed": SEED, "n": len(bits)})
    print("Bits generados en", BITS)


# ---------------------------------------------------------- post-procesamiento
def von_neumann(bits, n_qubits=N_QUBITS):
    """Extractor de von Neumann por qubit.

    Los bits brutos vienen agrupados por shot: cada shot tiene n_qubits bits.
    Von Neumann solo elimina el sesgo si los dos bits del par tienen la misma
    probabilidad de valer 1, por eso cada par se forma con el MISMO qubit en dos
    shots consecutivos (t, t+1), nunca con dos qubits distintos.
    Salida en orden temporal: par de shots (0,1) qubit 0..n-1, luego (2,3), etc.
    01 -> 0, 10 -> 1, 00 y 11 se descartan.
    """
    shots = [bits[i:i + n_qubits] for i in range(0, len(bits) - n_qubits + 1, n_qubits)]
    out = []
    for t in range(0, len(shots) - 1, 2):
        for j in range(n_qubits):
            a, b = shots[t][j], shots[t + 1][j]
            if a != b:
                out.append(a)
    return out


def sesgo_por_qubit(bits, n_qubits=N_QUBITS):
    """Porcentaje de unos de cada qubit en los bits brutos.
    En cada shot el bit de la izquierda es el qubit n-1 y el de la derecha el qubit 0."""
    shots = [bits[i:i + n_qubits] for i in range(0, len(bits) - n_qubits + 1, n_qubits)]
    return {f"q{n_qubits - 1 - j}": 100 * sum(s[j] for s in shots) / len(shots) for j in range(n_qubits)}


# ------------------------------------------------------- NIST SP 800-22 (3)
def nist_frecuencia(e):
    n = len(e); s = abs(sum(2 * x - 1 for x in e))
    return erfc(s / math.sqrt(n) / math.sqrt(2))


def nist_bloques(e, M=128):
    N = len(e) // M
    pis = [sum(e[i * M:(i + 1) * M]) / M for i in range(N)]
    x2 = 4 * M * sum((p - 0.5) ** 2 for p in pis)
    return chi2.sf(x2, N), N          # igualgamc(N/2, x2/2)


def nist_rachas(e):
    n = len(e); pi = sum(e) / n
    if abs(pi - 0.5) >= 2 / math.sqrt(n):
        return 0.0, False             # no pasa el requisito previo
    v = 1 + sum(e[k] != e[k + 1] for k in range(n - 1))
    p = erfc(abs(v - 2 * n * pi * (1 - pi)) / (2 * math.sqrt(2 * n) * pi * (1 - pi)))
    return p, True


# ------------------------------------------------------------ reparto
def sello(exp, materia, lista, fecha):
    datos = f"{exp}|{materia}|{','.join(lista)}|{fecha}"
    return hashlib.sha256(datos.encode()).hexdigest()


def elegir(bits, pos, n_juz):
    """Muestreo por rechazo con m bits, m = menor entero con 2**m >= n_juz
    (con 5 juzgados, m = 3). Devuelve (indice, bits_usados, nueva_pos)."""
    m = max(1, math.ceil(math.log2(n_juz)))
    usados = ""
    while pos + m <= len(bits):
        trio = "".join(str(b) for b in bits[pos:pos + m]); pos += m; usados += trio
        v = int(trio, 2)
        if v < n_juz:
            return v, usados, pos
        usados += "-"                  # marca de descarte
    raise RuntimeError("bits insuficientes")


def expedientes():
    t0 = datetime(2026, 11, 2, 8, 0); rng = random.Random(7)  # fechas ficticias de noviembre
    fechas = sorted(t0 + timedelta(minutes=rng.randrange(0, 29 * 24 * 60)) for _ in range(N_EXP))
    return [(f"EXP-{i+1:04d}", "civil", f.strftime("%Y-%m-%d %H:%M")) for i, f in enumerate(fechas)]


def repartir(limpios, fuente, job_id, lista_activa=None):
    """Reparte los expedientes. Cada fila guarda la posicion de los bits usados
    (pos_inicio, pos_fin) dentro de la secuencia de bits limpios publicada."""
    registro, pos = [], 0
    for exp, mat, fecha in expedientes():
        lista = lista_activa or JUZGADOS
        h = sello(exp, mat, lista, fecha)              # paso 2: sello previo
        inicio = pos
        idx, usados, pos = elegir(limpios, pos, len(lista))
        registro.append({"expediente": exp, "materia": mat, "fecha_hora": fecha,
                         "lista_sellada": ",".join(lista), "hash_previo": h,
                         "job_id": job_id, "pos_inicio": inicio, "pos_fin": pos,
                         "bits_usados": usados, "juzgado": lista[idx], "fuente": fuente})
    return registro, pos


def verificar(fila, limpios, pos_esperada=None, lista_oficial=JUZGADOS):
    """Verificacion completa de un sorteo por un tercero. Devuelve (ok, motivo).

    1. La lista sellada es la lista oficial de juzgados activos.
    2. El hash se recalcula y coincide.
    3. Los bits usados son exactamente los de la secuencia publicada en
       [pos_inicio, pos_fin), y empiezan donde termino el sorteo anterior.
    4. Cada trio descartado valia >= numero de juzgados (descarte legitimo).
    5. El ultimo trio elige el juzgado registrado.
    """
    lista = fila["lista_sellada"].split(",")
    if lista != list(lista_oficial):
        return False, "lista distinta a la oficial"
    if sello(fila["expediente"], fila["materia"], lista, fila["fecha_hora"]) != fila["hash_previo"]:
        return False, "hash no coincide"
    ini, fin = int(fila["pos_inicio"]), int(fila["pos_fin"])
    if pos_esperada is not None and ini != pos_esperada:
        return False, "bits no consecutivos"
    trios = fila["bits_usados"].split("-")
    if "".join(trios) != "".join(str(b) for b in limpios[ini:fin]):
        return False, "bits no coinciden con la secuencia publicada"
    if any(int(t, 2) < len(lista) for t in trios[:-1]):
        return False, "descarte ilegitimo"
    v = int(trios[-1], 2)
    if v >= len(lista) or lista[v] != fila["juzgado"]:
        return False, "juzgado no corresponde a los bits"
    return True, "ok"


def verificar_registro(registro, limpios, n=None):
    """Verifica los n primeros sorteos en cadena. Devuelve cuantos pasan."""
    ok, pos = 0, 0
    for fila in registro[:n]:
        bien, _ = verificar(fila, limpios, pos)
        ok += bien
        pos = int(fila["pos_fin"])
    return ok


# ------------------------------------------------------------ analisis
def analizar():
    fuentes = [("simulador_aer", "Simulador Aer (ideal)"),
               ("simulador_ruido", "Simulador con ruido"),
               ("hardware_ibm", "Hardware IBM"),
               ("prng_python", "PRNG Python")]
    resumen = {}
    for clave, nombre in fuentes:
        ruta = os.path.join(BITS, clave + ".csv")
        if not os.path.exists(ruta):
            continue
        bits = [int(r["bit"]) for r in csv.DictReader(open(ruta))]
        meta = json.load(open(os.path.join(BITS, clave + ".json")))
        limpios = von_neumann(bits)
        p_freq = nist_frecuencia(limpios)
        p_blq, n_blq = nist_bloques(limpios)
        p_run, prereq = nist_rachas(limpios)
        # tambien sobre los bits brutos, para ver el efecto de von Neumann
        crudo = {"unos": sum(bits) / len(bits), "p_freq": nist_frecuencia(bits),
                 "p_blq": nist_bloques(bits)[0], "p_run": nist_rachas(bits)[0]}
        registro, consumidos = repartir(limpios, nombre, meta.get("job_id", "-"))
        conteo = [sum(r["juzgado"] == j for r in registro) for j in JUZGADOS]
        x2, p_x2 = chisquare(conteo)
        # CA6: verificar 100 sorteos en cadena y simular dos trampas
        verificados = verificar_registro(registro, limpios, 100)
        # Trampa A (casos reales): apagar J2..J5 para que solo quede J1.
        # El hash se calcula "honestamente" con la lista alterada; lo que la delata
        # es que la lista sellada no es la lista oficial de juzgados activos.
        trampa_a, _ = repartir(limpios, nombre, meta.get("job_id", "-"), lista_activa=["J1"])
        detect_a = sum(not verificar(f, limpios)[0] for f in trampa_a[:100])
        # Trampa B: "volver a sortear" descartando un trio valido hasta obtener otro juzgado.
        detect_b = 0
        for f in registro[:100]:
            g = dict(f)
            trios = g["bits_usados"].split("-")
            ini = int(g["pos_inicio"]); pos = int(g["pos_fin"])
            if pos + 3 > len(limpios):
                continue
            nuevo = "".join(str(b) for b in limpios[pos:pos + 3])
            g["bits_usados"] = "-".join(trios + [nuevo]); g["pos_fin"] = pos + 3
            g["juzgado"] = JUZGADOS[int(nuevo, 2)] if int(nuevo, 2) < len(JUZGADOS) else g["juzgado"]
            detect_b += not verificar(g, limpios, ini)[0]
        resumen[clave] = {
            "nombre": nombre, "job_id": meta.get("job_id", "-"),
            "brutos": len(bits), "limpios": len(limpios),
            "perdidos_pct": 100 * (1 - len(limpios) / len(bits)),
            "unos_brutos_pct": 100 * crudo["unos"],
            "unos_por_qubit_pct": sesgo_por_qubit(bits),
            "unos_limpios_pct": 100 * sum(limpios) / len(limpios),
            "p_freq": p_freq, "p_blq": p_blq, "n_bloques": n_blq,
            "p_run": p_run, "prereq_rachas": prereq, "crudo": crudo,
            "conteo": dict(zip(JUZGADOS, conteo)), "chi2": x2, "p_chi2": p_x2,
            "bits_limpios_consumidos": consumidos,
            "verificados_100": verificados,
            "trampa_apagar_juzgados_detectadas_100": detect_a,
            "trampa_resorteo_detectadas_100": detect_b,
        }
        with open(os.path.join(OUT, f"registro_{clave}.csv"), "w", newline="") as f:
            w = csv.DictWriter(f, fieldnames=list(registro[0].keys()))
            w.writeheader(); w.writerows(registro)
        with open(os.path.join(BITS, f"{clave}_limpios.csv"), "w", newline="") as f:
            w = csv.writer(f); w.writerow(["bit"]); w.writerows([[b] for b in limpios])
    # ejemplo de trampa
    e = expedientes()[0]
    resumen["trampa_ejemplo"] = {
        "datos_sellados": f"{e[0]}|{e[1]}|{','.join(JUZGADOS)}|{e[2]}",
        "hash_sellado": sello(e[0], e[1], JUZGADOS, e[2]),
        "datos_trampa": f"{e[0]}|{e[1]}|J1|{e[2]}",
        "hash_trampa": sello(e[0], e[1], ["J1"], e[2])}
    json.dump(resumen, open(os.path.join(OUT, "resumen.json"), "w"), indent=2, default=float)
    print(json.dumps(resumen, indent=2, default=float))


def repeticiones(R=10):
    """Repite la generacion R veces por fuente (semillas 2026..2026+R-1) y cuenta
    cuantas secuencias pasan cada criterio. NIST recomienda evaluar varias secuencias."""
    from qiskit import transpile
    from qiskit_aer import AerSimulator
    from qiskit_ibm_runtime.fake_provider import FakeBrisbane
    qc = circuito()
    sim = AerSimulator(); simr = AerSimulator.from_backend(FakeBrisbane())
    qc_i = transpile(qc, sim)
    qc_r = transpile(qc, simr, initial_layout=list(range(N_QUBITS)), seed_transpiler=SEED)
    gens = {
        "simulador_aer": lambda s: shots_a_bits(sim.run(qc_i, shots=SHOTS, memory=True, seed_simulator=s).result().get_memory()),
        "simulador_ruido": lambda s: shots_a_bits(simr.run(qc_r, shots=SHOTS, memory=True, seed_simulator=s).result().get_memory()),
        "prng_python": lambda s: (lambda g: [g.getrandbits(1) for _ in range(N_QUBITS * SHOTS)])(random.Random(s)),
    }
    tabla = {}
    for clave, gen in gens.items():
        cuenta = {k: 0 for k in ["CA1", "CA2", "CA3", "CA4", "CA5", "crudo_CA2", "crudo_CA3", "crudo_CA4"]}
        unos = []
        for k in range(R):
            bits = gen(SEED + k); limp = von_neumann(bits)
            u = sum(limp) / len(limp); unos.append(100 * u)
            cuenta["CA1"] += 0.48 <= u <= 0.52
            cuenta["CA2"] += nist_frecuencia(limp) >= 0.01
            cuenta["CA3"] += nist_bloques(limp)[0] >= 0.01
            cuenta["CA4"] += nist_rachas(limp)[0] >= 0.01
            cuenta["crudo_CA2"] += nist_frecuencia(bits) >= 0.01
            cuenta["crudo_CA3"] += nist_bloques(bits)[0] >= 0.01
            cuenta["crudo_CA4"] += nist_rachas(bits)[0] >= 0.01
            reg, _ = repartir(limp, clave, "-")
            cont = [sum(r["juzgado"] == j for r in reg) for j in JUZGADOS]
            cuenta["CA5"] += chisquare(cont)[1] >= 0.01
        cuenta["unos_min"], cuenta["unos_max"] = min(unos), max(unos)
        tabla[clave] = cuenta
    json.dump(tabla, open(os.path.join(OUT, "repeticiones.json"), "w"), indent=2, default=float)
    print(json.dumps(tabla, indent=2, default=float))


if __name__ == "__main__":
    {"generar": generar, "analizar": analizar, "repeticiones": repeticiones}[sys.argv[1]]()
