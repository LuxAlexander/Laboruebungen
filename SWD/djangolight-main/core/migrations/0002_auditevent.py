from django.db import migrations, models


def reconcile_log_tables(apps, schema_editor):
    # The upstream and local versions both used core.0001_initial, but
    # created different tables. Never recreate a table or discard its rows.
    existing = set(schema_editor.connection.introspection.table_names())
    for name in ('EventLog', 'AuditEvent'):
        model = apps.get_model('core', name)
        if model._meta.db_table not in existing:
            schema_editor.create_model(model)


def remove_audit_table(apps, schema_editor):
    schema_editor.delete_model(apps.get_model('core', 'AuditEvent'))


class Migration(migrations.Migration):
    dependencies = [('core', '0001_initial')]

    operations = [
        migrations.SeparateDatabaseAndState(
            state_operations=[
                migrations.CreateModel(
                    name='AuditEvent',
                    fields=[
                        ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                        ('created_at', models.DateTimeField(auto_now_add=True, db_index=True)),
                        ('kind', models.CharField(choices=[
                            ('alert', 'Gate alert'), ('acknowledge', 'Alert acknowledged'), ('reopen', 'Alert reopened'),
                            ('delete', 'Deleted'), ('grant', 'Access granted'), ('revoke', 'Access revoked'),
                            ('authorization', 'Authorization changed'), ('activate', 'Match activated'),
                            ('complete', 'Match completed'), ('cancel', 'Match cancelled'),
                            ('match_status', 'Match status changed'),
                        ], db_index=True, max_length=20)),
                        ('actor', models.CharField(max_length=150)),
                        ('actor_id_snapshot', models.CharField(blank=True, max_length=64)),
                        ('source', models.CharField(max_length=120)),
                        ('target_type', models.CharField(max_length=100)),
                        ('target_id', models.CharField(max_length=64)),
                        ('target_label', models.CharField(max_length=255)),
                        ('before', models.JSONField(blank=True, default=dict)),
                        ('after', models.JSONField(blank=True, default=dict)),
                    ],
                    options={
                        'ordering': ['-created_at', '-pk'],
                        'default_permissions': ('view',),
                        'indexes': [models.Index(fields=['target_type', 'target_id'], name='core_audite_target__8673ce_idx')],
                    },
                ),
            ],
        ),
        migrations.RunPython(reconcile_log_tables, remove_audit_table),
    ]
