from django.urls import path

from . import views

app_name = "notifications"

urlpatterns = [
    path(
        "",
        views.notification_list,
        name="list",
    ),

    path(
        "dropdown/",
        views.dropdown,
        name="dropdown",
    ),

    path(
        "actions/<str:operation>/",
        views.notification_action,
        name="action",
    ),

    path(
        "<int:pk>/<str:operation>/",
        views.notification_action,
        name="item_action",
    ),
]