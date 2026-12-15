from django.db import migrations


class Migration(migrations.Migration):

    dependencies = [
        ('satellites', '0004_remove_selection_mode_sort_order'),
    ]

    operations = [
        migrations.RenameField(
            model_name='satelliterecord',
            old_name='pending_collection_quantity',
            new_name='pending_to_collect_quantity',
        ),
    ]
