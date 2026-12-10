from rest_framework import serializers
from apps.user.serializers.permission_serializer import PermissionSerializer
from core.serializers.option_serializer import OptionSerializer
from apps.user.repositories.group_repository import GroupRepository
from apps.user.services import group_service
from core.permissions import other_role_managers, roles_option_ids
from django.contrib.auth.models import Group


class GroupSerializer(serializers.ModelSerializer):
    permissions = PermissionSerializer(many=True, read_only=True)
    options = serializers.SerializerMethodField()
    user_count = serializers.SerializerMethodField()
    option_ids = serializers.ListField(
        child=serializers.IntegerField(), write_only=True, required=False
    )
    home_view = serializers.SerializerMethodField()
    home_view_label = serializers.SerializerMethodField()
    home_view_id = serializers.IntegerField(write_only=True, required=False, allow_null=True)

    class Meta:
        model = Group
        fields = "__all__"

    def validate_option_ids(self, value):
        """Drop duplicates and reject unknown/inactive options (already assigned ones are tolerated)."""
        ids = list(dict.fromkeys(value))
        allowed = GroupRepository.active_option_ids(ids)
        if self.instance is not None:
            allowed |= GroupRepository.assigned_option_ids(self.instance, ids)
        invalid = [i for i in ids if i not in allowed]
        if invalid:
            raise serializers.ValidationError(f"Opciones inexistentes o inactivas: {invalid}")
        return ids

    def validate(self, attrs):
        """Never let a role edit remove the last access to the roles screen (or the editor's own)."""
        ids = attrs.get("option_ids")
        if self.instance is None or ids is None:
            return attrs
        roles_ids = set(roles_option_ids())
        holds_now = GroupRepository.holds_any_option(self.instance, roles_ids)
        if not holds_now or roles_ids & set(ids):
            return attrs
        others = other_role_managers(self.instance)
        if not others.exists():
            raise serializers.ValidationError(
                {"option_ids": "Debe existir al menos otro rol activo con acceso a Roles."}
            )
        request = self.context.get("request")
        user = getattr(request, "user", None)
        if user is not None and GroupRepository.user_belongs_to(user, self.instance)                 and not others.filter(group__user=user).exists():
            raise serializers.ValidationError(
                {"option_ids": "No puede quitarse a sí mismo el acceso a Roles."}
            )
        return attrs

    def get_options(self, obj):
        options = [go.option for go in obj.group_options.all()]
        return OptionSerializer(options, many=True).data

    def get_user_count(self, obj):
        annotated = getattr(obj, "user_count", None)
        if annotated is not None:
            return annotated
        return obj.user_set.count()

    def get_home_view(self, obj):
        link = getattr(obj, "home_view_link", None)
        return link.home_view_id if link else None

    def get_home_view_label(self, obj):
        link = getattr(obj, "home_view_link", None)
        return link.home_view.label if link else None

    def create(self, validated_data):
        option_ids = validated_data.pop("option_ids", [])
        home_view_id = validated_data.pop("home_view_id", None)
        return group_service.create_group(validated_data, option_ids, home_view_id)

    def update(self, instance, validated_data):
        return group_service.update_group(
            instance,
            name=validated_data.get("name"),
            option_ids=validated_data.pop("option_ids", None),
            home_view_id=validated_data.pop("home_view_id", group_service.UNSET),
        )
