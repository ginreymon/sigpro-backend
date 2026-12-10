from rest_framework import serializers
from rest_framework.validators import UniqueValidator
from core.serializers.audit_serializer import AuditSerializer
from apps.production.models import SkuItemLocal
from apps.production.serializers import SkuItemReferenceDetailSerializer
from apps.stamping.models import StampingReferenceSam


class StampingReferenceSamSerializer(AuditSerializer):

    # Explicit field so the uniqueness message is Spanish; CharField trims whitespace by default.
    reference_code = serializers.CharField(
        max_length=50,
        trim_whitespace=True,
        error_messages={
            'blank': 'El código de la referencia es obligatorio.',
            'required': 'El código de la referencia es obligatorio.',
            'max_length': 'El código no puede superar {max_length} caracteres.',
        },
        validators=[UniqueValidator(
            queryset=StampingReferenceSam.objects.all(),
            message='Ya existe una referencia con este código.',
        )],
    )
    reference = serializers.SerializerMethodField()
    tasks_per_hour = serializers.ReadOnlyField()
    machine_type_name = serializers.SerializerMethodField()
    piece_name = serializers.SerializerMethodField()
    location_name = serializers.SerializerMethodField()
    stamp_type_description_name = serializers.SerializerMethodField()
    fabric_type_name = serializers.SerializerMethodField()
    technique_name = serializers.SerializerMethodField()
    layout_form_name = serializers.SerializerMethodField()

    class Meta:
        model = StampingReferenceSam
        fields = '__all__'

    def validate_sam(self, value):
        if value is None or value <= 0:
            raise serializers.ValidationError('El SAM debe ser mayor que 0.')
        return value

    def validate_task_people_count(self, value):
        if value is None or value <= 0:
            raise serializers.ValidationError('La cantidad de personas por tarea debe ser mayor que 0.')
        return value

    def validate_stamped_pieces(self, value):
        if value is not None and value < 1:
            raise serializers.ValidationError('Las piezas estampadas deben ser al menos 1.')
        return value

    def validate_rowid_item(self, value):
        # Null stays allowed; a given value must exist as an active SKU in the local SIESA copy.
        # An unchanged value on an existing record is accepted so legacy records stay editable.
        if self.instance is not None and value == self.instance.rowid_item:
            return value
        if value is not None and not SkuItemLocal.objects.filter(
            rowid_item=value, is_deleted=False
        ).exists():
            raise serializers.ValidationError('La referencia seleccionada no existe en SIESA.')
        return value

    def get_reference(self, obj):
        sku_map = self.context.get('sku_map') or {}
        sku = sku_map.get(obj.rowid_item)
        return SkuItemReferenceDetailSerializer(sku).data if sku else None

    def get_machine_type_name(self, obj):
        return obj.machine_type.name if obj.machine_type else None

    def get_piece_name(self, obj):
        return obj.piece.name if obj.piece else None

    def get_location_name(self, obj):
        return obj.location.name if obj.location else None

    def get_stamp_type_description_name(self, obj):
        return obj.stamp_type_description.name if obj.stamp_type_description else None

    def get_fabric_type_name(self, obj):
        return obj.fabric_type.name if obj.fabric_type else None

    def get_technique_name(self, obj):
        return obj.technique.name if obj.technique else None

    def get_layout_form_name(self, obj):
        return obj.layout_form.name if obj.layout_form else None
