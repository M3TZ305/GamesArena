"use strict";

document.addEventListener("click", event => {
    const button = event.target.closest(".ga [data-confirm]");
    if (button && !window.confirm(button.dataset.confirm)) event.preventDefault();
});

document.querySelectorAll(".ga-tools:not([data-search]) select").forEach(filter => {
    filter.addEventListener("change", () => filter.form.requestSubmit());
});

document.querySelectorAll(".ga :is(.ga-cover, .gx-cover, .th-cover) > img").forEach((image) => {
    if (image.complete) return;
    const cover = image.parentElement;
    const reveal = () => cover.classList.remove("ga-loading-art");
    cover.classList.add("ga-loading-art");
    image.addEventListener("load", reveal, {once: true});
    image.addEventListener("error", reveal, {once: true});
});
