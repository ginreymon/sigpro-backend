from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('satellites', '0005_rename_pending_to_collect_quantity'),
    ]

    operations = [
        migrations.AddField(
            model_name='priorityorder',
            name='inputs_sent',
            field=models.BooleanField(default=False),
        ),
    ]
