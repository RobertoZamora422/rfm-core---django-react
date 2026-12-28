"""Levanta un ensayo local independiente. Solo datos ficticios; HTTP de red privada."""
import argparse
import getpass
import ipaddress
import os
from pathlib import Path
import secrets
import shutil
import subprocess
import sys

root = Path(__file__).resolve().parents[2]
parser=argparse.ArgumentParser(description=__doc__)
parser.add_argument("--host", default="127.0.0.1", help="IP privada de este computador si se va a ensayar desde el celular.")
parser.add_argument("--port", default=8765, type=int)
parser.add_argument("--no-build", action="store_true", help="Usar el frontend de ensayo ya compilado.")
args=parser.parse_args()
ip=ipaddress.ip_address(args.host)
if ip.version!=4 or not (ip.is_loopback or any(ip in ipaddress.ip_network(r) for r in ["10.0.0.0/8","172.16.0.0/12","192.168.0.0/16"])):
    raise SystemExit("Usa 127.0.0.1 o una dirección IPv4 de red privada. No abrir a Internet.")

env={k:v for k,v in os.environ.items() if not k.startswith(("DJANGO_","DATABASE_","CORS_","CSRF_","RFM_ENSAYO_","VITE_","THROTTLE_"))}
env.pop("DATABASE_URL",None)
env.update(RFM_ENSAYO_MODE="local", RFM_ENSAYO_HOST=args.host, RFM_ENSAYO_SECRET=secrets.token_urlsafe(50),
           DJANGO_SETTINGS_MODULE="config.settings_ensayo",PYTHON_DOTENV_DISABLED="1",VITE_API_BASE_URL="/api")
npm=shutil.which("npm")
if not npm:
    raise SystemExit("Instala Node.js y npm para compilar la interfaz.")
def run(*cmd,cwd=root/"backend",extra=None):
    subprocess.run([str(x) for x in cmd],cwd=cwd,env={**env,**(extra or {})},check=True)
if not args.no_build:
    run(npm,"ci",cwd=root/"frontend")
    run(npm,"run","build","--","--mode","ensayo",cwd=root/"frontend")
run(sys.executable,"manage.py","migrate","--noinput")
run(sys.executable,"manage.py","collectstatic","--noinput")
if not os.environ.get("RFM_ENSAYO_ADMIN_PASSWORD"):
    password=getpass.getpass("Contraseña de prueba para ensayo-admin (solo se usa al crear la cuenta): ")
else:
    password=os.environ["RFM_ENSAYO_ADMIN_PASSWORD"]
if len(password)<12:
    raise SystemExit("Usa al menos 12 caracteres para la contraseña de ensayo.")
run(sys.executable,"manage.py","create_admin_from_env",extra={"DJANGO_SUPERUSER_USERNAME":"ensayo-admin","DJANGO_SUPERUSER_PASSWORD":password})
del password
print(f"Entorno independiente: http://{args.host}:{args.port}/operaciones/",flush=True)
print("Usa exclusivamente datos ficticios. Ctrl+C detiene el servidor.",flush=True)
run(sys.executable,"manage.py","runserver",f"{args.host}:{args.port}","--noreload")
