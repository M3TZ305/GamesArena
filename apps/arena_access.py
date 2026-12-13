"""Temporary authentication routes until the accounts app supplies its URLs."""
from django import forms
from django.contrib.auth import get_user_model, login, logout
from django.contrib.auth.forms import AuthenticationForm, UserCreationForm
from django.shortcuts import redirect
from django.urls import path, reverse
from django.utils.http import url_has_allowed_host_and_scheme
from django.views.decorators.http import require_POST

from .arena import editor


class SignUp(UserCreationForm):
    email = forms.EmailField()

    class Meta(UserCreationForm.Meta):
        model = get_user_model()
        fields = ("username", "email")


def access(request, register=False):
    data = request.POST if request.method == "POST" else None
    form = SignUp(data) if register else AuthenticationForm(request, data)
    if request.method == "POST" and form.is_valid():
        login(request, form.save() if register else form.get_user())
        target = request.GET.get("next", "")
        if target.startswith("/") and url_has_allowed_host_and_scheme(target, allowed_hosts=set()):
            return redirect(target)
        return redirect("games:list")
    title = "Create account" if register else "Sign in"
    return editor(request, form, title, title, reverse("games:list"))


@require_POST
def sign_out(request):
    logout(request)
    return redirect("games:list")


app_name = "accounts"
urlpatterns = [
    path("login/", access, name="login"),
    path("register/", access, {"register": True}, name="register"),
    path("logout/", sign_out, name="logout"),
]
