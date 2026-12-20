document.addEventListener("DOMContentLoaded", () => {
    const modalElement = document.getElementById("editProfileModal");
    const form = document.getElementById("editProfileForm");
    const fields = document.getElementById("editProfileFields");
    const profileContent = document.getElementById("profileContent");
    const notification = document.getElementById("profileNotification");
    const formAlert = document.getElementById("profileFormAlert");
    const saveButton = document.getElementById("saveProfileButton");

    if (!modalElement || !form || !fields || !profileContent) {
        return;
    }

    const modal = bootstrap.Modal.getOrCreateInstance(modalElement);

    let savedFieldsHTML = fields.innerHTML;
    let submitting = false;
    let updated = false;

    const originalButtonHTML = saveButton.innerHTML;
    const previewURLs = new Map();

    const imageSettings = {
        avatar: {
            maxSize: 2 * 1024 * 1024,
            removeField: "remove_avatar",
            label: "Avatar",
            maxMB: 2,
        },

        cover_image: {
            maxSize: 5 * 1024 * 1024,
            removeField: "remove_cover",
            label: "Cover image",
            maxMB: 5,
        },
    };

    const allowedImageTypes = [
        "image/jpeg",
        "image/png",
        "image/webp",
    ];

    function getControls(name) {
        const control = form.elements.namedItem(name);
        if (!control) return [];
        // Shared names (avatar presets) return a RadioNodeList, not an element.
        return control instanceof RadioNodeList ? Array.from(control) : [control];
    }

    function getField(name) {
        const controls = getControls(name);
        return controls.find(control => control.checked) || controls[0];
    }

    function getErrorBox(name) {
        return Array.from(
            fields.querySelectorAll("[data-error-for]")
        ).find(element => element.dataset.errorFor === name);
    }

    function showNotification(message, type = "success") {
        notification.className = `alert alert-${type}`;
        notification.textContent = message;
    }

    function showFormAlert(message) {
        formAlert.textContent = message;
        formAlert.classList.remove("d-none");
    }

    function clearFormAlert() {
        formAlert.textContent = "";
        formAlert.classList.add("d-none");
    }

    function clearFieldError(name) {
        const errorBox = getErrorBox(name);

        for (const field of getControls(name)) {
            field.classList.remove("is-invalid");
            field.removeAttribute("aria-invalid");
        }

        if (errorBox) {
            errorBox.textContent = "";
        }
    }

    function clearErrors() {
        fields.querySelectorAll("[data-error-for]").forEach(element => {
            clearFieldError(element.dataset.errorFor);
        });

        fields.querySelector(".alert-danger")?.remove();

        clearFormAlert();
    }

    function showFieldError(name, message) {
        const errorBox = getErrorBox(name);

        for (const field of getControls(name)) {
            field.classList.add("is-invalid");
            field.setAttribute("aria-invalid", "true");
        }

        if (errorBox) {
            errorBox.textContent = message;
        }
    }

    function showFieldTab(name) {
        const field = getField(name);

        if (!field) {
            return;
        }

        const pane = field.closest(".tab-pane");

        if (!pane) {
            return;
        }

        const tab = document.getElementById(
            pane.getAttribute("aria-labelledby")
        );

        if (tab && !tab.classList.contains("active")) {
            tab.addEventListener(
                "shown.bs.tab",
                () => field.focus(),
                { once: true }
            );

            bootstrap.Tab.getOrCreateInstance(tab).show();
        } else {
            field.focus();
        }
    }

    function displayErrors(errors) {
        let firstInvalidField = null;
        const generalErrors = [];

        Object.entries(errors || {}).forEach(([name, entries]) => {
            const errorMessage = entries
                .map(entry => entry.message)
                .join(" ");

            if (name === "__all__" || !getErrorBox(name)) {
                generalErrors.push(errorMessage);
                return;
            }

            showFieldError(name, errorMessage);

            if (!firstInvalidField) {
                firstInvalidField = name;
            }
        });

        showFormAlert(
            generalErrors.join(" ")
            || "Please correct the highlighted fields."
        );

        if (firstInvalidField) {
            showFieldTab(firstInvalidField);
        }
    }

    function updateBioCounter() {
        const bio = getField("bio");
        const counter = document.getElementById("profileBioCounter");

        if (bio && counter) {
            counter.textContent = `${bio.value.length} / 500`;
        }
    }

    function releasePreview(name) {
        if (previewURLs.has(name)) {
            URL.revokeObjectURL(previewURLs.get(name));
            previewURLs.delete(name);
        }
    }

    function releaseAllPreviews() {
        for (const name of previewURLs.keys()) {
            releasePreview(name);
        }
    }

    function validateImage(name) {
        const field = getField(name);
        const settings = imageSettings[name];
        const file = field?.files?.[0];

        if (!file) {
            return "";
        }

        if (file.type && !allowedImageTypes.includes(file.type)) {
            return "Only JPG, PNG and WebP images are allowed.";
        }

        if (file.size > settings.maxSize) {
            return `${settings.label} must not exceed ${settings.maxMB} MB.`;
        }

        return "";
    }

    function updateImagePreview(name) {
        const preview = fields.querySelector(
            `[data-image-preview="${name}"]`
        );

        const field = getField(name);
        const settings = imageSettings[name];

        if (!preview || !field || !settings) {
            return;
        }

        const image = preview.querySelector("img");
        const placeholder = preview.querySelector(
            "[data-image-placeholder]"
        );

        const removeField = getField(settings.removeField);
        const file = field.files?.[0];

        releasePreview(name);

        let source = preview.dataset.original || "";
        if (name === "avatar") {
            const picked = fields.querySelector('[name="avatar_logo"]:checked + img');
            if (picked) source = picked.src;
        }

        if (removeField?.checked) {
            source = "";
        } else if (file && !validateImage(name)) {
            source = URL.createObjectURL(file);
            previewURLs.set(name, source);
        }

        if (source) {
            image.src = source;
            image.hidden = false;
            placeholder.hidden = true;
        } else {
            image.removeAttribute("src");
            image.hidden = true;
            placeholder.hidden = false;
        }
    }

    function validateForm() {
        const errors = {};

        const firstName = getField("first_name").value.trim();
        const lastName = getField("last_name").value.trim();
        const gamingName = getField("gaming_name").value.trim();

        if (firstName.length < 2 || firstName.length > 30) {
            errors.first_name = [{
                message: "First name must contain 2–30 characters.",
            }];
        }

        if (lastName.length < 2 || lastName.length > 30) {
            errors.last_name = [{
                message: "Last name must contain 2–30 characters.",
            }];
        }

        if (
            gamingName
            && (gamingName.length < 3 || gamingName.length > 50)
        ) {
            errors.gaming_name = [{
                message: "Gaming name must contain 3–50 characters.",
            }];
        }

        ["bio", "discord_username", "steam_profile"].forEach(name => {
            const field = getField(name);

            if (!field.validity.valid) {
                errors[name] = [{
                    message: field.validationMessage,
                }];
            }
        });

        Object.keys(imageSettings).forEach(name => {
            const error = validateImage(name);

            if (error) {
                errors[name] = [{ message: error }];
            }
        });

        return errors;
    }

    function setLoading(loading) {
        submitting = loading;
        saveButton.disabled = loading;

        saveButton.innerHTML = loading
            ? `<span class="spinner-border spinner-border-sm me-2"
                     aria-hidden="true"></span>Saving...`
            : originalButtonHTML;

        form.setAttribute("aria-busy", String(loading));
    }

    function initializeFields() {
        updateBioCounter();

        Object.keys(imageSettings).forEach(updateImagePreview);
    }

    function restoreFields() {
        releaseAllPreviews();

        fields.innerHTML = savedFieldsHTML;

        clearFormAlert();
        initializeFields();
    }

    fields.addEventListener("input", event => {
        const field = event.target;

        if (field.name) {
            clearFieldError(field.name);
        }

        if (field.name === "bio") {
            updateBioCounter();
        }
    });

    fields.addEventListener("change", event => {
        const field = event.target;
        const name = field.name;

        if (name === "avatar_logo") {
            getField("avatar").value = "";
            clearFieldError("avatar");
            updateImagePreview("avatar");
        }
        if (name === "avatar" && field.files.length) {
            const picked = fields.querySelector('[name="avatar_logo"]:checked');
            if (picked) picked.checked = false;
        }
        if (imageSettings[name]) {
            clearFieldError(name);

            const settings = imageSettings[name];
            const removeField = getField(settings.removeField);

            if (field.files.length && removeField) {
                removeField.checked = false;
            }

            const error = validateImage(name);

            if (error) {
                showFieldError(name, error);
            }

            updateImagePreview(name);
        }

        Object.entries(imageSettings).forEach(([imageName, settings]) => {
            if (name !== settings.removeField) {
                return;
            }

            if (field.checked) {
                getField(imageName).value = "";
                clearFieldError(imageName);
            }

            updateImagePreview(imageName);
        });
    });

    modalElement.addEventListener("shown.bs.modal", event => {
        const selectedTab = event.relatedTarget?.dataset.editTab;

        if (selectedTab) {
            const tab = document.getElementById(selectedTab);

            if (tab) {
                bootstrap.Tab.getOrCreateInstance(tab).show();
            }
        }

        const firstError = Array.from(
            fields.querySelectorAll("[data-error-for]")
        ).find(element => element.textContent.trim());

        if (firstError) {
            showFieldTab(firstError.dataset.errorFor);
        }
    });

    modalElement.addEventListener("hide.bs.modal", event => {
        if (submitting) {
            event.preventDefault();
        }
    });

    modalElement.addEventListener("hidden.bs.modal", () => {
        restoreFields();

        if (updated) {
            profileContent.querySelector(
                '[data-bs-target="#editProfileModal"]'
            )?.focus();

            updated = false;
        }
    });

    form.addEventListener("submit", async event => {
        event.preventDefault();

        if (submitting) {
            return;
        }

        clearErrors();

        const clientErrors = validateForm();

        if (Object.keys(clientErrors).length) {
            displayErrors(clientErrors);
            return;
        }

        const activeTab = profileContent.querySelector(
            "[data-profile-tab].active"
        )?.id;

        const formData = new FormData(form);

        setLoading(true);

        try {
            const response = await fetch(form.action, {
                method: "POST",
                body: formData,
                credentials: "same-origin",
                headers: {
                    "X-Requested-With": "XMLHttpRequest",
                    "Accept": "application/json",
                },
            });

            if (response.status === 403) {
                showFormAlert(
                    "Your session or security token has expired. Refresh the page and try again."
                );
                return;
            }

            if (response.status === 429) {
                showFormAlert(
                    "Too many requests. Please wait before trying again."
                );
                return;
            }

            if (response.status === 401 || response.redirected) {
                showFormAlert(
                    "Your session has expired. Please sign in again."
                );
                return;
            }

            const contentType = response.headers.get(
                "content-type"
            ) || "";

            if (!contentType.includes("application/json")) {
                throw new Error("Unexpected server response.");
            }

            const data = await response.json();

            if (response.status === 400 && data.errors) {
                displayErrors(data.errors);
                return;
            }

            if (!response.ok || !data.success) {
                showFormAlert(
                    data.message || "Unable to update your profile."
                );
                return;
            }

            releaseAllPreviews();

            profileContent.innerHTML = data.profile_html;
            const avatar = profileContent.querySelector(".profile-avatar img");
            if (avatar) {
                document.querySelectorAll("[data-account-avatar]").forEach(img => {
                    img.src = avatar.src;
                });
            }

            savedFieldsHTML = data.fields_html;
            fields.innerHTML = savedFieldsHTML;

            if (activeTab) {
                const tab = document.getElementById(activeTab);

                if (tab) {
                    bootstrap.Tab.getOrCreateInstance(tab).show();
                }
            }

            showNotification(data.message);

            updated = true;

            setLoading(false);
            modal.hide();

        } catch (error) {
            console.error("Profile update failed:", error);

            showFormAlert(
                "Unable to save your profile. Please try again."
            );

        } finally {
            setLoading(false);
        }
    });

    initializeFields();

    const editSection = new URLSearchParams(
        window.location.search
    ).get("edit");

    if (modalElement.dataset.openOnLoad === "true") {
        modal.show();

    } else if (["notifications", "personal", "gaming"].includes(editSection)) {
        modalElement.addEventListener(
            "shown.bs.modal",
            () => {
                const tab = document.getElementById(
                    `edit-${editSection}-tab`
                );

                if (tab) {
                    bootstrap.Tab.getOrCreateInstance(tab).show();
                }
            },
            { once: true }
        );

        modal.show();

        const url = new URL(window.location.href);

        url.searchParams.delete("edit");

        window.history.replaceState(
            window.history.state,
            "",
            url
        );
    }
});