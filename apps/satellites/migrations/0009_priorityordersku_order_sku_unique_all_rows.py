from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('satellites', '0008_priorityordersku_position_not_unique'),
    ]

    operations = [
        migrations.RemoveConstraint(
            model_name='priorityordersku',
            name='uq_priority_order_sku_order_sku',
        ),
        migrations.AddConstraint(
            model_name='priorityordersku',
            constraint=models.UniqueConstraint(
                fields=('order', 'sku_rowid'),
                name='uq_priority_order_sku_order_sku',
            ),
        ),
    ]
