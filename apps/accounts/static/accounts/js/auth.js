"use strict";

function initializePasswordToggles() {
    const buttons = document.querySelectorAll(
        "[data-password-target]"
    );

    buttons.forEach((button) => {
        const field = document.getElementById(
            button.dataset.passwordTarget
        );

        if (!field) return;

        button.addEventListener("click", () => {
            const visible = field.type === "password";

            field.type = visible ? "text" : "password";

            const icon = button.querySelector("i");

            icon.className = visible
                ? "bi bi-eye-slash"
                : "bi bi-eye";

            button.setAttribute(
                "aria-label",
                visible ? "Hide password" : "Show password"
            );

            button.setAttribute(
                "aria-pressed",
                String(visible)
            );
        });
    });
}

function initializePasswordStrength() {
    const password = document.getElementById("id_password1");
    const feedback = document.getElementById(
        "passwordStrengthText"
    );

    const bars = document.querySelectorAll(
        "[data-strength-bar]"
    );

    if (!password || !feedback || !bars.length) return;

    function updateStrength() {
        const value = password.value;

        let score = 0;

        if (value.length >= 8) score++;
        if (value.length >= 12) score++;
        if (/[a-z]/.test(value) && /[A-Z]/.test(value)) score++;
        if (/\d/.test(value) && /[^a-zA-Z0-9]/.test(value)) score++;

        if (value.length < 8) {
            score = value.length ? 1 : 0;
        }

        const levels = [
            {
                label: "Enter a password",
                style: "",
                feedback: "",
            },
            {
                label: "Weak password estimate",
                style: "weak",
                feedback: "is-error",
            },
            {
                label: "Fair password estimate",
                style: "fair",
                feedback: "is-warning",
            },
            {
                label: "Good password estimate",
                style: "good",
                feedback: "is-success",
            },
            {
                label: "Strong password estimate",
                style: "strong",
                feedback: "is-success",
            },
        ];

        const level = levels[score];

        bars.forEach((bar, index) => {
            bar.className = index < score ? level.style : "";
        });

        feedback.textContent = level.label;
        feedback.className = `auth-feedback ${level.feedback}`;
    }

    password.addEventListener("input", updateStrength);
    updateStrength();
}

function initializePasswordMatch() {
    const password = document.getElementById("id_password1");
    const confirmation = document.getElementById("id_password2");

    const feedback = document.getElementById(
        "passwordMatchFeedback"
    );

    if (!password || !confirmation || !feedback) return;

    function updateMatch() {
        if (!confirmation.value) {
            feedback.textContent = "";
            feedback.className = "auth-feedback";
            return;
        }

        const matches = password.value === confirmation.value;

        feedback.textContent = matches
            ? "Passwords match."
            : "Passwords do not match.";

        feedback.className = matches
            ? "auth-feedback is-success"
            : "auth-feedback is-error";
    }

    password.addEventListener("input", updateMatch);
    confirmation.addEventListener("input", updateMatch);

    updateMatch();
}

function initializeUsernameCheck() {
    const form = document.getElementById("registerForm");
    const username = document.getElementById("id_username");

    const feedback = document.getElementById(
        "usernameFeedback"
    );

    if (!form || !username || !feedback) return;

    const endpoint = form.dataset.usernameUrl;

    let timeoutId;
    let controller;

    function updateFeedback(message, status = "") {
        feedback.textContent = message;
        feedback.className = `auth-feedback ${status}`;

        username.classList.remove(
            "is-available",
            "is-unavailable"
        );

        if (status === "is-success") {
            username.classList.add("is-available");
        }

        if (status === "is-error") {
            username.classList.add("is-unavailable");
        }
    }

    async function checkUsername(value) {
        controller = new AbortController();

        try {
            const url = new URL(
                endpoint,
                window.location.origin
            );

            url.searchParams.set("username", value);

            const response = await fetch(url, {
                signal: controller.signal,
                headers: {
                    Accept: "application/json",
                },
            });

            if (!response.ok) {
                throw new Error("Username check failed.");
            }

            const data = await response.json();

            // Ignore responses for outdated input values.
            if (username.value.trim() !== value) return;

            updateFeedback(
                data.message,
                data.available ? "is-success" : "is-error"
            );

        } catch (error) {
            if (error.name === "AbortError") return;

            if (username.value.trim() !== value) return;

            updateFeedback(
                "Unable to check availability.",
                "is-warning"
            );
        }
    }

    username.addEventListener("input", () => {
        clearTimeout(timeoutId);

        if (controller) {
            controller.abort();
        }

        const value = username.value.trim();

        if (!value) {
            updateFeedback("Choose a unique username.");
            return;
        }

        if (value.length < 3 || value.length > 30) {
            updateFeedback(
                "Username must contain 3–30 characters.",
                "is-error"
            );

            return;
        }

        updateFeedback("Checking availability...");

        // Debounce requests while the user is typing.
        timeoutId = setTimeout(() => {
            checkUsername(value);
        }, 500);
    });
}

document.addEventListener("DOMContentLoaded", () => {
    initializePasswordToggles();
    initializePasswordStrength();
    initializePasswordMatch();
    initializeUsernameCheck();
});

document.getElementById("registerForm")?.addEventListener("change", event => {
    const form = event.currentTarget;
    const upload = form.elements.namedItem("avatar");
    if (!upload) return;
    if (event.target.name === "avatar_logo") upload.value = "";
    if (event.target === upload) {
        const picked = form.querySelector('[name="avatar_logo"]:checked');
        if (picked) picked.checked = false;
        if (!upload.files.length) form.querySelector('[name="avatar_logo"][value="default"]').checked = true;
    }
});
