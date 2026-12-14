from django.contrib.auth.models import User
from rest_framework import serializers
from apps.production.models.module import Module
from apps.production.repositories.module_repository import ModuleRepository
from apps.production.models.work_center_local import WorkCenterLocal
from apps.production.models.production_area import ProductionArea
from .work_center_local_serializer import WorkCenterLocalSerializer
from .production_area_serializer import ProductionAreaSerializer
from .module_extensions import module_extensions
from core.serializers.audit_serializer import AuditSerializer


class ModuleSerializer(AuditSerializer):
    number = serializers.IntegerField(required=False, allow_null=True)

    work_center = WorkCenterLocalSerializer(read_only=True)

    work_center_id = serializers.PrimaryKeyRelatedField(
        queryset=WorkCenterLocal.objects.all(), source="work_center", write_only=True
    )

    location = ProductionAreaSerializer(read_only=True)

    location_id = serializers.PrimaryKeyRelatedField(
        queryset=ProductionArea.objects.all(),
        source="location",
        write_only=True,
        required=False,
        allow_null=True,
    )

    assigned_users = serializers.SerializerMethodField()

    assigned_user_ids = serializers.PrimaryKeyRelatedField(
        queryset=User.objects.all(),
        many=True,
        write_only=True,
        required=False,
    )

    class Meta:
        model = Module
        fields = "__all__"

    employees = serializers.SerializerMethodField()

    def get_employees(self, obj):
        assignees = obj.moduleassignee_set.select_related("employee")
        return [
            {
                "id": a.employee.id,
                "first_name": a.employee.first_name,
                "last_name1": a.employee.last_name1,
                "last_name2": a.employee.last_name2,
            }
            for a in assignees
        ]

    def get_fields(self):
        fields = super().get_fields()
        for extension in module_extensions:
            fields.update(extension.get_fields())
        return fields

    def get_assigned_users(self, obj):
        links = obj.assigned_users.select_related("user")
        return [{"id": link.user.id, "username": link.user.username} for link in links]

    def create(self, validated_data):
        if not validated_data.get("number"):
            validated_data["number"] = self._next_number()
        extension_states = [(e, e.extract(validated_data)) for e in module_extensions]
        users_provided = "assigned_user_ids" in validated_data
        users = validated_data.pop("assigned_user_ids", None)
        instance = super().create(validated_data)
        for extension, state in extension_states:
            extension.apply(instance, state)
        if users_provided:
            self._sync_users(instance, users)
        return instance

    def update(self, instance, validated_data):
        if "number" in validated_data and not validated_data.get("number"):
            validated_data["number"] = self._next_number()
        extension_states = [(e, e.extract(validated_data)) for e in module_extensions]
        users_provided = "assigned_user_ids" in validated_data
        users = validated_data.pop("assigned_user_ids", None)
        instance = super().update(instance, validated_data)
        for extension, state in extension_states:
            extension.apply(instance, state)
        if users_provided:
            self._sync_users(instance, users)
        return instance

    def _next_number(self):
        return ModuleRepository.next_number()

    def _sync_users(self, module, users):
        users = users or []

        conflict = ModuleRepository.find_account_conflict(module, users)
        if conflict:
            raise serializers.ValidationError(
                {
                    "assigned_user_ids": (
                        f'La cuenta "{conflict.user.username}" ya está asociada '
                        f'al módulo "{conflict.module.name}".'
                    )
                }
            )

        ModuleRepository.replace_accounts(module, users)
