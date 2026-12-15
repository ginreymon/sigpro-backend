import django.db.models.deletion
from django.db import migrations, models


def copy_mode_to_order(apps, schema_editor):
    """Each OP's SKU rows were written with one shared mode: copy it to the order (active SKUs first)."""
    Order = apps.get_model("satellites", "PriorityOrder")
    Sku = apps.get_model("satellites", "PriorityOrderSku")
    rows = Sku.objects.order_by("order_id", "is_deleted", "-id").values_list("order_id", "selection_mode_id")
    seen = set()
    for order_id, mode_id in rows:
        if order_id in seen:
            continue
        seen.add(order_id)
        Order.objects.filter(pk=order_id).update(selection_mode_id=mode_id)


def copy_mode_to_skus(apps, schema_editor):
    """Reverse: every SKU row gets its order's mode (SKU mode when the order has none)."""
    Order = apps.get_model("satellites", "PriorityOrder")
    Sku = apps.get_model("satellites", "PriorityOrderSku")
    Mode = apps.get_model("satellites", "PrioritySelectionMode")
    fallback = Mode.objects.get(code="SKU")
    for order in Order.objects.all():
        Sku.objects.filter(order_id=order.pk).update(selection_mode_id=order.selection_mode_id or fallback.pk)


class Migration(migrations.Migration):

    dependencies = [
        ("satellites", "0009_priorityordersku_order_sku_unique_all_rows"),
    ]

    operations = [
        migrations.AddField(
            model_name="priorityorder",
            name="selection_mode",
            field=models.ForeignKey(
                blank=True,
                null=True,
                on_delete=django.db.models.deletion.PROTECT,
                related_name="orders",
                to="satellites.priorityselectionmode",
            ),
        ),
        # Reverse needs the SKU column back first, so it is re-added nullable before the copy and made NOT NULL after.
        migrations.AlterField(
            model_name="priorityordersku",
            name="selection_mode",
            field=models.ForeignKey(
                null=True,
                on_delete=django.db.models.deletion.PROTECT,
                related_name="order_skus",
                to="satellites.priorityselectionmode",
            ),
        ),
        migrations.RunPython(copy_mode_to_order, copy_mode_to_skus),
        migrations.RemoveField(model_name="priorityordersku", name="selection_mode"),
    ]
