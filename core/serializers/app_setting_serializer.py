from rest_framework import serializers
from core.models.app_setting import AppSetting
from core.serializers.audit_serializer import AuditSerializer
from core.utils.app_setting_value import normalize_value, parse_value


class AppSettingSerializer(AuditSerializer):
    data_type_code = serializers.CharField(source='data_type.code', read_only=True)
    typed_value = serializers.SerializerMethodField()

    class Meta:
        model = AppSetting
        fields = "__all__"

    def get_typed_value(self, obj):
        try:
            return parse_value(obj.data_type.code, obj.value)
        except ValueError:
            return None  # legacy value that does not fit its type

    def validate(self, attrs):
        data_type = attrs.get('data_type') or (self.instance.data_type if self.instance else None)
        if self.instance and 'data_type' in attrs and attrs['data_type'] != self.instance.data_type:
            raise serializers.ValidationError({'data_type': 'El tipo de dato no se puede cambiar.'})
        if 'value' in attrs and data_type is not None:
            try:
                attrs['value'] = normalize_value(data_type.code, attrs['value'])
            except ValueError as exc:
                raise serializers.ValidationError({'value': str(exc)})
        return attrs
