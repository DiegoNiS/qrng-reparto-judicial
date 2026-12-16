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

## Sistema e interfaz (demo en vivo)

Además del experimento, el proyecto incluye el **sistema** propuesto y una **interfaz** para demostrarlo.

| Archivo | Qué es |
| --- | --- |
| `sistema.py` | Módulo de sorteo: sello previo, bits cuánticos, von Neumann, muestreo por rechazo, registro encadenado, control de juzgados y de prevención, respaldo CSPRNG y verificación |
| `cuantico_worker.py` | Ejecuta el circuito (simulador o IBM Quantum en vivo) en un proceso aparte, para que la interfaz web no se caiga |
| `app.py` + `web/` | Interfaz web de pantalla completa con 5 vistas: Sorteo, Cuántico, Juzgados, Registro y El caso. Sin dependencias extra |
| `test_sistema.py` | 9 pruebas automáticas del sistema |

### Requisitos que cubre el sistema

| Requisito | Cómo se cumple |
| --- | --- |
| RF1 sorteo al azar | Muestreo por rechazo entre los juzgados activos |
| RF2 sellar antes de los bits | El sello se guarda en el registro **antes** de pedir los bits |
| RF3 bits cuánticos | IBM Quantum en vivo, bits reales de ibm_kingston ya obtenidos o simulador; von Neumann por qubit |
| RF5 registro | Cada sorteo guarda sello, fuente, Job ID, bits brutos, bits usados y juzgado |
| RF6 cambios de juzgados | Cada activación o desactivación queda con usuario, hora y motivo; alerta si se repite el patrón apagar–sortear–encender en menos de 10 minutos |
| RF7 prevención | Exige justificación y un expediente vinculado que exista y esté en el mismo juzgado; si no, se rechaza y se registra como intento |
| RF8 respaldo | Si IBM no responde, usa un CSPRNG (`secrets`) y lo anota |
| RNF1 verificación | 8 comprobaciones que cualquier tercero puede repetir |
| RNF3 registro íntegro | Registro encadenado por hashes y hash de cierre publicable; no se puede volver a sortear un expediente |

### Cómo ejecutarla (Mac)

```bash
cd ~/qrng-reparto-judicial
source .venv/bin/activate
python3 test_sistema.py   # opcional: 9 pruebas
python3 app.py            # abre http://localhost:8501 en el navegador
```

Para detenerla: `Ctrl + C` en la Terminal. En la barra superior se elige la fuente de bits:

- **IBM Quantum en vivo:** usa la cuenta guardada en esta Mac. Puede haber cola; si pasa la espera máxima, usa el respaldo.
- **Bits IBM obtenidos:** bits reales de ibm_kingston (Job `dch8rs2sm80s73dtdbv0`). Respaldo recomendado para la exposición.
- **Simulador Qiskit.**

| Vista | Qué muestra |
| --- | --- |
| Sorteo | Pasos del sorteo en vivo, juzgado asignado, bits medidos, tríos elegidos y conteo por juzgado |
| Cuántico | Circuito, medición de 8 shots, von Neumann par por par y sesgo real por qubit de ibm_kingston |
| Juzgados | Activar o desactivar juzgados, simular la trampa del caso La Victoria y registrar prevenciones |
| Registro | Registro encadenado, verificación de cualquier sorteo (con simulación de alteración) y alertas |
| El caso | Las tres investigaciones disciplinarias y lo que aporta el sistema |

La pantalla está pensada para laptop o proyector (desde 1280 × 720) sin scroll. En pantallas angostas las columnas se apilan.
El estado de la demo se guarda en `estado/` (no se sube a Git). **Reiniciar demo** lo archiva y empieza de cero.

### Limitaciones del sistema

- Los bits "ya obtenidos" son reales, pero se generaron antes del sello. Sirven como respaldo de la demo; en un sistema real los bits se piden después de sellar, como hace el modo en vivo.
- El registro encadenado detecta cambios y borrados intermedios. Para detectar que se borraron entradas del final, el hash de cierre debe publicarse fuera del sistema.
- El control de usuarios es simulado: no impide que alguien use el usuario de otra persona, como en la Inv. Def. 8927-2022-Lima; solo deja constancia de quién figura en cada acción.

## Estructura

```
qrng_demo.py            generación, von Neumann, pruebas NIST, reparto, registro, trampa
correr_hardware_ibm.py  ejecución en hardware real de IBM Quantum
figuras.py              figuras del artículo
sistema.py              sistema de sorteo (requisitos RF1-RF8, RNF1, RNF3)
cuantico_worker.py      ejecución del circuito en un proceso aparte
app.py, web/            interfaz web
test_sistema.py         pruebas del sistema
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
