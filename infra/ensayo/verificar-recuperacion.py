"""Ensayo local desechable de pg_dump/pg_restore, sin acceso a bases remotas.

Uso: python infra/ensayo/verificar-recuperacion.py --pg-bin /ruta/bin
Ejecutar como usuario no root con las dependencias de backend instaladas.
"""
import argparse
import hashlib
import json
import os
from pathlib import Path
import secrets
import socket
import subprocess
import sys
import tempfile
import time

parser = argparse.ArgumentParser()
parser.add_argument("--pg-bin", type=Path, required=True)
args = parser.parse_args()
backend = Path(__file__).resolve().parents[2] / "backend"
env = {k: v for k, v in os.environ.items()
       if not k.startswith(("PG", "DJANGO", "DATABASE", "RFM_", "CORS", "CSRF"))}
env.update(DJANGO_DEBUG="True", DJANGO_SETTINGS_MODULE="config.settings", PYTHON_DOTENV_DISABLED="1",
           RFM_MENSAJERIA_ASISTIDA="False", RFM_PASE_ENSAYO="True")

seed = """
import django
django.setup()
from datetime import timedelta, time
from django.contrib.auth import get_user_model
from django.db import connection
from django.utils import timezone
from operaciones import services as svc, revision
from operaciones.models import Jornada
assert connection.settings_dict['HOST']=='127.0.0.1'
assert connection.settings_dict['NAME']=='rfm_original'
u=get_user_model().objects.create_user('admin-recuperacion-ficticio',is_staff=True)
hoy=timezone.localdate()
fecha=hoy+timedelta(days=1)
j=svc.configurar(fecha,u,250,'Especial')
m,_=svc.capturar(dict(cuenta='Pichincha',referencia='RECUPERACION-FICTICIA',
    pagador='Ensayo ficticio',fecha=hoy,valor=15000),u)
svc.verificar(m.id,u)
r=svc.aplicar(fecha,m.id,u,grupo=dict(grupo='Grupo ficticio',responsable='Ficticio',
    personas=17,menu='Cena',tarifa=2100,hora=time(19,30)))['reserva_id']
svc.editar(fecha,r,u,1,dict(identificacion='0000000000',nombres_factura='Ficticio',
    direccion_factura='Simulada',telefono_factura='000',correo_factura='ejemplo@example.test'))
svc.gasto(fecha,u,'DJ','DJ ficticio',12000)
svc.cerrar(fecha,u)
svc.conciliar(fecha,u,True,'Ensayo de recuperación',revision.estado_revision(Jornada.objects.get(pk=j.pk))['huella_revision'])
"""
snapshot = """
import json, django
django.setup()
from django.db import connection
from operaciones.models import Jornada, Reserva, Aplicacion, Movimiento, Gasto, Registro, Aviso, PaseDigital
from operaciones.revision import estado_revision
from operaciones.selectors import periodo
assert connection.settings_dict['HOST']=='127.0.0.1'
assert connection.settings_dict['NAME'] in {'rfm_original','rfm_restaurada'}
j=Jornada.objects.get()
r=Reserva.objects.get()
p=PaseDigital.objects.get()
d=estado_revision(j)
assert d['conciliada'] and r.total==35700 and Aplicacion.objects.get().movimiento.valor==15000
data=dict(counts={m.__name__:m.objects.count() for m in [Jornada,Reserva,Aplicacion,Movimiento,Gasto,Registro,Aviso,PaseDigital]},
    codigo=str(r.codigo),pase_codigo=str(p.codigo),huella=d['huella_revision'],
    cocina_cerrada=bool(j.cierre),version=r.version,finanzas=periodo(j.fecha,j.fecha))
print(json.dumps(data,sort_keys=True))
"""
with tempfile.TemporaryDirectory(prefix="rfm-recuperacion-local-") as temp:
    root = Path(temp)
    data = root / "pg"
    user = "rfm_lab"
    password = secrets.token_urlsafe(32)
    pwfile = root / "pw"
    pwfile.write_text(password+"\n")
    pwfile.chmod(0o600)
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
    def pg(command, *params, visible=False):
        return subprocess.run([str(args.pg_bin / command), *map(str, params)],
                              check=True, env=env, stdout=None if visible else subprocess.DEVNULL)
    def django_cmd(db, command, capture=False):
        local = {**env, "DATABASE_URL":f"postgresql://{user}:{password}@127.0.0.1:{port}/{db}"}
        result = subprocess.run([sys.executable, *command], cwd=backend, env=local, check=True,
                                text=True, stdout=subprocess.PIPE if capture else subprocess.DEVNULL)
        return result.stdout
    pg("initdb", "-D", data, "--no-locale", "--encoding=UTF8", "--auth=scram-sha-256",
       "-U", user, "--pwfile", pwfile)
    pwfile.unlink()
    with (data / "postgresql.conf").open("a") as conf:
        conf.write(f"\nport={port}\nlisten_addresses='127.0.0.1'\nunix_socket_directories=''\n")
    pg("pg_ctl","-D",data,"-l",root/"pg.log","-w","start")
    try:
        env.update(PGHOST="127.0.0.1",PGPORT=str(port),PGUSER=user,PGPASSWORD=password)
        for name in ("rfm_original","rfm_restaurada"):
            pg("createdb",name)
        django_cmd("rfm_original",["manage.py","migrate","--noinput"])
        django_cmd("rfm_original",["-c",seed])
        before=json.loads(django_cmd("rfm_original",["-c",snapshot],True))
        archive=root/"backup.dump"
        started=time.monotonic()
        pg("pg_dump","-Fc","--no-owner","--no-acl","-f",archive,"rfm_original")
        dump_elapsed=time.monotonic()-started
        started=time.monotonic()
        pg("pg_restore","--no-owner","--no-acl","--exit-on-error","-d","rfm_restaurada",archive)
        restore_elapsed=time.monotonic()-started
        after=json.loads(django_cmd("rfm_restaurada",["-c",snapshot],True))
        assert before==after, "La restauración no conserva los registros y totales"
        print(json.dumps({"resultado":"idéntico","duracion_copia_seg":round(dump_elapsed,3),
            "duracion_restauracion_seg":round(restore_elapsed,3),"bytes":archive.stat().st_size,
            "sha256":hashlib.sha256(archive.read_bytes()).hexdigest(),
            "registros":after["counts"],"cocina_cerrada":after["cocina_cerrada"],
            "finanzas":after["finanzas"]},ensure_ascii=False,indent=2))
    finally:
        pg("pg_ctl","-D",data,"-m","fast","-w","stop")
