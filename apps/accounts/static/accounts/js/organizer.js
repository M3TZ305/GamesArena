"use strict";

function initializeCooldowns() {
    const timers = document.querySelectorAll("[data-cooldown-end]");

    timers.forEach((timer) => {
        const endTime = Date.parse(timer.dataset.cooldownEnd);

        if (Number.isNaN(endTime)) return;

        let intervalId;

        function updateCountdown() {
            const remaining = Math.max(
                0,
                Math.ceil((endTime - Date.now()) / 1000)
            );

            if (remaining === 0) {
                timer.textContent =
                    "Cooldown completed. Refresh to apply again.";

                clearInterval(intervalId);
                return;
            }

            const days = Math.floor(remaining / 86400);
            const hours = Math.floor((remaining % 86400) / 3600);
            const minutes = Math.floor((remaining % 3600) / 60);
            const seconds = remaining % 60;

            timer.textContent =
                `${days}d ${hours}h ${minutes}m ${seconds}s`;
        }

        intervalId = setInterval(updateCountdown, 1000);
        updateCountdown();
    });
}

function initializeCharacterCounters() {
    const counters = document.querySelectorAll(
        "[data-character-count]"
    );

    counters.forEach((counter) => {
        const field = document.getElementById(
            counter.dataset.characterCount
        );

        if (!field) return;

        const maxLength = field.maxLength > 0
            ? field.maxLength
            : 1000;

        function updateCounter() {
            counter.textContent =
                `${field.value.length} / ${maxLength}`;
        }

        field.addEventListener("input", updateCounter);
        updateCounter();
    });
}

function initializeCancellation() {
    const forms = document.querySelectorAll("[data-confirm-cancel]");

    forms.forEach((form) => {
        form.addEventListener("submit", (event) => {
            const confirmed = window.confirm(
                "Are you sure you want to cancel this application?"
            );

            if (!confirmed) {
                event.preventDefault();
            }
        });
    });
}

document.addEventListener("DOMContentLoaded", () => {
    initializeCooldowns();
    initializeCharacterCounters();
    initializeCancellation();
});
