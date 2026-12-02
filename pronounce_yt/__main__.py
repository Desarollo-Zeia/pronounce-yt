"""Arranca el servidor: python -m pronounce_yt [--port 8765] [--reload]"""

import argparse

import uvicorn


def main() -> None:
    parser = argparse.ArgumentParser(prog="python -m pronounce_yt")
    # 8765 y no 8000, que suele estar ocupado por otros servidores de desarrollo.
    parser.add_argument("--port", type=int, default=8765)
    parser.add_argument("--reload", action="store_true", help="reinicia al cambiar el código (desarrollo)")
    args = parser.parse_args()
    print(f"Abre http://127.0.0.1:{args.port} en el navegador (Ctrl+C para parar).")
    # Solo escucha en 127.0.0.1: la app no queda expuesta a la red.
    uvicorn.run("pronounce_yt.main:app", host="127.0.0.1", port=args.port, reload=args.reload)


if __name__ == "__main__":
    main()
