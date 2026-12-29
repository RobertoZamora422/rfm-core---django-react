from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [("operaciones", "0007_ocupacion_advertencia")]
    operations = [
        migrations.AddField(model_name="jornada", name="huella_conciliacion",
                            field=models.CharField(max_length=64, blank=True, default="")),
    ]
