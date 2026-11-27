# Compilar Venus

PyInstaller no compila para otro sistema: hay que compilar **en Linux** y **en Windows** por separado, cada uno con su Python.

## Requisitos

- Python 3.14 o superior, con Tkinter (en Windows viene en el instalador oficial).
- Internet la primera vez: el script crea un entorno de compilación e instala dependencias + PyInstaller.

## Linux

```bash
cd app
chmod +x compilar.sh
./compilar.sh
```

Resultado: `app/dist/Venus` (un único ejecutable).

## Windows

```powershell
cd C:\Users\TU_USUARIO\Documents\venus\app
.\compilar.ps1
```

Resultado: `app\dist\Venus.exe`.

- No copies el `.venv` de Linux: el script crea `.venv-compilar` en Windows y ahí instala todo.
- Si PowerShell bloquea el script:
  `powershell -ExecutionPolicy Bypass -File .\compilar.ps1`
- El `.exe` no va firmado; SmartScreen puede pedir confirmación.

## Qué se empaqueta

- Código: `ia/`, `venus/`, `Venus.py`.
- `ia/prompts` (prompts especiales, inglés, terminal y catálogo).
- `ia/codigo/captura_screencast.py` y `captura_wayland.py` (helper del portal de captura en Linux).
- Icono `venus.ico` (lo usa Windows para el `.exe`).

Los datos del usuario **no** se empaquetan: viven en `~/.venus` (Linux) o `%USERPROFILE%\.venus` (Windows) y se crean al ejecutar.

## Depurar

Si el ejecutable se cierra sin mostrar nada:

- Linux: `VENUS_CONSOLA=1 ./compilar.sh` y luego `./dist/Venus` desde la terminal.
- Windows: `$env:VENUS_CONSOLA="1"; .\compilar.ps1` y luego `dist\Venus.exe` desde PowerShell.
- El log queda en `~/.venus/venus.log` (`%USERPROFILE%\.venus\venus.log` en Windows).

## Notas

- El build de Linux no sirve en Windows y viceversa.
- En Linux/Wayland la captura usa el portal de GNOME: el helper se lanza con `/usr/bin/python3` y necesita `python3-gi` y GStreamer instalados en el sistema.
- En Windows la captura usa Pillow (`ImageGrab`) y el ratón/teclado usa `user32` (`SetCursorPos`, `mouse_event`, `SendInput`).
- El antivirus puede tardar en analizar el `.exe` la primera vez.
