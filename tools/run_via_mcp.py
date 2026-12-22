"""Ejecuta mobile/blender/generate_f1_car.py dentro del Blender ABIERTO usando el
addon MCP for Blender (https://github.com/ahujasid/mcp-for-blender).

El addon escucha en localhost:9876 y acepta comandos JSON; aquí se usa
`execute_code`, el mismo que invoca el servidor MCP (`uvx mcp-for-blender`)
cuando Claude Code controla Blender. Así el modelo se construye en vivo en la
ventana de Blender y además se exporta el GLB para la app.

Uso:  python tools/run_via_mcp.py
Requisito: Blender abierto con el addon activo ("MCP for Blender" -> servidor iniciado).
"""

import json
import socket
from pathlib import Path

HOST, PORT = "127.0.0.1", 9876
TIMEOUT_S = 180
ROOT = Path(__file__).resolve().parent.parent
SCRIPT = ROOT / "mobile" / "blender" / "generate_f1_car.py"


def send(command: dict) -> dict:
    with socket.create_connection((HOST, PORT), timeout=TIMEOUT_S) as sock:
        sock.sendall(json.dumps(command).encode("utf-8"))
        buffer = b""
        while True:
            chunk = sock.recv(65536)
            if not chunk:
                break
            buffer += chunk
            try:
                return json.loads(buffer.decode("utf-8"))
            except json.JSONDecodeError:
                continue  # respuesta incompleta: seguir leyendo
    raise ConnectionError("Blender cerró la conexión sin responder")


def main() -> None:
    # Dentro de exec() no existen __file__ ni __name__ == "__main__": se definen
    # para que el script calcule su carpeta de salida y ejecute main().
    code = (
        f"__file__ = r'{SCRIPT}'\n"
        "__name__ = '__main__'\n"
        + SCRIPT.read_text(encoding="utf-8")
    )
    response = send({"type": "execute_code", "params": {"code": code}})
    if response.get("status") != "success":
        raise SystemExit(f"Error en Blender: {json.dumps(response, ensure_ascii=False)[:2000]}")
    print(response["result"].get("result", "").strip())


if __name__ == "__main__":
    main()
