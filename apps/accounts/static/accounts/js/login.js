'use strict';

(() => {
    const form = document.getElementById("loginForm");
    const password = form.elements.password;
    const warning = form.querySelector("#capsWarning");
    const submit = form.querySelector('[type="submit"]');
    const label = submit.querySelector("span");
    const icon = submit.querySelector("i");
    const alert = form.querySelector(".login-alert");

    function checkCaps(event) {
        warning.hidden = !event.getModifierState("CapsLock");
    }
    password.addEventListener("keydown", checkCaps);
    password.addEventListener("keyup", checkCaps);
    password.addEventListener("blur", () => { warning.hidden = true; });

    const firstError = alert || form.querySelector('[aria-invalid="true"]');
    firstError?.focus();
    form.addEventListener("input", ({ target }) => {
        if (target !== password && target !== form.elements.username) return;
        alert?.remove();
        target.removeAttribute("aria-invalid");
        target.closest(".auth-field").querySelector(".errorlist")?.remove();
    });

    function setPending(pending) {
        submit.disabled = pending;
        submit.setAttribute("aria-busy", String(pending));
        label.textContent = pending ? "Signing in..." : "Sign in";
        icon.className = pending ? "spinner-border spinner-border-sm" : "bi bi-arrow-right";
    }

    form.addEventListener("submit", event => {
        if (submit.disabled) event.preventDefault();
        if (!event.defaultPrevented) setPending(true);
    });
    window.addEventListener("pageshow", () => setPending(false));
})();
