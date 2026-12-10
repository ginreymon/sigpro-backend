from rest_framework.decorators import action
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from core.models.app_setting import AppSetting
from core.repositories.app_setting_repository import AppSettingRepository
from core.serializers.app_setting_serializer import AppSettingSerializer
from core.views.audit_model_view import AuditModelViewSet
from core import option_keys as opt
from core.utils.app_setting_value import parse_value


class AppSettingViewSet(AuditModelViewSet):
    write_options = (opt.APP_SETTINGS,)

    queryset = AppSetting.objects.all()
    serializer_class = AppSettingSerializer

    @action(detail=False, methods=['get'], url_path='values', permission_classes=[IsAuthenticated])
    def values(self, request):
        names    = request.query_params.get('names', '')
        ids      = request.query_params.get('ids', '')
        keys     = request.query_params.get('keys', '')
        all_keys = request.query_params.get('all_keys', '')

        qs = AppSettingRepository.active_matching(
            names=[n.strip() for n in names.split(',')] if names else None,
            ids=[i.strip() for i in ids.split(',')] if ids else None,
            keys=[k.strip() for k in keys.split(',')] if keys else None,
            all_keys=bool(all_keys),
        )
        if qs is None:
            return Response([])

        result = []
        for s in qs:
            try:
                typed = parse_value(s.data_type.code, s.value)
            except ValueError:
                typed = None
            result.append({
                'id': s.id, 'name': s.name, 'key': s.key, 'value': s.value,
                'data_type_code': s.data_type.code, 'typed_value': typed,
            })
        return Response(result)
