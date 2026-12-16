# QRNG para el reparto verificable de expedientes judiciales

Demo del curso **Tópicos Avanzados de Ingeniería de Software (UNSA)**. Un módulo de sorteo asigna expedientes a juzgados con bits de un generador cuántico de números aleatorios (QRNG). El módulo sella la lista de juzgados con SHA-256 antes del sorteo y guarda un registro que cualquier tercero puede verificar.

## Qué hace

1. **Genera bits** con un circuito de 8 qubits (Hadamard + medición, 5000 shots = 40 000 bits) en tres fuentes:
   - simulador ideal de Qiskit Aer,
   - Qiskit Aer con el modelo de ruido de un procesador de IBM (`FakeBrisbane`),
   - PRNG de Python (Mersenne Twister).
2. **Limpia los bits** con el procedimiento de von Neumann (01 → 0, 10 → 1, se descartan 00 y 11).
3. **Aplica 3 pruebas de NIST SP 800-22:** frecuencia, frecuencia por bloques (M = 128) y rachas.
4. **Reparte 500 expedientes ficticios** entre 5 juzgados con muestreo por rechazo y evalúa la equidad con chi-cuadrado.
5. **Verifica 100 sorteos** desde el registro y **simula la trampa** de apagar juzgados: el hash cambia y la alteración se detecta.

## Cómo correrlo

```bash
pip install -r requirements.txt
python qrng_demo.py generar        # genera bits/ (3 fuentes)
python qrng_demo.py analizar       # von Neumann, NIST, reparto, registro -> resultados/
python qrng_demo.py repeticiones   # 10 repeticiones por fuente -> resultados/repeticiones.json
python figuras.py                  # figuras/ (circuito, histograma, reparto)
```

### Hardware real de IBM (opcional)

1. Crea una cuenta gratuita en <https://quantum.cloud.ibm.com> y copia tu API key.
2. Guárdala en tu PC. **No la subas al repo.**
   ```bash
   python -c "from qiskit_ibm_runtime import QiskitRuntimeService as S; S.save_account(channel='ibm_quantum_platform', token='TU_API_KEY', set_as_default=True)"
   ```
3. Ejecuta `python correr_hardware_ibm.py`. El script genera `bits/hardware_ibm.csv`.
4. Ejecuta `python qrng_demo.py analizar` y `python figuras.py`. La fuente de hardware se incluye automáticamente.

## Resultados (semilla 2026)

| Fuente | Bits limpios | % unos | Frecuencia p | Bloques p | Rachas p | Reparto χ² p |
| --- | --- | --- | --- | --- | --- | --- |
| Simulador Aer (ideal) | 10 008 | 50.00 | 1.0000 | 0.3307 | 0.9363 | 0.028 |
| Simulador con ruido | 9 914 | 49.50 | 0.3152 | 0.6700 | 0.9121 | 0.515 |
| PRNG Python | 10 094 | 49.61 | 0.4375 | 0.0170 | 0.2886 | 0.875 |

Las tres fuentes cumplen los criterios CA1–CA6 (p ≥ 0.01). Se verificaron 100 de 100 sorteos y se detectaron 100 de 100 trampas simuladas.

## Estructura

```
qrng_demo.py            generación, von Neumann, pruebas NIST, reparto, registro, trampa
correr_hardware_ibm.py  ejecución en hardware real de IBM Quantum
figuras.py              figuras del artículo
bits/                   bits brutos y limpios por fuente (CSV) + metadatos (JSON)
resultados/             registros de auditoría (CSV), resumen.json, repeticiones.json
figuras/                Fig. 3–5
```

## Limitaciones

- Los expedientes y los juzgados son ficticios.
- El proceso se modela a partir de las resoluciones del Poder Judicial; no se usó el código del SIJ.
- Un simulador produce sus mediciones con un generador pseudoaleatorio interno. La ventaja cuántica solo existe en hardware real.
