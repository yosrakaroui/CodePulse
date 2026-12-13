import django.db.models.deletion
from django.conf import settings
from django.db import migrations, models
import django.db.models.indexes


class Migration(migrations.Migration):
    dependencies = [("accounts", "0001_initial"), migrations.swappable_dependency(settings.AUTH_USER_MODEL)]
    operations = [
        migrations.CreateModel(
            name="OAuthIdentity",
            fields=[("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")), ("provider", models.CharField(choices=[("google", "Google"), ("github", "GitHub")], max_length=16)), ("provider_user_id", models.CharField(max_length=255)), ("provider_login", models.CharField(blank=True, max_length=255)), ("email_verified", models.BooleanField(default=False)), ("encrypted_access_token", models.TextField(blank=True, default="")), ("created_at", models.DateTimeField(auto_now_add=True)), ("updated_at", models.DateTimeField(auto_now=True)), ("user", models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name="oauth_identities", to=settings.AUTH_USER_MODEL))],
            options={"constraints": [models.UniqueConstraint(fields=("provider", "provider_user_id"), name="oauth_provider_subject_uniq")]},
        ),
        migrations.CreateModel(
            name="OAuthTransaction",
            fields=[("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")), ("provider", models.CharField(choices=[("google", "Google"), ("github", "GitHub")], max_length=16)), ("intent", models.CharField(default="login", max_length=16)), ("state_hash", models.CharField(max_length=64, unique=True)), ("code_verifier", models.CharField(blank=True, default="", max_length=128)), ("created_at", models.DateTimeField(auto_now_add=True)), ("user", models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.CASCADE, to=settings.AUTH_USER_MODEL))],
            options={"indexes": [models.Index(fields=["provider", "created_at"], name="oauth_tx_provider_date_idx")]},
        ),
        migrations.CreateModel(
            name="OAuthLoginGrant",
            fields=[("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")), ("code_hash", models.CharField(max_length=64, unique=True)), ("expires_at", models.DateTimeField()), ("consumed_at", models.DateTimeField(blank=True, null=True)), ("user", models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, to=settings.AUTH_USER_MODEL))],
        ),
    ]
