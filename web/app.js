const $ = s => document.querySelector(s);
const $$ = s => [...document.querySelectorAll(s)];
const api = async (ruta, datos) => {
  const r = await fetch(ruta, datos ? {method: "POST", headers: {"Content-Type": "application/json"}, body: JSON.stringify(datos)} : {});
  const j = await r.json();
  if (!r.ok || j.error) throw new Error(j.error || "error");
  return j;
};
const esperar = ms => new Promise(r => setTimeout(r, ms));
const el = (tag, clase, html) => { const e = document.createElement(tag); if (clase) e.className = clase; if (html != null) e.innerHTML = html; return e; };
const esc = s => String(s ?? "").replace(/[&<>"]/g, c => ({"&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;"}[c]));
const FUENTE = {ibm_vivo: "IBM Quantum", ibm_guardados: "IBM (obtenidos)", simulador: "Simulador", respaldo_csprng: "Respaldo CSPRNG", prevencion: "Prevención"};

let EST = null, PAG = 0, ULTIMO = null;
const ctx = () => ({usuario: $("#usuario").value, fuente: $("#fuente").value, timeout: +$("#espera").value});

function aviso(txt, mal) {
  const t = $("#toast"); t.textContent = txt; t.className = "toast" + (mal ? " mal" : "");
  clearTimeout(t._t); t._t = setTimeout(() => t.classList.add("oculto"), 4200);
}

/* ---------------- navegacion ---------------- */
$$("#menu button").forEach(b => b.onclick = () => {
  $$("#menu button").forEach(x => x.classList.toggle("activo", x === b));
  $$(".vista").forEach(v => v.classList.toggle("activa", v.id === "v-" + b.dataset.vista));
  if (b.dataset.vista === "registro") cargarRegistro();
  if (b.dataset.vista === "cuantico") cargarExperimento();
});
$$("#s-materia button").forEach(b => b.onclick = () => $$("#s-materia button").forEach(x => x.classList.toggle("sel", x === b)));

/* ---------------- estado general ---------------- */
async function refrescar() {
  EST = await api("/api/estado");
  if (!$("#usuario").options.length) EST.usuarios.forEach(u => $("#usuario").add(new Option(u, u)));
  if (!$("#p-jz").options.length) EST.juzgados.forEach(j => $("#p-jz").add(new Option(`${j.id} · ${j.nombre}`, j.id)));
  if (!$("#s-exp").dataset.tocado) $("#s-exp").value = EST.siguiente;
  if (!$("#p-exp").dataset.tocado) $("#p-exp").value = EST.siguiente;
  pintarJuzgados(); pintarUltimos(); pintarToggles(); pintarPie();
}
["#s-exp", "#p-exp"].forEach(s => $(s).addEventListener("input", e => e.target.dataset.tocado = 1));

function pintarJuzgados(gana) {
  const max = Math.max(1, ...EST.juzgados.map(j => j.conteo));
  const c = $("#jz-lista"); c.innerHTML = "";
  EST.juzgados.forEach(j => {
    const d = el("div", "jz" + (j.activo ? "" : " apagado") + (gana === j.id ? " gana" : ""));
    d.innerHTML = `<div class="cod">${j.id}</div><div class="info"><b>${esc(j.nombre)}</b><div class="barra-c"><div style="width:${100 * j.conteo / max}%"></div></div></div><div class="num">${j.conteo}</div>`;
    c.append(d);
  });
}
function pintarUltimos() {
  const c = $("#ultimos"); c.innerHTML = "";
  if (!EST.ultimos.length) return c.append(el("div", "nada", "Sin sorteos todavía"));
  EST.ultimos.slice(0, 5).forEach(u => c.append(el("div", "ult",
    `<span class="h">${u.hora}</span><span class="e">${esc(u.expediente)}</span><span class="f">${FUENTE[u.fuente] || u.fuente}</span><span class="j">${u.juzgado}</span>`)));
}
function pintarPie() {
  $("#e-cadena").innerHTML = EST.cadena_ok ? `<span class="si">● Registro íntegro</span>` : `<span class="no">● Cadena rota en ${EST.cadena_rota}</span>`;
  $("#e-entradas").innerHTML = `<b>${EST.entradas}</b> entradas`;
  $("#e-alertas").innerHTML = `<b>${EST.alertas}</b> alertas`;
  $("#e-intentos").innerHTML = `<b>${EST.intentos}</b> intentos rechazados`;
  $("#e-cierre").innerHTML = `Hash de cierre <code>${EST.cabeza.hash_cierre.slice(0, 12)}…</code>`;
}

/* ---------------- sorteo ---------------- */
function pasos(estados) { // estados: {1:"hecho"|"activo"|"aviso", ...}
  $$("#pasos li").forEach(li => { li.className = estados[li.dataset.p] || ""; });
}
function textoPaso(n, txt) { const li = $(`#pasos li[data-p="${n}"] span`); if (li) li.textContent = txt; }
function reiniciarTextos() {
  [["1", "hash SHA-256"], ["2", "H + medición"], ["3", "von Neumann"], ["4", "muestreo por rechazo"], ["5", "registro encadenado"]].forEach(([n, t]) => textoPaso(n, t));
}

async function seguir(tarea, alPaso) {
  let visto = 0;
  while (true) {
    const t = await api("/api/tarea/" + tarea);
    t.pasos.slice(visto).forEach(alPaso); visto = t.pasos.length;
    if (t.estado === "listo") return t.resultado;
    if (t.estado === "error") throw new Error(t.error);
    await esperar(600);
  }
}

function alPasoSorteo(p) {
  if (p.etapa === "sello") { pasos({1: "hecho", 2: "activo"}); textoPaso(1, p.hash.slice(0, 18) + "…"); textoPaso(2, "pidiendo bits…"); }
  if (p.etapa === "enviado") textoPaso(2, `${p.backend} · en cola`);
  if (p.etapa === "estado_ibm") textoPaso(2, `IBM: ${({QUEUED: "en cola", RUNNING: "ejecutando", DONE: "listo"})[p.estado] || p.estado}`);
  if (p.etapa === "bits") { pasos({1: "hecho", 2: p.aviso ? "aviso" : "hecho", 3: "activo"}); textoPaso(2, `${p.n} bits · ${FUENTE[p.fuente] || p.fuente}`); }
  if (p.etapa === "apagados") $('#t-linea [data-t="1"]').classList.add("on");
  if (p.etapa === "encendidos") $('#t-linea [data-t="3"]').classList.add("on");
}

function pintarResultado(r) {
  ULTIMO = r;
  $("#r-vacio").classList.add("oculto"); $("#r-cuerpo").classList.remove("oculto");
  $("#r-exp").textContent = r.expediente;
  $("#r-jz").textContent = r.juzgado; $("#r-nom").textContent = r.nombre;
  $("#r-jz").style.animation = "none"; void $("#r-jz").offsetWidth; $("#r-jz").style.animation = "";
  $("#r-lista").innerHTML = EST.juzgados.map(j => {
    const dentro = (r.lista || []).includes(j.id);
    return `<div class="${j.id === r.juzgado ? "gana" : dentro ? "" : "fuera"}">${j.id}<small>${j.id === r.juzgado ? "asignado" : dentro ? "participó" : "apagado"}</small></div>`;
  }).join("");
  const chips = [[FUENTE[r.fuente] || r.fuente, r.fuente === "respaldo_csprng" ? "r" : "q"], ["backend", r.backend], ["job", r.job_id], ["hora", r.fecha_hora.slice(11)]];
  $("#r-chips").innerHTML = chips.map(([a, b], i) => i === 0 ? `<span class="chip ${b}"><b>${esc(a)}</b></span>` : `<span class="chip">${a} <code>${esc(b)}</code></span>`).join("");
  $("#r-aviso").classList.toggle("oculto", !r.aviso); $("#r-aviso").textContent = r.aviso || "";
  $("#r-nbits").textContent = `· ${r.brutos} brutos → ${r.limpios} limpios`;
  $("#r-bits").innerHTML = r.shots.flat().map(b => `<div class="bit ${b ? "uno" : ""}">${b}</div>`).join("");
  $("#r-trios").innerHTML = r.trios.map(t => `<span class="trio ${t.descartado ? "" : "elegido"}">${t.bits} <small>=${t.valor}${t.descartado ? "" : " → " + r.juzgado}</small></span>`).join("");
  $("#r-hash").textContent = r.hash_sello;
  textoPaso(3, `${r.limpios} bits limpios`);
  const desc = r.trios.length - 1;
  textoPaso(4, `${r.trios.at(-1).bits} = ${r.trios.at(-1).valor} → ${r.juzgado}${desc ? ` · ${desc} descartado${desc > 1 ? "s" : ""}` : ""}`);
  textoPaso(5, `entrada #${r.n}`);
}

$("#b-sortear").onclick = async () => {
  const b = $("#b-sortear"); b.disabled = true; reiniciarTextos(); pasos({1: "activo"});
  try {
    const materia = $("#s-materia .sel").dataset.v;
    const {tarea} = await api("/api/sortear", {...ctx(), expediente: $("#s-exp").value, materia});
    const r = await seguir(tarea, alPasoSorteo);
    pasos({1: "hecho", 2: r.aviso ? "aviso" : "hecho", 3: "hecho", 4: "hecho", 5: "hecho"});
    pintarResultado(r);
    delete $("#s-exp").dataset.tocado;
    await refrescar(); pintarJuzgados(r.juzgado);
  } catch (e) { pasos({}); reiniciarTextos(); aviso(e.message, true); await refrescar(); }
  b.disabled = false;
};

/* ---------------- cuantico ---------------- */
let DESDE = 0;
$$("[data-medir]").forEach(b => b.onclick = async () => {
  b.disabled = true;
  try {
    const f = b.dataset.medir;
    const r = await api(`/api/medir?fuente=${f}&desde=${DESDE}`); if (f === "ibm_guardados") DESDE += 8;
    $("#m-vacio").classList.add("oculto"); $("#m-cuerpo").classList.remove("oculto");
    $("#m-origen").textContent = r.origen;
    const m = $("#m-matriz"); m.innerHTML = `<div></div>` + [7, 6, 5, 4, 3, 2, 1, 0].map(q => `<div class="eti">q${q}</div>`).join("");
    r.shots.forEach((s, i) => { m.innerHTML += `<div class="eti">shot ${i}</div>` + s.map(b => `<div class="bit ${b ? "uno" : ""}">${b}</div>`).join(""); });
    $("#m-pares").innerHTML = r.pares.map(p => `<div class="par ${p.sale ? "sale" : ""}">${p.par}<small>${p.sale ?? "–"}</small></div>`).join("");
    $("#m-limpios").textContent = r.limpios || "(ninguno)";
  } catch (e) { aviso(e.message, true); }
  b.disabled = false;
});

async function cargarExperimento() {
  if (cargarExperimento.hecho) return;
  try {
    const r = await api("/api/experimento");
    const qs = Object.keys(r.sesgo).sort();
    $("#sesgo").innerHTML = qs.map(q => {
      const v = r.sesgo[q], alto = (v - 46) / 8 * 100, fuerte = Math.abs(v - 50) > 1.5;
      return `<div class="col-s ${fuerte ? "fuerte" : ""}"><span class="v">${v.toFixed(1)}</span><div class="b" style="height:${Math.max(4, alto)}%"></div><span class="q">${q}</span></div>`;
    }).join("");
    $("#sesgo-nota").textContent = r.job ? `% de unos por qubit (eje 46–54 %). Tras von Neumann: ${r.limpio_hw.toFixed(2)} % · job ${r.job}` : "Aún no hay datos de hardware.";
    $("#exp-tabla").innerHTML = `<tr><th>Fuente</th><th>% unos</th><th>Frec.</th><th>Bloq.</th><th>Rachas</th><th>Reparto</th></tr>` +
      r.filas.map(f => `<tr class="${f.fuente.startsWith("Hardware") ? "hw" : ""}"><td>${esc(f.fuente)}</td><td>${f.unos.toFixed(2)}</td>` +
        ["freq", "blq", "run", "chi2"].map(k => `<td class="${f[k] >= .01 ? "ok" : ""}">${f[k].toFixed(3)}</td>`).join("") + `</tr>`).join("");
    cargarExperimento.hecho = true;
  } catch (e) { aviso(e.message, true); }
}

/* ---------------- juzgados ---------------- */
function pintarToggles() {
  const c = $("#toggles"); c.innerHTML = "";
  EST.juzgados.forEach(j => {
    const d = el("div", "tg" + (j.activo ? "" : " off"), `<div class="cod">${j.id}</div><b>${esc(j.nombre)}</b><button class="sw" title="Activar o desactivar"></button>`);
    d.querySelector("button").onclick = async () => {
      try { await api("/api/juzgado", {usuario: $("#usuario").value, juzgado: j.id, motivo: $("#j-motivo").value}); await refrescar(); }
      catch (e) { aviso(e.message, true); }
    };
    c.append(d);
  });
}
$("#b-trampa").onclick = async () => {
  const b = $("#b-trampa"); b.disabled = true;
  $$("#t-linea div").forEach(x => x.classList.remove("on")); $("#t-res").classList.add("oculto");
  try {
    const {tarea} = await api("/api/trampa", ctx());
    const r = await seguir(tarea, p => { alPasoSorteo(p); if (p.etapa === "sello") $('#t-linea [data-t="2"]').classList.add("on"); });
    $$("#t-linea div").forEach(x => x.classList.add("on"));
    $("#t-exp").textContent = r.expediente; $("#t-jz").textContent = r.juzgado;
    $("#t-alertas").innerHTML = r.alertas.slice(0, 3).map(a => `<div class="alerta"><b>${esc(a.regla)}</b>${esc(a.detalle)}</div>`).join("") +
      (r.alertas.length > 3 ? `<div class="alerta"><b>+${r.alertas.length - 3} alertas más</b>ver Registro</div>` : "");
    $("#t-res").classList.remove("oculto");
    await refrescar();
  } catch (e) { aviso(e.message, true); }
  b.disabled = false;
};
$("#b-prev").onclick = async () => {
  const res = $("#p-res");
  try {
    const r = await api("/api/prevencion", {usuario: $("#usuario").value, expediente: $("#p-exp").value, juzgado: $("#p-jz").value,
      vinculado: $("#p-vin").value, justificacion: $("#p-jus").value});
    res.className = "p-res si"; res.innerHTML = `✓ <b>${esc(r.expediente)} → ${r.juzgado}</b> · ${esc(r.nombre)}`;
    delete $("#p-exp").dataset.tocado;
  } catch (e) { res.className = "p-res no"; res.innerHTML = `✕ <b>Rechazada</b> · ${esc(e.message)}`; }
  await refrescar();
};

/* ---------------- registro ---------------- */
async function cargarRegistro() {
  try {
    const r = await api("/api/registro?pagina=" + PAG);
    $("#pag").textContent = `${r.pagina + 1} / ${r.paginas}`;
    $("#reg-tabla").innerHTML = `<tr><th>#</th><th>Hora</th><th>Tipo</th><th>Ref.</th><th>Juzg.</th><th>Hash</th></tr>` +
      (r.filas.length ? r.filas.map(f => `<tr><td>${f.n}</td><td>${f.hora}</td><td><span class="tp tp-${f.tipo}">${f.tipo.replace("_", " ")}</span></td><td class="t">${esc(f.ref)}</td><td>${f.juzgado}</td><td><code>${f.hash}…</code></td></tr>`).join("")
        : `<tr><td colspan="6" class="nada">Registro vacío</td></tr>`);
    const sel = $("#v-sel"), previo = sel.value; sel.innerHTML = "";
    r.sorteos.forEach(s => sel.add(new Option(`#${s.n} · ${s.expediente} → ${s.juzgado}`, s.n)));
    if (previo && [...sel.options].some(o => o.value === previo)) sel.value = previo;
    await verificar(); await cargarEventos(); pintarIntegridad();
  } catch (e) { aviso(e.message, true); }
}
$("#pag-ant").onclick = () => { PAG = Math.max(0, PAG - 1); cargarRegistro(); };
$("#pag-sig").onclick = () => { PAG++; cargarRegistro().then(() => { if ($("#reg-tabla").textContent.includes("vacío") && PAG) { PAG--; cargarRegistro(); } }); };
$("#v-sel").onchange = verificar; $("#v-alt").onchange = verificar;

async function verificar() {
  const n = $("#v-sel").value;
  if (!n) { $("#v-veredicto").className = "veredicto"; $("#v-veredicto").textContent = "Aún no hay sorteos"; $("#v-checks").innerHTML = ""; return; }
  const r = await api(`/api/verificar?n=${n}&alterar=${$("#v-alt").checked ? 1 : 0}`);
  $("#v-veredicto").className = "veredicto " + (r.valido ? "si" : "no");
  $("#v-veredicto").textContent = r.valido ? "✓ Sorteo válido" : "✕ Sorteo manipulado";
  $("#v-checks").innerHTML = r.checks.map(c => {
    const ad = !c.ok && c.nombre.startsWith("Participaron");
    return `<li class="${c.ok ? "" : ad ? "ad" : "no"}" title="${esc(c.detalle)}"><i>${c.ok ? "✓" : ad ? "!" : "✕"}</i><span>${esc(c.nombre)}</span></li>`;
  }).join("");
}
async function cargarEventos() {
  const ev = await api("/api/eventos");
  $("#eventos").innerHTML = ev.length ? ev.slice(0, 6).map(e => `<div class="ev ${e.clase}"><b>${e.hora} · ${esc(e.titulo)}</b><span title="${esc(e.texto)}">${esc(e.texto)}</span></div>`).join("")
    : `<div class="nada">Sin alertas ni intentos</div>`;
}
function pintarIntegridad() {
  const c = EST.cierre;
  $("#integridad").innerHTML =
    `<div class="ind ${EST.cadena_ok ? "si" : "no"}"><b>${EST.cadena_ok ? "✓" : "✕"}</b><small>cadena de hashes</small></div>` +
    `<div class="ind ${!c ? "" : c.ok ? "si" : "no"}"><b>${!c ? "—" : c.ok ? "✓" : "✕"}</b><small>${c ? `cierre ${c.publicado.slice(11)} (${c.entradas})` : "sin cierre publicado"}</small></div>` +
    `<div class="ind"><b>${EST.alertas}</b><small>alertas</small></div><div class="ind"><b>${EST.intentos}</b><small>intentos rechazados</small></div>`;
}
$("#b-cierre").onclick = async () => { await api("/api/cierre", {}); await refrescar(); pintarIntegridad(); aviso("Hash de cierre publicado"); };

$("#b-reiniciar").onclick = async () => {
  if (!confirm("¿Reiniciar la demo? El registro actual se guarda como respaldo.")) return;
  await api("/api/reiniciar", {}); ULTIMO = null; PAG = 0;
  $("#r-cuerpo").classList.add("oculto"); $("#r-vacio").classList.remove("oculto"); pasos({}); reiniciarTextos();
  $("#t-res").classList.add("oculto"); $("#p-res").classList.add("oculto");
  ["#s-exp", "#p-exp"].forEach(s => delete $(s).dataset.tocado);
  await refrescar(); cargarRegistro();
};

refrescar().catch(e => aviso(e.message, true));
