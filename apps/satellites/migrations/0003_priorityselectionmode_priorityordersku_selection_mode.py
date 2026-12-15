import core.models.audit_model
import django.db.models.deletion
from django.db import migrations, models

SEED = [("COLOR", "Color", 1), ("SIZE", "Talla", 2), ("SKU", "SKU", 3)]


def seed_modes(apps, schema_editor):
    Mode = apps.get_model("satellites", "PrioritySelectionMode")
    for code, name, sort_order in SEED:
        Mode.objects.get_or_create(code=code, defaults={"name": name, "sort_order": sort_order})


def backfill_sku_mode(apps, schema_editor):
    Mode = apps.get_model("satellites", "PrioritySelectionMode")
    Sku = apps.get_model("satellites", "PriorityOrderSku")
    Sku.objects.filter(selection_mode__isnull=True).update(selection_mode=Mode.objects.get(code="SKU"))


class Migration(migrations.Migration):

    dependencies = [
        ("satellites", "0002_prioritylist_priorityorder_priorityordersku_and_more"),
    ]

    operations = [
        migrations.CreateModel(
            name="PrioritySelectionMode",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("updated_at", models.DateTimeField(auto_now=True)),
                ("is_active", models.BooleanField(default=True)),
                ("code", models.CharField(max_length=30, unique=True)),
                ("name", models.CharField(max_length=60)),
                ("sort_order", models.PositiveSmallIntegerField(default=0)),
            ],
            options={
                "db_table": "satellites_priority_selection_mode",
                "ordering": ["sort_order", "code"],
            },
            bases=(core.models.audit_model.SpanishUniqueErrorMixin, models.Model),
        ),
        migrations.AddConstraint(
            model_name="priorityselectionmode",
            constraint=models.CheckConstraint(
                condition=models.Q(("code__in", ["COLOR", "SIZE", "SKU"])),
                name="ck_priority_selection_mode_code",
            ),
        ),
        migrations.RunPython(seed_modes, migrations.RunPython.noop),
        migrations.AddField(
            model_name="priorityordersku",
            name="selection_mode",
            field=models.ForeignKey(
                null=True,
                on_delete=django.db.models.deletion.PROTECT,
                related_name="order_skus",
                to="satellites.priorityselectionmode",
            ),
        ),
        migrations.RunPython(backfill_sku_mode, migrations.RunPython.noop),
        migrations.AlterField(
            model_name="priorityordersku",
            name="selection_mode",
            field=models.ForeignKey(
                on_delete=django.db.models.deletion.PROTECT,
                related_name="order_skus",
                to="satellites.priorityselectionmode",
            ),
        ),
    ]
