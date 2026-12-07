"""El registro debe terminar los procesos hijos al cerrar."""
import sys
import time

from ia.codigo import procesos


def test_ejecutar_captura_salida():
    Resultado = procesos.Ejecutar(
        [sys.executable, "-c", "print('ok')"], timeout=10)
    assert Resultado.returncode == 0
    assert "ok" in Resultado.stdout


def test_cerrar_todos_termina_hijo():
    Proceso = procesos.subprocess.Popen(
        [sys.executable, "-c", "import time; time.sleep(30)"],
        start_new_session=True)
    procesos.Registrar(Proceso, Grupo=True)
    procesos.CerrarTodos()
    assert Proceso.poll() is not None
