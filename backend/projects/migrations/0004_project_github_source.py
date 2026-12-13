from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [("projects", "0003_project_gitlab_project_path")]
    operations = [
        migrations.AddField("project", "source_ref", models.CharField(blank=True, default="", max_length=255, verbose_name="branche source")),
        migrations.AddField("project", "source_repository", models.CharField(blank=True, default="", max_length=300, verbose_name="dépôt GitHub")),
        migrations.AlterField("project", "source_type", models.CharField(choices=[("manual", "Manuel"), ("zip", "Archive ZIP"), ("git", "Dépôt Git"), ("github", "GitHub")], default="manual", max_length=10, verbose_name="type de source")),
    ]
