"""Pruebas del sistema de sorteo (no usan IBM en vivo).  Ejecutar:  python3 test_sistema.py"""
import json, os, tempfile
from datetime import datetime, timedelta

import sistema
from sistema import JUZGADOS, ModuloSorteo


class Reloj:
    def __init__(self):
        self.t = datetime(2026, 12, 16, 9, 0, 0)

    def __call__(self):
        return self.t

    def avanzar(self, s):
        self.t += timedelta(seconds=s)


def nuevo():
    d = tempfile.mkdtemp()
    sistema.ESTADO = d
    r = Reloj()
    return ModuloSorteo(os.path.join(d, "registro.jsonl"), reloj=r), r


def todo_ok(checks, ignorar=("Participaron todos los juzgados del padrón",)):
    return all(ok for nombre, ok, _ in checks if nombre not in ignorar)


def test_sorteo_honesto_y_verificable():
    m, r = nuevo()
    for i in range(20):
        r.avanzar(60)
        e = m.sortear(f"EXP-{i:04d}", "civil", "mesa_partes_1", "simulador")
        assert e["juzgado"] in JUZGADOS
        assert todo_ok(m.verificar_sorteo(e["n"])), m.verificar_sorteo(e["n"])
    assert m.reg.verificar_cadena() == (True, None)
    assert not m.alertas()


def test_sello_antes_de_los_bits():
    m, r = nuevo()
    e = m.sortear("EXP-1", "civil", "u", "simulador")
    assert m.reg.entradas[e["sello_n"] - 1]["tipo"] == "sello" and e["sello_n"] < e["n"]


def test_no_se_puede_volver_a_sortear():
    m, r = nuevo()
    m.sortear("EXP-1", "civil", "u", "simulador")
    try:
        m.sortear("EXP-1", "civil", "u", "simulador"); assert False
    except ValueError:
        pass
    assert m.reg.entradas[-1]["tipo"] == "intento_rechazado"


def test_trampa_la_victoria_genera_alerta():
    m, r = nuevo()
    for j in ["J2", "J3", "J4", "J5"]:
        m.cambiar_juzgado(j, False, "mesa_partes_2", "prueba de turno"); r.avanzar(2)
    e = m.sortear("EXP-9", "civil", "mesa_partes_2", "simulador")
    assert e["juzgado"] == "J1"
    r.avanzar(30)
    for j in ["J2", "J3", "J4", "J5"]:
        m.cambiar_juzgado(j, True, "mesa_partes_2", "fin de prueba"); r.avanzar(2)
    reglas = [a["regla"] for a in m.alertas()]
    assert "lista-reducida" in reglas and reglas.count("apagar-sortear-encender") == 4
    chk = dict((n, ok) for n, ok, _ in m.verificar_sorteo(e["n"]))
    assert chk["Participaron todos los juzgados del padrón"] is False


def test_apagado_legitimo_largo_no_es_patron():
    m, r = nuevo()
    m.cambiar_juzgado("J3", False, "admin", "vacaciones del juez")
    r.avanzar(60)
    m.sortear("EXP-1", "civil", "u", "simulador")
    r.avanzar(3 * 3600)
    m.cambiar_juzgado("J3", True, "admin", "retorno del juez")
    assert [a["regla"] for a in m.alertas()] == ["lista-reducida"]


def test_prevencion():
    m, r = nuevo()
    base = m.sortear("EXP-100", "civil", "u", "simulador")
    j = base["juzgado"]
    otro = next(x for x in JUZGADOS if x != j)
    m.registrar_prevencion("EXP-101", "civil", j, "EXP-100", "Demanda conexa con el EXP-100, mismas partes.", "u")
    for args in [("EXP-102", "civil", otro, "EXP-100", "Demanda conexa con el EXP-100, mismas partes.", "u"),
                 ("EXP-103", "civil", j, "EXP-999", "Demanda conexa con un expediente inexistente.", "u"),
                 ("EXP-104", "civil", j, "EXP-100", "corta", "u")]:
        try:
            m.registrar_prevencion(*args); assert False, args
        except ValueError:
            pass
    assert sum(e["tipo"] == "intento_rechazado" for e in m.reg.entradas) == 3


def test_respaldo_csprng_si_ibm_falla():
    m, r = nuevo()
    def falla(*a, **k):
        raise sistema.FuenteNoDisponible("sin conexion")
    orig = sistema.bits_ibm_vivo; sistema.bits_ibm_vivo = falla
    try:
        e = m.sortear("EXP-1", "civil", "u", "ibm_vivo")
    finally:
        sistema.bits_ibm_vivo = orig
    assert e["fuente"] == "respaldo_csprng" and e["aviso"]
    assert todo_ok(m.verificar_sorteo(e["n"]))


def test_bits_ibm_guardados():
    m, r = nuevo()
    a = m.sortear("EXP-1", "civil", "u", "ibm_guardados"); b = m.sortear("EXP-2", "civil", "u", "ibm_guardados")
    assert a["fuente"] == "ibm_guardados" and a["meta_bits"]["shot_inicio"] != b["meta_bits"]["shot_inicio"]
    assert todo_ok(m.verificar_sorteo(a["n"]))


def test_alterar_registro_se_detecta():
    m, r = nuevo()
    e = m.sortear("EXP-1", "civil", "u", "simulador")
    copia = json.loads(json.dumps(m.reg.entradas))
    copia[e["n"] - 1]["juzgado"] = "J1" if e["juzgado"] != "J1" else "J2"
    assert m.reg.verificar_cadena(copia)[0] is False
    assert not todo_ok(m.verificar_sorteo(e["n"], copia))
    # borrar una entrada intermedia rompe la cadena
    m.sortear("EXP-2", "civil", "u", "simulador")
    ent = json.loads(json.dumps(m.reg.entradas))
    assert m.reg.verificar_cadena(ent[:1] + ent[2:])[0] is False
    # borrar entradas del final no rompe la cadena, pero si se detecta contra el hash de cierre publicado
    cierre = m.reg.cabeza()
    truncada = ent[:-2]
    assert m.reg.verificar_cadena(truncada)[0] is True
    assert m.reg.verificar_contra_cierre(cierre, truncada) is False
    assert m.reg.verificar_contra_cierre(cierre) is True


if __name__ == "__main__":
    fallos = 0
    for nombre, f in list(globals().items()):
        if nombre.startswith("test_"):
            try:
                f(); print("OK   ", nombre)
            except Exception as ex:
                fallos += 1; print("FALLA", nombre, "->", repr(ex))
    print("\nTodas las pruebas pasaron" if not fallos else f"\n{fallos} prueba(s) fallaron")
    raise SystemExit(1 if fallos else 0)
