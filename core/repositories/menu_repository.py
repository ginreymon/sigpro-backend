from django.db.models import Prefetch

from core.models import Module, Option


class MenuRepository:
    """Menu data: the modules/options granted to a user's roles."""

    @staticmethod
    def allowed_modules(user):
        """Active modules with at least one active option granted to the user's groups.
        Each module's `options` holds only the granted options."""
        allowed_options = (
            Option.objects.filter(group_options__group__in=user.groups.all(), state=True)
            .select_related("module")
            .distinct()
        )
        return (
            Module.objects.filter(options__in=allowed_options, state=True)
            .distinct()
            .prefetch_related(Prefetch("options", queryset=allowed_options))
        )
