"""fetch_attack.py — Descarga MITRE ATT&CK for ICS (STIX 2.1), versión fija, para analysis_kb.py.

FUENTE
  Conjunto : MITRE ATT&CK for ICS, colección STIX en github.com/mitre-attack/attack-stix-data
  Versión  : 19.2 (modificada 2026-08-05), verificada el 6/10/2026 en index.json del repositorio
  URL      : https://raw.githubusercontent.com/mitre-attack/attack-stix-data/master/ics-attack/ics-attack-19.2.json
  Licencia : aviso incluido en el propio archivo (marking-definition):
             "Copyright 2015-2026, The MITRE Corporation. MITRE ATT&CK and ATT&CK are registered
             trademarks of The MITRE Corporation." Términos de uso: https://attack.mitre.org/resources/legal-and-branding/terms-of-use/
             [VERIFICAR la URL de términos de uso en el navegador]
  SHA-256  : 08b83d2cea6b6d6752468ef0e62e2ab2a53c9443ef72c439ecccb07ab9e89da9
  Contenido verificado: 97 técnicas, 52 mitigaciones, 12 tácticas (objetos vigentes).

Uso:  python fetch_attack.py   ->  data/ics-attack.json  (nombre que espera analysis_kb.py)
Si el SHA-256 de lo descargado no coincide, se detiene con un error y no guarda el archivo.
"""
import hashlib, os, sys
import requests

URL = "https://raw.githubusercontent.com/mitre-attack/attack-stix-data/master/ics-attack/ics-attack-19.2.json"
SHA256 = "08b83d2cea6b6d6752468ef0e62e2ab2a53c9443ef72c439ecccb07ab9e89da9"
OUT = os.path.join("data", "ics-attack.json")

os.makedirs("data", exist_ok=True)
r = requests.get(URL, timeout=120)
r.raise_for_status()
got = hashlib.sha256(r.content).hexdigest()
if got != SHA256:
    sys.exit(f"ERROR: SHA-256 distinto.\n esperado {SHA256}\n obtenido {got}")
with open(OUT, "wb") as f:
    f.write(r.content)
print(f"ATT&CK for ICS 19.2 guardado en {OUT} (SHA-256 verificado)")
