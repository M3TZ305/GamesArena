from django.http import JsonResponse
from django.shortcuts import redirect, render


def is_ajax(request):
    return (
        request.headers.get("X-Requested-With")
        == "XMLHttpRequest"
    )


def render_management_form(
    request,
    *,
    form,
    title,
    submit_url,
    fallback_template,
    context=None,
):
    context = {
        **(context or {}),
        "form": form,
        "page_title": title,
        "submit_url": submit_url,
    }

    if is_ajax(request):
        return render(
            request,
            "dashboard/includes/modal_form.html",
            context,
            status=422 if request.method == "POST" else 200,
        )

    return render(request, fallback_template, context)


def management_success(request, redirect_url):
    if is_ajax(request):
        return JsonResponse({"success": True})

    return redirect(redirect_url)