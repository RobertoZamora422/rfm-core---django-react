from django.db import migrations


def emitir_existentes(apps, schema_editor):
    Reserva=apps.get_model("operaciones","Reserva")
    Pase=apps.get_model("operaciones","PaseDigital")
    Aviso=apps.get_model("operaciones","Aviso")
    # Solo reservas ya confirmadas, ficha completa y un abono aplicado.
    rs=Reserva.objects.filter(activa=True,hora__isnull=False,abonos__isnull=False).select_related("jornada").distinct()
    for r in rs.iterator(chunk_size=200):
        if not all(getattr(r,k) for k in ("grupo","identificacion","nombres_factura","direccion_factura","telefono_factura","correo_factura")):
            continue
        Pase.objects.get_or_create(reserva=r,version=r.version,defaults=dict(
            grupo=r.grupo,fecha=r.jornada.fecha,hora=r.hora,personas=r.personas,edicion=r.jornada.edicion))
        if not Aviso.objects.filter(reserva=r,tipo="pase",estado="pendiente").exists():
            Aviso.objects.get_or_create(clave=f"{r.codigo}:pase:{r.revision}:imagen",defaults=dict(
                reserva=r,tipo="pase",
                texto=f"Pase de {r.grupo} · {r.jornada.fecha:%d/%m/%Y} · {r.personas} personas · {r.hora:%H:%M} · versión {r.version}. ¡Los esperamos en el Rancho!"))


class Migration(migrations.Migration):
    dependencies=[("operaciones","0004_pase_digital")]
    operations=[migrations.RunPython(emitir_existentes,migrations.RunPython.noop)]
