"""Ensayo reproducible de transición desde main con PostgreSQL local desechable.

No acepta URL de conexión ni credenciales externas. Requiere git, PostgreSQL
(initdb/pg_ctl/pg_dump/pg_restore) y las dependencias Python del backend.
"""
import argparse
import io
import json
import os
from pathlib import Path
import secrets
import socket
import subprocess
import sys
import tarfile
import tempfile

ROOT = Path(__file__).resolve().parents[2]
parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("--pg-bin", type=Path, required=True)
parser.add_argument("--base", default="main", help="Commit local de CORE antes de Operaciones")
args = parser.parse_args()
env = {k: v for k, v in os.environ.items()
       if not k.startswith(("PG", "DJANGO", "DATABASE", "RFM_", "CORS", "CSRF", "THROTTLE_"))}
env.update(DJANGO_DEBUG="True", DJANGO_SETTINGS_MODULE="config.settings",
           DJANGO_ALLOWED_HOSTS="testserver,localhost", PYTHON_DOTENV_DISABLED="1",
           RFM_MENSAJERIA_ASISTIDA="False")

# El módulo se ejecuta en procesos separados contra cada versión de código.
VERIFY = r"""
import django, json, os
django.setup()
from datetime import timedelta
from decimal import Decimal
from django.contrib.auth import get_user_model
from django.db import connection
from django.utils import timezone
from rest_framework.test import APIClient
from comercial.models import Cotizacion
from negocio.models import Persona, Paquete, TipoEvento, ConfiguracionNegocio
from financiero.models import Contrato
assert connection.settings_dict['HOST']=='127.0.0.1'
assert connection.settings_dict['NAME'] in {'rfm_transicion','rfm_restaurada'}
phase=os.environ['FASE_LOCAL']
today=timezone.localdate()
date=today+timedelta(days=15)
client=APIClient()
def request(method, url, payload=None, status=200):
    response=getattr(client,method)(url,payload or {},format='json')
    assert response.status_code==status,(method,url,response.status_code,response.json())
    return response.json()
if phase=='seed':
    get_user_model().objects.create_user('admin-ficticio',password='solo-ensayo-local',is_staff=True)
    tipo=TipoEvento.objects.create(nombre='Evento ficticio')
    paquete=Paquete.objects.create(nombre='Paquete ficticio',precio_por_persona=Decimal('42.00'))
    ConfiguracionNegocio.objects.create(nombre_negocio='Ensayo ficticio',tarifa_base_alquiler=Decimal('1200.00'),
        invitados_incluidos_alquiler=80,costo_invitado_adicional=Decimal('12.00'),
        whatsapp_negocio='0990000000',activo=True)
    pre=request('post','/api/pre-cotizacion/',{'nombre_persona':'Persona ficticia',
        'telefono_persona':'0990000001','tipo_evento':tipo.pk,'paquete':paquete.pk,
        'fecha_tentativa':str(date),'numero_invitados':100,
        'tipo_servicio':Cotizacion.TipoServicioInteres.SERVICIO_COMPLETO},201)
    login=request('post','/api/auth/login/',{'username':'admin-ficticio','password':'solo-ensayo-local'})
    client.credentials(HTTP_AUTHORIZATION='Token '+login['auth']['token'])
    cid=pre['cotizacion']['id']
    request('post',f'/api/cotizaciones/{cid}/cambiar-estado/',{'estado':Cotizacion.Estado.CONFIRMADA})
    conv=request('post',f'/api/cotizaciones/{cid}/convertir-contrato/',{
        'fecha_evento':str(date),'valor_final':'4200.00','monto_abonado':'0.00'},201)
    contract=conv['contrato']['id']
    request('patch',f'/api/contratos/{contract}/',{'monto_abonado':'1200.00'})
    request('post','/api/costos-directos/',{'contrato':contract,'concepto':'Costo ficticio',
        'valor':'900.00','fecha':str(date)},201)
    request('post','/api/gastos-adicionales/',{'concepto':'Gasto ficticio','valor':'400.00','fecha':str(date)},201)
    request('post','/api/gastos-recurrentes/',{'concepto':'Recurrente ficticio','valor_mensual':'250.00',
        'aplicar_desde':date.strftime('%Y-%m'),'aplicar_hasta':None},201)
    print('Datos CORE ficticios creados',flush=True)
    raise SystemExit
login=request('post','/api/auth/login/',{'username':'admin-ficticio','password':'solo-ensayo-local'})
client.credentials(HTTP_AUTHORIZATION='Token '+login['auth']['token'])
persona=Persona.objects.get()
contract=Contrato.objects.get()
cotizacion=Cotizacion.objects.get()
params={'mes':date.month,'anio':date.year}
me=request('get','/api/auth/me/')
assert me['is_staff']
if phase in {'disabled','premature','migrated','active'}:
    enabled=phase=='active'
    assert me['operaciones_habilitado'] is enabled
    assert me['rol_operaciones']==('administracion' if enabled else None)
    request('get','/api/ready/',status=503 if phase=='premature' else 200)
    if not enabled:
        request('get','/api/operaciones/semana/',status=403)
        request('put',f'/api/operaciones/jornadas/{today}/',{'umbral_alerta':250,'edicion':'Especial'},403)
    else:
        request('get','/api/operaciones/semana/')
        from operaciones.models import Jornada, Reserva
        assert not Jornada.objects.exists() and not Reserva.objects.exists()
        jdate=today+timedelta(days=2)
        base=f'/api/operaciones/jornadas/{jdate}/'
        request('put',base,{'umbral_alerta':250,'edicion':'Especial'})
        m=request('post','/api/operaciones/movimientos/',{'cuenta':'Pichincha','fecha':str(today),
            'pagador':'Ficticio','referencia':'TRANSICION-FICTICIA','valor':15000,
            'jornada_sugerida':str(jdate)},201)
        request('post',f'/api/operaciones/movimientos/{m["id"]}/verificar/',{'aceptado':True})
        response=client.post(base+'confirmar/',{'movimiento':m['id'],'grupo':'Grupo ficticio',
            'responsable':persona.nombre,'telefono_contacto':persona.telefono,'personas':17,
            'menu':'Cena ficticia','tarifa':2100,'hora':'19:30'},format='json')
        assert response.status_code in {200,201},response.status_code
        assert Reserva.objects.get().contacto_id==persona.pk
        assert request('get',f'/api/personas/{persona.pk}/')['reservas_count']==1
        assert request('get',base)['personas']==17
dashboard=request('get','/api/dashboard-financiero/',params)
assert dashboard['metricas']['ingresos_mes']=='4200.00'
assert dashboard['metricas']['costos_directos_mes']=='900.00'
assert dashboard['metricas']['utilidad_neta']=='2650.00'
report=request('get','/api/reportes/financiero/',params)
assert report['metricas']['utilidad_neta']=='2650.00'
data={
    'auth':me,'personas':request('get','/api/personas/'),
    'persona':request('get',f'/api/personas/{persona.pk}/'),
    'resumen':request('get','/api/personas/resumen/'),
    'clientes':request('get','/api/personas/',{'clasificacion':'cliente'}),
    'interesados':request('get','/api/personas/',{'clasificacion':'interesado'}),
    'coincidencias':request('get','/api/personas/coincidencias/',{'buscar':'Ficticia'}),
    'inicio':request('get','/api/inicio-resumen/'),
    'cotizacion':request('get',f'/api/cotizaciones/{cotizacion.pk}/'),
    'contrato':request('get',f'/api/contratos/{contract.pk}/'),
    'dashboard':dashboard,'reporte':report,
    'paquetes_publicos':request('get','/api/public/paquetes/'),
}
print(json.dumps(data,sort_keys=True,ensure_ascii=False))
"""

