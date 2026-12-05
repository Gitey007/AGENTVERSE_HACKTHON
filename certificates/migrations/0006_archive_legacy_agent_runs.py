from django.db import migrations, models


def archive_legacy_runs(apps, schema_editor):
    """
    Finds historical AgentRuns created prior to the ImportBatch model
    (having no linked ImportBatch) and marks their status as 'archived'.
    """
    AgentRun = apps.get_model('certificates', 'AgentRun')
    # Runs without any linked ImportBatch
    AgentRun.objects.filter(import_batches__isnull=True).update(status='archived')


def reverse_archive_legacy_runs(apps, schema_editor):
    """Reverses the migration by resetting archived runs back to completed or review."""
    AgentRun = apps.get_model('certificates', 'AgentRun')
    AgentRun.objects.filter(status='archived').update(status='completed')


class Migration(migrations.Migration):

    dependencies = [
        ('certificates', '0005_importbatch'),
    ]

    operations = [
        migrations.AlterField(
            model_name='agentrun',
            name='status',
            field=models.CharField(
                choices=[
                    ('in_progress', 'In Progress'),
                    ('review', 'Awaiting Human Review'),
                    ('completed', 'Completed'),
                    ('failed', 'Failed'),
                    ('archived', 'Archived'),
                ],
                default='in_progress',
                max_length=30
            ),
        ),
        migrations.RunPython(archive_legacy_runs, reverse_archive_legacy_runs),
    ]
