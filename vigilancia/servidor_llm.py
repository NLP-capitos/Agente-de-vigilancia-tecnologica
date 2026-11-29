"""Arranca el servidor local del LLM (llama-server) con la configuración de config/llm.yaml.

Uso:   python -m vigilancia.servidor_llm                      # modelo por defecto (Qwen2.5-7B), en http://127.0.0.1:8080
       python -m vigilancia.servidor_llm --modelo qwen3-8b    # otro modelo de `modelos`
       python -m vigilancia.servidor_llm --modelo qwen3-8b --capas-gpu 18   # para medir la VRAM con otras capas
Requisitos: el modelo en models/ y llama.cpp en tools/ (ver config/llm.yaml); ninguno se versiona.
El servidor se anuncia con el nombre del modelo (--alias), que es lo que el agente verifica antes de correr.
"""
import argparse
import subprocess

import yaml

from vigilancia.perfiles import RAIZ


def main():
    """Arranca llama-server con el modelo pedido (--modelo) y se queda esperando hasta que se cierre.

    Antes imprime el comando. El alias del servidor es la clave del modelo, que el agente verifica antes de llamarlo.

    Raises:
        subprocess.CalledProcessError: si llama-server termina con un código de error.
    """
    cfg = yaml.safe_load(open(RAIZ / "config" / "llm.yaml", encoding="utf-8"))
    ap = argparse.ArgumentParser()
    ap.add_argument("--modelo", choices=list(cfg["modelos"]), default=cfg["por_defecto"],
                    help=f"clave de `modelos` en config/llm.yaml (por defecto {cfg['por_defecto']})")
    ap.add_argument("--capas-gpu", type=int, help="capas en la GPU (por defecto, las de config/llm.yaml)")
    args = ap.parse_args()
    s, m = cfg["servidor"], cfg["modelos"][args.modelo]
    cmd = [str(RAIZ / s["binario"]), "-m", str(RAIZ / m["archivo"]), "--alias", args.modelo,
           "--host", s["host"], "--port", str(s["puerto"]), "-c", str(s["contexto"]),
           "-ngl", str(args.capas_gpu or m["capas_gpu"]), "--jinja", *map(str, m.get("argumentos", []))]
    print(" ".join(cmd), flush=True)
    subprocess.run(cmd, check=True)


if __name__ == "__main__":
    main()
