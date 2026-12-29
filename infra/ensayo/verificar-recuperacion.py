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
parser.add_argument("--cifrado", action="store_true", help="Ensayar la copia cifrada con un certificado desechable.")
args = parser.parse_args()
backend = Path(__file__).resolve().parents[2] / "backend"
env = {k: v for k, v in os.environ.items()
       if not k.startswith(("PG", "DJANGO", "DATABASE", "RFM_", "CORS", "CSRF"))}
env.update(DJANGO_DEBUG="True", DJANGO_SETTINGS_MODULE="config.settings", PYTHON_DOTENV_DISABLED="1",
           RFM_OPERACIONES_HABILITADO="True", RFM_MENSAJERIA_ASISTIDA="False", RFM_PASE_ENSAYO="True")

seed = """
import django
django.setup()
from datetime import timedelta, time
from django.contrib.auth import get_user_model
from django.db import connection
from django.utils import timezone
from operaciones import services as svc, revision, cortes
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
cortes.registrar(fecha,u,cortes.instantanea(Jornada.objects.get(pk=j.pk))['huella'],'Corte ficticio recuperable',True)
"""
snapshot = """
import json, django
django.setup()
from django.db import connection
from operaciones.models import Jornada, Reserva, Aplicacion, Movimiento, Gasto, Registro, Aviso, PaseDigital, CorteJornada
from operaciones.revision import estado_revision
from operaciones.selectors import periodo
from operaciones.cortes import instantanea
assert connection.settings_dict['HOST']=='127.0.0.1'
assert connection.settings_dict['NAME'] in {'rfm_original','rfm_restaurada'}
j=Jornada.objects.get()
r=Reserva.objects.get()
p=PaseDigital.objects.get()
c=CorteJornada.objects.get()
assert instantanea(j)['huella']==c.huella
d=estado_revision(j)
assert d['conciliada'] and r.total==35700 and Aplicacion.objects.get().movimiento.valor==15000
data=dict(counts={m.__name__:m.objects.count() for m in [Jornada,Reserva,Aplicacion,Movimiento,Gasto,Registro,Aviso,PaseDigital,CorteJornada]},
    codigo=str(r.codigo),pase_codigo=str(p.codigo),huella=d['huella_revision'],corte_huella=c.huella,corte_datos=c.datos,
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
        archive=root/("backup.dump.cms" if args.cifrado else "backup.dump")
        started=time.monotonic()
        if args.cifrado:
            # La clave sin contraseña es EXCLUSIVAMENTE temporal, para
            # un ensayo sin datos reales. No es una recomendación de custodia.
            key,cert=root/"key.pem",root/"cert.pem"
            subprocess.run(["openssl","req","-x509","-newkey","rsa:3072","-noenc","-sha256","-days","1",
                "-subj","/CN=RFM Ensayo Ficticio","-keyout",str(key),"-out",str(cert)],
                check=True,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
            fingerprint=hashlib.sha256(subprocess.check_output(["openssl","x509","-in",str(cert),"-outform","DER"])).hexdigest()
            cmd=[sys.executable,str(Path(__file__).with_name("respaldo-cifrado.py")),
                "--pg-bin",str(args.pg_bin),"--certificado",str(cert),"--huella",fingerprint,
                "--host-esperado","127.0.0.1","--base-esperada","rfm_original","--salida",str(archive)]
            local={**env,"PGDATABASE":"rfm_original"}
            # Comprobar que un origen no autorizado se rechaza sin crear archivos.
            wrong=subprocess.run(cmd,env={**local,"PGDATABASE":"otra_base"},stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
            assert wrong.returncode!=0 and not archive.exists()
            resultado=json.loads(subprocess.check_output(cmd,env=local,text=True))
            assert resultado["sha256"]==hashlib.sha256(archive.read_bytes()).hexdigest()
            repeat=subprocess.run(cmd,env=local,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
            assert repeat.returncode!=0
        else:
            pg("pg_dump","-Fc","--no-owner","--no-acl","-f",archive,"rfm_original")
        dump_elapsed=time.monotonic()-started
        started=time.monotonic()
        if args.cifrado:
            # Autenticar TODO el cifrado antes de permitir restaurar.
            # El texto claro existe solo en el directorio temporal 0700.
            plain=root/"autenticado.dump"
            decrypt=["openssl","cms","-decrypt","-binary","-inform","DER",
                     "-recip",str(cert),"-inkey",str(key)]
            with plain.open("xb") as f:
                plain.chmod(0o600)
                subprocess.run([*decrypt,"-in",str(archive)],check=True,stdout=f)
            alterado=root/"alterado.cms"
            tampered=bytearray(archive.read_bytes());tampered[len(tampered)//2]^=1
            alterado.write_bytes(tampered)
            assert subprocess.run([*decrypt,"-in",str(alterado)],stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL).returncode!=0, "El cifrado alterado no fue rechazado"
            pg("pg_restore","--no-owner","--no-acl","--exit-on-error","-d","rfm_restaurada",plain)
            plain.unlink()
        else:
            pg("pg_restore","--no-owner","--no-acl","--exit-on-error","-d","rfm_restaurada",archive)
        restore_elapsed=time.monotonic()-started
        after=json.loads(django_cmd("rfm_restaurada",["-c",snapshot],True))
        assert before==after, "La restauración no conserva los registros y totales"
        print(json.dumps({"resultado":"idéntico","cifrado":args.cifrado,"duracion_copia_seg":round(dump_elapsed,3),
            "duracion_restauracion_seg":round(restore_elapsed,3),"bytes":archive.stat().st_size,
            "sha256":hashlib.sha256(archive.read_bytes()).hexdigest(),
            "registros":after["counts"],"cocina_cerrada":after["cocina_cerrada"],
            "finanzas":after["finanzas"]},ensure_ascii=False,indent=2))
    finally:
        pg("pg_ctl","-D",data,"-m","fast","-w","stop")
