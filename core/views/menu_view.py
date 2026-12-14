from rest_framework import viewsets, status
from rest_framework.response import Response
from rest_framework.decorators import action
from rest_framework.permissions import IsAuthenticated
from core.repositories.menu_repository import MenuRepository

class MenuViewSet(viewsets.ViewSet):

    @action(detail=False, methods=["get"], permission_classes=[IsAuthenticated], url_path="menu")
    def get_menu(self, request):

        modules = MenuRepository.allowed_modules(request.user)

        menu = []

        for module in modules:
            module_data = {
                "id": module.id,
                "name": str.capitalize(module.name),
                "url": str.lower(module.url),
                "order": module.order,
                "options": [],
            }

            for option in module.options.all():
                module_data["options"].append(
                    {
                        "id": option.id,
                        "name": str.capitalize(option.name),
                        "title": str.capitalize(option.title),
                        "url": str.lower(option.url),
                        "order": option.order,
                        "description": option.description,
                        "visible": option.visible,
                        "is_home_target": option.is_home_target,
                    }
                )

            menu.append(module_data)

        return Response(menu, status=status.HTTP_200_OK)
