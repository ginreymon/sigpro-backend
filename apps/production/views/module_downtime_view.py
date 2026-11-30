from core import option_keys as opt
from core.views.audit_model_view import AuditModelViewSet
from apps.production.models import ModuleDowntime
from apps.production.serializers import ModuleDowntimeSerializer


class ModuleDowntimeViewSet(AuditModelViewSet):
    write_options = (*opt.SESSION_EDITORS_ADMIN,)

    queryset = ModuleDowntime.objects.all()
    serializer_class = ModuleDowntimeSerializer