def comparable(value):
    if isinstance(value, dict):
        return {k: comparable(v) for k, v in value.items()
                if k not in {"operaciones","operaciones_habilitado","rol_operaciones",
                             "reservas_count","reservas_operativas","reservas"}}
    if isinstance(value, list):
        return [comparable(v) for v in value]
    return value


with tempfile.TemporaryDirectory(prefix="rfm-transicion-local-") as directory:
    tmp = Path(directory)
    baseline = tmp / "base"
    baseline.mkdir()
    sha = subprocess.check_output(["git", "rev-parse", args.base+"^{commit}"], cwd=ROOT, text=True).strip()
    archive = subprocess.check_output(["git", "archive", sha, "backend"], cwd=ROOT)
    with tarfile.open(fileobj=io.BytesIO(archive)) as tar:
        tar.extractall(baseline, filter="data")
    print("Base:",sha,flush=True)
    base_backend = baseline / "backend"
    candidate = ROOT / "backend"
    data_dir = tmp / "pg"
    user = "rfm_lab"
    pw = secrets.token_urlsafe(32)
    pwfile = tmp / "pw"; pwfile.write_text(pw+"\n"); pwfile.chmod(0o600)
    with socket.socket() as sock:
        sock.bind(("127.0.0.1",0)); port = sock.getsockname()[1]
    def pg(cmd,*params,capture=False,auth=False):
        return subprocess.run([str(args.pg_bin.resolve()/cmd),*map(str,params)],check=True,
            stdout=subprocess.PIPE if capture else subprocess.DEVNULL,text=True,
            env={**env,**({"PGPASSWORD":pw} if auth else {})}).stdout
    address=("-h","127.0.0.1","-p",port,"-U",user)
    def dj(backend,*params,phase="",enabled=False,db="rfm_transicion",capture=False):
        local={**env,"DATABASE_URL":f"postgresql://{user}:{pw}@127.0.0.1:{port}/{db}",
            "RFM_OPERACIONES_HABILITADO":str(enabled),"FASE_LOCAL":phase}
        return subprocess.run([sys.executable,*params],cwd=backend,env=local,check=True,text=True,
            stdout=subprocess.PIPE if capture else subprocess.DEVNULL).stdout
    def verify(backend,phase,enabled=False,db="rfm_transicion"):
        output=dj(backend,"-c",VERIFY,phase=phase,enabled=enabled,db=db,capture=True)
        return json.loads(output.splitlines()[-1])
    def snapshot(backend):
        return json.loads(dj(backend,"manage.py","dumpdata","negocio","comercial","financiero",
            "--all",capture=True))
    pg("initdb","-D",data_dir,"--no-locale","--encoding=UTF8","--auth=scram-sha-256","-U",user,"--pwfile",pwfile)
    pwfile.unlink()
    with (data_dir/"postgresql.conf").open("a") as f:
        f.write(f"\nport={port}\nlisten_addresses='127.0.0.1'\nunix_socket_directories=''\n")
    pg("pg_ctl","-D",data_dir,"-l",tmp/"log","-w","start")
    try:
        pg("createdb",*address,"rfm_transicion",auth=True)
        dj(base_backend,"manage.py","migrate","--noinput")
        if subprocess.check_output(["git","ls-tree","-r",sha,"backend/operaciones"],cwd=ROOT):
            raise RuntimeError("La base seleccionada ya contiene Operaciones.")
        dj(base_backend,"-c",VERIFY,phase="seed")
        original=verify(base_backend,"baseline")
        before=snapshot(base_backend)
        # Copia y restauración independientes de la base CORE ficticia.
        dump=tmp/"base.dump"
        pg("pg_dump",*address,"-Fc","-f",dump,"rfm_transicion",auth=True)
        pg("createdb",*address,"rfm_restaurada",auth=True)
        pg("pg_restore",*address,"--exit-on-error","-d","rfm_restaurada",dump,auth=True)
        assert comparable(verify(base_backend,"restored",db="rfm_restaurada"))==comparable(original)
        print("OK: respaldo CORE ficticio restaurado y 13 respuestas equivalentes",flush=True)
        assert comparable(verify(candidate,"disabled"))==comparable(original)
        assert comparable(verify(candidate,"premature",enabled=True))==comparable(original)
        print("OK: módulo desactivado y activación prematura bloqueada sobre esquema antiguo",flush=True)
        plan=dj(candidate,"manage.py","migrate","--plan",capture=True)
        migrations=[line for line in plan.splitlines() if line and not line.startswith((" ","Planned operations:"))]
        assert len(migrations)==9 and all(line.startswith("operaciones.") for line in migrations),migrations
        dj(candidate,"manage.py","migrate","--noinput")
        assert snapshot(candidate)==before
        assert comparable(verify(candidate,"migrated"))==comparable(original)
        print("OK: nueve migraciones; datos de negocio, comercial y financiero intactos",flush=True)
        verify(candidate,"active",enabled=True)
        print("OK: activación, pago verificado, reserva vinculada a contacto CORE y métricas históricas",flush=True)
        rollback=verify(base_backend,"rollback")
        assert rollback["dashboard"]["metricas"]==original["dashboard"]["metricas"]
        count=pg("psql",*address,"-d","rfm_transicion","-Atc","SELECT count(*) FROM operaciones_reserva",auth=True,capture=True)
        assert count.strip()=="1"
        print("OK: retorno al código CORE anterior sin deshacer migraciones ni borrar la reserva",flush=True)
    finally:
        pg("pg_ctl","-D",data_dir,"-m","fast","-w","stop")
print("Transición ensayada; servidores y bases ficticias eliminados.",flush=True)
