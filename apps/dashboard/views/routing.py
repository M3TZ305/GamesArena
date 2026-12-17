from django.contrib.auth.decorators import login_required
from django.shortcuts import redirect
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_GET

from ..services.spaces import preferred


@never_cache
@login_required
@require_GET
def index(request):
    return redirect("dashboard:" + preferred(request))
