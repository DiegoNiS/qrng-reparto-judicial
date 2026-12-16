import json, os, matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import sys; sys.path.insert(0, os.path.dirname(__file__))
from qrng_demo import circuito
B = os.path.dirname(os.path.abspath(__file__)); F = os.path.join(B, "figuras")
R = json.load(open(os.path.join(B, "resultados", "resumen.json")))
plt.rcParams.update({"font.family": "DejaVu Sans", "font.size": 9, "axes.edgecolor": "#666666",
    "axes.labelcolor": "#191919", "xtick.color": "#666666", "ytick.color": "#666666",
    "axes.spines.top": False, "axes.spines.right": False})
FUENTES = [("simulador_aer", "Simulador Aer (ideal)", "#257de0", ""),
           ("simulador_ruido", "Simulador con ruido", "#f47230", "///"),
           ("prng_python", "PRNG Python", "#00b894", "...")]
if "hardware_ibm" in R:
    FUENTES.insert(2, ("hardware_ibm", "Hardware IBM", "#f2a600", "xx"))

# Fig. circuito
fig = circuito().draw("mpl", style="bw", fold=-1)
fig.savefig(os.path.join(F, "fig3_circuito.png"), dpi=300, bbox_inches="tight")

def barras(ax, cats, series, esperado, ylabel):
    n = len(series); w = 0.8 / n
    for i, (nombre, col, hatch, vals) in enumerate(series):
        xs = [c + (i - (n - 1) / 2) * w for c in range(len(cats))]
        ax.bar(xs, vals, w * 0.92, color=col, hatch=hatch, edgecolor="white", linewidth=0.6, label=nombre)
    ax.axhline(esperado, color="#191919", ls="--", lw=1)
    ax.set_xticks(range(len(cats))); ax.set_xticklabels(cats); ax.set_ylabel(ylabel)
    ax.grid(axis="y", color="#e6e6e6", lw=0.6); ax.set_axisbelow(True)

# Fig. histograma de 0 y 1 (brutos y limpios)
fig, axs = plt.subplots(1, 2, figsize=(7, 2.8), sharey=True)
for ax, tipo, titulo in [(axs[0], "brutos", "(a) Bits brutos"), (axs[1], "limpios", "(b) Bits tras von Neumann")]:
    ser = []
    for k, nom, col, h in FUENTES:
        r = R[k]; n = r[tipo]; u = r["unos_brutos_pct" if tipo == "brutos" else "unos_limpios_pct"]
        ser.append((nom, col, h, [100 - u, u]))
    barras(ax, ["0", "1"], ser, 50, "Porcentaje de bits (%)")
    ax.set_ylim(40, 55); ax.set_title(titulo, fontsize=9)
axs[1].legend(loc="upper center", bbox_to_anchor=(-0.05, -0.15), ncol=len(FUENTES), frameon=False)
fig.savefig(os.path.join(F, "fig4_histograma_bits.png"), dpi=300, bbox_inches="tight")

# Fig. reparto por juzgado
fig, ax = plt.subplots(figsize=(7, 2.8))
J = ["J1", "J2", "J3", "J4", "J5"]
barras(ax, J, [(nom + f" (p = {R[k]['p_chi2']:.3f})", col, h, [R[k]["conteo"][j] for j in J]) for k, nom, col, h in FUENTES],
       100, "Expedientes asignados")
ax.set_ylim(0, 140)
ax.legend(loc="upper center", bbox_to_anchor=(0.5, -0.12), ncol=len(FUENTES), frameon=False)
fig.savefig(os.path.join(F, "fig5_reparto_juzgados.png"), dpi=300, bbox_inches="tight")
print("ok")
