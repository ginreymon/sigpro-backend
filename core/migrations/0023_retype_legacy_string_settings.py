from django.db import migrations

from core.utils.app_setting_value import infer_code, STRING


# One-off: stored as 0/1 text, but it is a flag. Converted explicitly (0 -> false, 1 -> true).
FLAG_KEYS = ['ALLOW_PRODUCTION_RECORD_DATETIME_EDIT']
FLAG_FORWARD = {'0': 'false', '1': 'true'}
FLAG_BACKWARD = {'false': '0', 'true': '1'}


def convert_flags(apps, mapping, code, name):
    AppSetting = apps.get_model('core', 'AppSetting')
    AppSettingDataType = apps.get_model('core', 'AppSettingDataType')
    data_type, _ = AppSettingDataType.objects.get_or_create(code=code, defaults={'name': name})
    for setting in AppSetting.objects.filter(key__in=FLAG_KEYS):
        value = (setting.value or '').strip().lower()
        if value in mapping:
            setting.value = mapping[value]
            setting.data_type = data_type
            setting.save(update_fields=['value', 'data_type'])


def retype_legacy_strings(apps, schema_editor):
    """Rows typed STRING whose value is clearly a boolean/number get the matching type.
    Values are untouched; anything else (e.g. '110,103,109,102') stays STRING."""
    AppSetting = apps.get_model('core', 'AppSetting')
    AppSettingDataType = apps.get_model('core', 'AppSettingDataType')
    convert_flags(apps, FLAG_FORWARD, 'BOOLEAN', 'Boolean')
    names = {'BOOLEAN': 'Boolean', 'INTEGER': 'Integer', 'DECIMAL': 'Decimal'}
    for setting in AppSetting.objects.select_related('data_type').filter(data_type__code=STRING):
        code = infer_code(setting.value)
        if code == STRING:
            continue
        data_type, _ = AppSettingDataType.objects.get_or_create(code=code, defaults={'name': names[code]})
        setting.data_type = data_type
        setting.save(update_fields=['data_type'])


def reverse_flags(apps, schema_editor):
    convert_flags(apps, FLAG_BACKWARD, 'STRING', 'String')


class Migration(migrations.Migration):

    dependencies = [
        ('core', '0022_add_show_all_production_orders_setting'),
    ]

    operations = [
        migrations.RunPython(retype_legacy_strings, reverse_flags),
    ]
