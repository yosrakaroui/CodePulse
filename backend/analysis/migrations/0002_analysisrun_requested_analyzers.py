from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("analysis", "0001_initial"),
    ]

    operations = [
        migrations.AddField(
            model_name="analysisrun",
            name="requested_analyzers",
            field=models.JSONField(
                blank=True,
                default=list,
                verbose_name="analyseurs demandés",
            ),
        ),
    ]
