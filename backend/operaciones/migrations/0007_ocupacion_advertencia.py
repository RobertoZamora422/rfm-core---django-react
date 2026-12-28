from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [("operaciones", "0006_laboratorio_meta")]
    operations = [
        migrations.RemoveConstraint(model_name="jornada", name="op_aforo_valido"),
        migrations.RenameField(model_name="jornada", old_name="aforo", new_name="aforo_anterior"),
        migrations.AlterField(model_name="jornada", name="aforo_anterior",
                              field=models.PositiveSmallIntegerField(null=True, blank=True, editable=False)),
        migrations.AddField(model_name="jornada", name="umbral_alerta",
                            field=models.PositiveSmallIntegerField(default=250)),
        migrations.AddConstraint(model_name="jornada", constraint=models.CheckConstraint(
            condition=models.Q(umbral_alerta__gte=1), name="op_umbral_alerta_valido")),
        migrations.AddField(model_name="reserva", name="hora_fin",
                            field=models.TimeField(null=True, blank=True)),
        migrations.RemoveConstraint(model_name="reserva", name="op_grupo_valido"),
        migrations.AddConstraint(model_name="reserva", constraint=models.CheckConstraint(
            condition=models.Q(personas__gte=1, cobrables__gte=models.F("personas"),
                puestos__gte=models.F("cobrables"), tarifa__gt=0), name="op_grupo_valido")),
        migrations.AddConstraint(model_name="reserva", constraint=models.CheckConstraint(
            condition=models.Q(hora_fin__isnull=True) | (models.Q(hora__isnull=False) &
                ~models.Q(hora=models.F("hora_fin"))), name="op_horas_distintas")),
    ]
