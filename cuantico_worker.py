"""Proceso aparte que ejecuta el circuito cuantico y devuelve los bits.

La interfaz web ejecuta su codigo en hilos, y Qiskit puede cerrarse con error si se usa
desde hilos distintos. Por eso sistema.py lanza este archivo como un proceso separado.
Cada linea de salida es un JSON:
  {"evento": "enviado", "meta": {...}}          (solo IBM)
  {"evento": "estado", "estado": "QUEUED"}      (solo IBM)
  {"evento": "bits", "bits": "0101...", "meta": {...}}
  {"evento": "error", "mensaje": "..."}

Uso:  python3 cuantico_worker.py simulador SHOTS
      python3 cuantico_worker.py ibm SHOTS TIMEOUT_S
"""
import json, sys, time


def emitir(**k):
    print(json.dumps(k), flush=True)


def circuito(n=8):
    from qiskit import QuantumCircuit
    qc = QuantumCircuit(n, n)
    qc.h(range(n))
    qc.measure(range(n), range(n))
    return qc


def simulador(shots):
    from qiskit.primitives import StatevectorSampler
    job = StatevectorSampler().run([circuito()], shots=shots)
    bits = "".join(job.result()[0].data.c.get_bitstrings())
    emitir(evento="bits", bits=bits, meta={"fuente": "simulador", "job_id": job.job_id(),
                                           "backend": "statevector_sampler", "shots": shots})


def ibm(shots, timeout_s):
    from qiskit import transpile
    from qiskit_ibm_runtime import QiskitRuntimeService, SamplerV2
    service = QiskitRuntimeService()
    backend = service.least_busy(operational=True, simulator=False)
    isa = transpile(circuito(), backend, optimization_level=1)
    fisicos = list(isa.layout.final_index_layout()) if isa.layout else list(range(8))
    job = SamplerV2(mode=backend).run([isa], shots=shots)
    meta = {"fuente": "ibm_vivo", "job_id": job.job_id(), "backend": backend.name,
            "qubits_fisicos": fisicos, "shots": shots}
    emitir(evento="enviado", meta=meta)
    t0, ultimo = time.time(), None
    while True:
        estado = str(job.status()).split(".")[-1].upper()
        if estado != ultimo:
            emitir(evento="estado", estado=estado)
            ultimo = estado
        if estado == "DONE":
            bits = "".join(job.result()[0].data.c.get_bitstrings())
            emitir(evento="bits", bits=bits, meta=meta)
            return
        if estado in ("ERROR", "CANCELLED"):
            emitir(evento="error", mensaje=f"IBM devolvio estado {estado}")
            return
        if time.time() - t0 > timeout_s:
            try:
                job.cancel()
            except Exception:
                pass
            emitir(evento="error", mensaje=f"IBM no respondio en {timeout_s} s (cola de espera); job {job.job_id()} cancelado")
            return
        time.sleep(2)


if __name__ == "__main__":
    try:
        modo, shots = sys.argv[1], int(sys.argv[2])
        if modo == "simulador":
            simulador(shots)
        elif modo == "ibm":
            ibm(shots, int(sys.argv[3]))
        else:
            emitir(evento="error", mensaje=f"modo desconocido {modo}")
    except Exception as ex:
        emitir(evento="error", mensaje=f"{type(ex).__name__}: {ex}")
