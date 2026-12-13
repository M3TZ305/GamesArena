"use strict";

document.querySelectorAll(".ga [data-confirm]").forEach((button) => {
    button.addEventListener("click", (event) => {
        if (!window.confirm(button.dataset.confirm)) event.preventDefault();
    });
});

document.querySelectorAll(".ga-tools select").forEach((filter) => {
    filter.addEventListener("change", () => filter.form.requestSubmit());
});
