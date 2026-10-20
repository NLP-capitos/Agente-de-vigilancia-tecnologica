"""
Arranca el servidor local del LLM (llama-server) con la configuración de config/llm.yaml.

Uso:   python -m vigilancia.servidor_llm          # queda escuchando en http://127.0.0.1:8080
Requisitos: el modelo en models/ y llama.cpp en tools/ (ver config/llm.yaml); ninguno se versiona.
"""
import subprocess

import yaml

from vigilancia.perfiles import RAIZ


def main():
    cfg = yaml.safe_load(open(RAIZ / "config" / "llm.yaml", encoding="utf-8"))
    s, m = cfg["servidor"], cfg["modelo"]
    cmd = [str(RAIZ / s["binario"]), "-m", str(RAIZ / m["archivo"]), "--host", s["host"], "--port", str(s["puerto"]),
           "-c", str(s["contexto"]), "-ngl", str(s["capas_gpu"]), "--jinja"]
    print(" ".join(cmd), flush=True)
    subprocess.run(cmd, check=True)


if __name__ == "__main__":
    main()
