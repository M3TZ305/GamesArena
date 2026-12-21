"use strict";

document.addEventListener("DOMContentLoaded", () => {
    const element = document.getElementById("managementModal");
    const content = document.getElementById("managementModalContent");

    if (!element || !content) return;

    const modal = bootstrap.Modal.getOrCreateInstance(element);
    const loading = content.innerHTML;

    const headers = {
        "X-Requested-With": "XMLHttpRequest"
    };

    let controller;
    let submitting = false;

    function showError(message) {
        const error = content.querySelector("[data-management-error]");

        if (error) {
            error.textContent = message;
            error.classList.remove("d-none");
            return;
        }

        content.innerHTML = `
            <div class="modal-header">
                <h5 class="modal-title" id="managementModalTitle">
                    Request failed
                </h5>
                <button type="button"
                        class="btn-close"
                        data-bs-dismiss="modal"
                        aria-label="Close">
                </button>
            </div>
            <div class="modal-body" role="alert"></div>
        `;

        content.querySelector(".modal-body").textContent = message;
    }

    document.addEventListener("click", async event => {
        const trigger = event.target.closest("[data-management-modal]");

        if (!trigger) return;

        event.preventDefault();

        if (submitting) return;

        const url = new URL(trigger.href, window.location.origin);

        if (url.origin !== window.location.origin) return;

        controller?.abort();

        const current = new AbortController();
        controller = current;

        content.innerHTML = loading;
        modal.show();

        try {
            const response = await fetch(url, {
                headers,
                credentials: "same-origin",
                signal: current.signal
            });

            if (response.redirected) {
                window.location.reload();
                return;
            }

            if (!response.ok) {
                throw new Error("Unable to load this form.");
            }

            const html = await response.text();

            if (controller !== current) return;

            content.innerHTML = html;
            content.querySelector(".ann-compose")?.dispatchEvent(new Event("arena:compose", {bubbles: true}));

        } catch (error) {
            if (error.name !== "AbortError" && controller === current) {
                showError(error.message);
            }
        }
    });

    content.addEventListener("submit", async event => {
        const form = event.target.closest("[data-management-form]");

        if (!form) return;

        event.preventDefault();

        if (submitting) return;

        const url = new URL(form.action, window.location.origin);

        if (url.origin !== window.location.origin) return;

        submitting = true;

        const button = form.querySelector('[type="submit"]');

        button.disabled = true;

        try {
            const response = await fetch(url, {
                method: "POST",
                headers,
                credentials: "same-origin",
                body: new FormData(form)
            });

            if (response.redirected) {
                window.location.reload();
                return;
            }

            if (response.status === 422) {
                content.innerHTML = await response.text();
                return;
            }

            if (!response.ok) {
                throw new Error(
                    "Unable to save. Check your permissions and try again."
                );
            }

            const result = await response.json();

            if (!result.success) {
                throw new Error("Unable to save changes.");
            }

            if (document.querySelector(".dashboard-content[data-live-directory]")) {
                submitting = false;
                modal.hide();
                document.dispatchEvent(new Event("arena:refresh"));
            } else {
                window.location.reload();
            }

        } catch (error) {
            showError(error.message);

        } finally {
            submitting = false;
            button.disabled = false;
        }
    });

    element.addEventListener("hide.bs.modal", event => {
        if (submitting) event.preventDefault();
    });

    element.addEventListener("hidden.bs.modal", () => {
        controller?.abort();
        controller = null;
        content.innerHTML = loading;
    });
});