from django.urls import path

from . import views

app_name = "matches"


urlpatterns = [
    path(
        "leaderboard/",
        views.leaderboard,
        name="leaderboard",
    ),
]