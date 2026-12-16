"""Ejecuta el QRNG (8 qubits con H + medicion, 5000 shots = 40 000 bits) en hardware real de IBM.

Requisitos:  pip install qiskit qiskit-ibm-runtime
1) Crea tu cuenta gratis en https://quantum.cloud.ibm.com y copia tu API key.
2) Guardala UNA vez en tu PC (no la pegues en el chat ni en el doc):
     python -c "from qiskit_ibm_runtime import QiskitRuntimeService as S; S.save_account(channel='ibm_quantum_platform', token='TU_API_KEY', set_as_default=True)"
3) Ejecuta:  python correr_hardware_ibm.py
Genera bits/hardware_ibm.csv y bits/hardware_ibm.json (con el ID del trabajo y el backend).
Luego pasa esos dos archivos al chat para analizarlos con las mismas pruebas.
"""
import csv, json, os
from qiskit import QuantumCircuit, transpile
from qiskit_ibm_runtime import QiskitRuntimeService, SamplerV2

N_QUBITS, SHOTS = 8, 5000
os.makedirs("bits", exist_ok=True)

qc = QuantumCircuit(N_QUBITS, N_QUBITS)
qc.h(range(N_QUBITS))
qc.measure(range(N_QUBITS), range(N_QUBITS))

service = QiskitRuntimeService()
backend = service.least_busy(operational=True, simulator=False)
print("Backend:", backend.name)
isa = transpile(qc, backend, optimization_level=1)
# qubits fisicos del procesador que se usaron (qubit logico i -> fisico qubits_fisicos[i])
qubits_fisicos = list(isa.layout.final_index_layout()) if isa.layout else list(range(N_QUBITS))
print("Qubits fisicos:", qubits_fisicos)
job = SamplerV2(mode=backend).run([isa], shots=SHOTS)
print("Job ID:", job.job_id(), "- esperando en la cola de IBM...")
memoria = job.result()[0].data.c.get_bitstrings()   # una cadena de 8 bits por shot
bits = [int(b) for s in memoria for b in s]

with open("bits/hardware_ibm.csv", "w", newline="") as f:
    w = csv.writer(f); w.writerow(["bit"]); w.writerows([[b] for b in bits])
json.dump({"fuente": f"Hardware IBM ({backend.name})", "job_id": job.job_id(),
           "backend": backend.name, "qubits": N_QUBITS, "shots": SHOTS,
           "qubits_fisicos": qubits_fisicos},
          open("bits/hardware_ibm.json", "w"), indent=2)
print(f"Listo: {len(bits)} bits guardados en bits/hardware_ibm.csv")
