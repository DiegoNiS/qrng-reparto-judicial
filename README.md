# QRNG para el reparto verificable de expedientes judiciales

Demo del curso **Tópicos Avanzados de Ingeniería de Software (UNSA)**. Un módulo de sorteo asigna expedientes a juzgados con bits de un generador cuántico de números aleatorios (QRNG). El módulo sella la lista de juzgados con SHA-256 antes del sorteo y guarda un registro que cualquier tercero puede verificar.

## Qué hace

1. **Genera bits** con un circuito de 8 qubits (Hadamard + medición, 5000 shots = 40 000 bits) en tres fuentes:
   - simulador ideal de Qiskit Aer,
   - Qiskit Aer con el modelo de ruido de un procesador de IBM (`FakeBrisbane`),
   - PRNG de Python (Mersenne Twister).
2. **Limpia los bits** con el procedimiento de von Neumann (01 → 0, 10 → 1, se descartan 00 y 11). Cada par se forma con **el mismo qubit en dos shots consecutivos**, porque von Neumann solo elimina el sesgo si los dos bits del par tienen la misma probabilidad. También se reporta el porcentaje de unos de cada qubit.
3. **Aplica 3 pruebas de NIST SP 800-22:** frecuencia, frecuencia por bloques (M = 128) y rachas.
4. **Reparte 500 expedientes ficticios** entre 5 juzgados con muestreo por rechazo y evalúa la equidad con chi-cuadrado.
5. **Verifica 100 sorteos en cadena** desde el registro. El verificador comprueba que la lista sellada es la lista oficial, recalcula el hash, confirma que los bits usados son los de la secuencia publicada en las posiciones `pos_inicio`–`pos_fin`, que cada trío descartado valía 5, 6 o 7 y que el último trío elige el juzgado registrado.
6. **Simula dos trampas:** (A) apagar J2–J5 para que solo quede J1, como en los casos documentados, que se detecta porque la lista sellada no es la oficial; y (B) volver a sortear descartando un trío válido, que se detecta porque el descarte no es legítimo.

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
| Simulador Aer (ideal) | 10 026 | 50.12 | 0.8106 | 0.2704 | 0.0723 | 0.855 |
| Simulador con ruido | 10 114 | 49.03 | 0.0513 | 0.4778 | 0.3591 | 0.783 |
| PRNG Python | 9 936 | 49.62 | 0.4458 | 0.1667 | 0.6839 | 0.046 |

Las tres fuentes cumplen los criterios CA1–CA5 (p ≥ 0.01). Se verificaron 100 de 100 sorteos y se detectaron 100 de 100 casos de cada trampa simulada (CA6).

En las 10 repeticiones por fuente (`resultados/repeticiones.json`), cada criterio se cumple en 9 o 10 de 10 secuencias. Con un nivel de significancia de 0.01, NIST SP 800-22 considera aceptable una proporción mínima de 0.99 − 3·√(0.99·0.01/10) ≈ 0.896, así que 9 de 10 está dentro de lo esperado para una fuente aleatoria.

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
- La trampa A se detecta comparando la lista sellada con la lista oficial de juzgados activos; en un despliegue real esa lista oficial debe publicarse o registrarse de forma independiente.
- El verificador comprueba el proceso del sorteo, no que los bits sean cuánticos: confía en que el proveedor entrega bits cuánticos genuinos.
- En la Fig. 4 el eje vertical empieza en 40 % para que se vean las diferencias; debe indicarse en la leyenda del artículo.
