"""Shared presentation and validation helpers for the three competition apps."""
from pathlib import Path

from django.core.exceptions import ValidationError
from django.core.paginator import Paginator
from django.shortcuts import render
from django.utils.text import slugify


def unique_slug(instance, name):
    base = slugify(name)[:75] or "arena"
    slug = base
    index = 1
    if slug == "create":
        slug = "create-1"
    while type(instance).objects.filter(slug=slug).exists():
        index += 1
        slug = f"{base}-{index}"
    return slug


def check_image(image):
    if image.size > 2 * 1024 * 1024:
        raise ValidationError("Use an image smaller than 2 MB.")
    if Path(image.name).suffix.lower() not in {".jpg", ".jpeg", ".webp", ".png"}:
        raise ValidationError("Choose a PNG, JPEG or WebP image.")


def directory(request, results, **context):
    page = Paginator(results, 9).get_page(request.GET.get("page"))
    return render(request, "arena/directory.html", {"page": page, **context})


def editor(request, form, title, button, back):
    return render(request, "arena/form.html", {
        "form": form, "title": title, "button": button, "back": back,
    })
