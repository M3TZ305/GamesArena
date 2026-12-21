"use strict";

(() => {
    const form = document.getElementById("registerForm");
    const profile = form.querySelector("#profileStep");
    const security = form.querySelector("#securityStep");
    const steps = form.querySelector(".signup-steps");
    const next = form.querySelector("#nextStep");
    const back = form.querySelector("#prevStep");
    const finish = form.querySelector(".signup-finish");
    const submit = finish.querySelector("button[type=submit]");
    const options = form.querySelector("#avatarOptions");
    const mobile = window.matchMedia("(max-width: 780px)");
    const { avatar, password1, password2 } = form.elements;
    const preview = form.querySelector("#uploadPreview");
    const logo = form.querySelector("#logoPreview");
    const uploadError = form.querySelector("#uploadError");
    let photo;

    function showStep(second, focus = true) {
        form.dataset.step = second ? "security" : "profile";
        profile.hidden = next.hidden = second;
        security.hidden = finish.hidden = !second;
        steps.querySelector("[aria-current]")?.removeAttribute("aria-current");
        steps.children[Number(second)].setAttribute("aria-current", "step");
        if (focus) (second ? security : profile).querySelector("h1").focus();
    }

    function showError(input) {
        const inPicker = options.contains(input);
        showStep(security.contains(input), false);
        if (inPicker) options.open = true;
        input.focus();
        input.reportValidity();
    }

    function validateProfile() {
        const invalid = form.querySelector("#profileStep input:invalid, #avatarOptions input:invalid");
        if (invalid) showError(invalid);
        return !invalid;
    }

    next.addEventListener("click", () => {
        if (validateProfile()) showStep(true);
    });
    back.addEventListener("click", () => showStep(false));

    function checkPassword() {
        const value = password1.value;
        const numeric = /^\p{Nd}+$/u.test(value);
        form.querySelector("#lengthRule").classList.toggle("met", value.length >= password1.minLength);
        form.querySelector("#numberRule").classList.toggle("met", Boolean(value) && !numeric);
        password1.setCustomValidity(numeric ? "Add a non-numeric character." : "");
        password2.setCustomValidity(password2.value && value !== password2.value ? "Passwords do not match." : "");
    }
    password1.addEventListener("input", checkPassword);
    password2.addEventListener("input", checkPassword);

    function updatePhoto() {
        if (photo) URL.revokeObjectURL(photo);
        const file = avatar.files[0];
        let message = "";
        if (file && file.size > 2 * 1024 * 1024) message = "Choose a photo up to 2 MB.";
        else if (file && !["image/jpeg", "image/png", "image/webp"].includes(file.type)) {
            message = "Choose a JPG, PNG or WebP photo.";
        }
        avatar.setCustomValidity(message);
        uploadError.textContent = message;
        photo = file && !message ? URL.createObjectURL(file) : null;
        preview.hidden = !photo;
        if (photo) {
            preview.src = logo.src = photo;
            const checked = options.querySelector("input:checked");
            if (checked) checked.checked = false;
        } else {
            const picked = options.querySelector("input:checked") || options.querySelector('input[value="default"]');
            picked.checked = true;
            logo.src = picked.nextElementSibling.src;
        }
    }
    options.addEventListener("change", event => {
        if (event.target.name === "avatar_logo") avatar.value = "";
        updatePhoto();
        options.querySelector("[data-error-for]").replaceChildren();
        options.querySelector("[role=status]")?.remove();
    });
    mobile.addEventListener("change", () => { options.open = !mobile.matches; });
    options.open = !mobile.matches;
    if (!uploadError.textContent.trim()) updatePhoto();

    form.addEventListener("input", event => {
        const input = event.target;
        input.closest(".auth-field, .auth-terms")?.querySelector(".errorlist")?.remove();
        input.removeAttribute("aria-invalid");
    });

    const originalLabel = submit.innerHTML;
    form.addEventListener("submit", event => {
        checkPassword();
        if (submit.disabled || !validateProfile()) return event.preventDefault();
        if (!profile.hidden) {
            event.preventDefault();
            showStep(true);
            return;
        }
        const invalid = security.querySelector("input:invalid");
        if (invalid) {
            event.preventDefault();
            showError(invalid);
            return;
        }
        submit.disabled = back.disabled = true;
        submit.setAttribute("aria-busy", "true");
        submit.innerHTML = '<span class="spinner-border spinner-border-sm" aria-hidden="true"></span> Creating account…';
    });
    window.addEventListener("pageshow", () => {
        submit.disabled = back.disabled = false;
        submit.removeAttribute("aria-busy");
        submit.innerHTML = originalLabel;
    });

    // Without JavaScript both sections remain visible with native validation.
    form.noValidate = true;
    steps.hidden = back.hidden = false;
    const firstError = profile.querySelector("[aria-invalid=true]");
    const photoError = options.querySelector(".errorlist, [role=status]");
    const secondError = security.querySelector("[aria-invalid=true]");
    showStep(!firstError && !photoError && Boolean(secondError), false);
    if (photoError) options.open = true;
    const target = form.querySelector(".alert") || firstError || (photoError && avatar) || secondError;
    target?.focus();
})();
