import django.db.models.deletion
import portal.models
import uuid
from django.conf import settings
from django.db import migrations, models


class Migration(migrations.Migration):

    initial = True

    dependencies = [
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]

    operations = [
        migrations.CreateModel(
            name='PipelineRun',
            fields=[
                ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                ('completed_at', models.DateTimeField()),
            ],
        ),
        migrations.CreateModel(
            name='Workspace',
            fields=[
                ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                ('organisation', models.CharField(max_length=120)),
                ('plan', models.CharField(blank=True, max_length=20)),
                ('expires_on', models.DateField(blank=True, null=True)),
                ('cancelled', models.BooleanField(default=False)),
                ('language', models.CharField(default='fr', max_length=2)),
                ('channels', models.JSONField(default=list)),
                ('telegram_code', models.CharField(default=portal.models.link_code, max_length=32, unique=True)),
                ('telegram_chat_id', models.CharField(blank=True, max_length=32)),
                ('setup_complete', models.BooleanField(default=False)),
                ('last_test', models.DateTimeField(blank=True, null=True)),
                ('user', models.OneToOneField(on_delete=django.db.models.deletion.CASCADE, related_name='workspace', to=settings.AUTH_USER_MODEL)),
            ],
        ),
        migrations.CreateModel(
            name='Payment',
            fields=[
                ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                ('invoice', models.UUIDField(default=uuid.uuid4, unique=True)),
                ('plan', models.CharField(max_length=20)),
                ('amount', models.PositiveIntegerField()),
                ('created_at', models.DateTimeField(auto_now_add=True)),
                ('workspace', models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, to='portal.workspace')),
            ],
        ),
        migrations.CreateModel(
            name='AlertLog',
            fields=[
                ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                ('channel', models.CharField(max_length=12)),
                ('outcome', models.CharField(max_length=12)),
                ('created_at', models.DateTimeField(auto_now_add=True)),
                ('workspace', models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, to='portal.workspace')),
            ],
        ),
        migrations.CreateModel(
            name='Zone',
            fields=[
                ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                ('name', models.CharField(max_length=80)),
                ('latitude', models.FloatField()),
                ('longitude', models.FloatField()),
                ('size', models.PositiveSmallIntegerField()),
                ('baseline', models.CharField(choices=[('pending', 'En préparation'), ('ready', 'Prête'), ('insufficient', 'Historique insuffisant')], default='pending', max_length=16)),
                ('geometry_changed', models.DateField(blank=True, null=True)),
                ('geometry_edits', models.PositiveSmallIntegerField(default=0)),
                ('revision', models.PositiveIntegerField(default=1, editable=False)),
                ('workspace', models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name='zones', to='portal.workspace')),
            ],
        ),
        migrations.CreateModel(
            name='Recipient',
            fields=[
                ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                ('email', models.EmailField(max_length=254)),
                ('workspace', models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name='recipients', to='portal.workspace')),
            ],
            options={
                'constraints': [models.UniqueConstraint(fields=('workspace', 'email'), name='unique_recipient_email')],
            },
        ),
        migrations.CreateModel(
            name='Observation',
            fields=[
                ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                ('revision', models.PositiveIntegerField(default=1)),
                ('date', models.DateField()),
                ('chlorophyll', models.FloatField(null=True)),
                ('quality', models.FloatField(null=True)),
                ('median', models.FloatField(null=True)),
                ('lower', models.FloatField(null=True)),
                ('upper', models.FloatField(null=True)),
                ('status', models.CharField(choices=[('normal', 'Normal'), ('watch', 'Vigilance'), ('priority', 'Prélèvement prioritaire')], max_length=12)),
                ('bulletin_fr', models.TextField(blank=True)),
                ('bulletin_ar', models.TextField(blank=True)),
                ('zone', models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name='observations', to='portal.zone')),
            ],
            options={
                'ordering': ['-date'],
                'constraints': [models.UniqueConstraint(fields=('zone', 'revision', 'date'), name='unique_zone_revision_date')],
            },
        ),
    ]
