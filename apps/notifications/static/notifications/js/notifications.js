document.addEventListener("DOMContentLoaded", () => {
    document.addEventListener("submit", event => {
        const message = event.target.dataset.notificationConfirm;

        if (message && !window.confirm(message)) {
            event.preventDefault();
        }
    });

    const root = document.getElementById("arenaNotifications");

    if (!root) {
        return;
    }

    const bell = document.getElementById("notificationBell");
    const count = document.getElementById("notificationCount");
    const items = document.getElementById("notificationMenuItems");
    const status = document.getElementById("notificationMenuStatus");

    let currentFilter = "all";
    let refreshController = null;
    let submitting = false;
    let sessionExpired = false;

    function updateCount(value) {
        count.textContent = value > 99 ? "99+" : value;
        count.hidden = value === 0;

        bell.setAttribute(
            "aria-label",
            `Notifications, ${value} unread`
        );
    }

    function showStatus(message) {
        status.textContent = message;
        status.hidden = !message;
    }

    async function refreshNotifications() {
        if (
            document.hidden
            || submitting
            || sessionExpired
        ) {
            return;
        }

        refreshController?.abort();

        const controller = new AbortController();

        refreshController = controller;

        const url = new URL(
            root.dataset.feedUrl,
            window.location.origin
        );

        url.searchParams.set("status", currentFilter);

        try {
            const response = await fetch(url, {
                method: "GET",
                credentials: "same-origin",
                cache: "no-store",
                signal: controller.signal,
                headers: {
                    "Accept": "application/json",
                },
            });

            if (response.redirected || response.status === 401) {
                sessionExpired = true;
                showStatus("Please sign in again.");
                return;
            }

            if (!response.ok) {
                throw new Error("Unable to load notifications.");
            }

            const data = await response.json();

            if (
                controller.signal.aborted
                || refreshController !== controller
            ) {
                return;
            }

            updateCount(data.unread_count);

            if (!items.contains(document.activeElement)) {
                items.innerHTML = data.html;
            }

            showStatus("");

        } catch (error) {
            if (error.name !== "AbortError") {
                showStatus("Unable to load notifications.");
            }

        } finally {
            if (refreshController === controller) {
                refreshController = null;
            }
        }
    }

    root.addEventListener("click", event => {
        const button = event.target.closest(
            "[data-notification-filter]"
        );

        if (!button) {
            return;
        }

        currentFilter = button.dataset.notificationFilter;

        root.querySelectorAll(
            "[data-notification-filter]"
        ).forEach(item => {
            const active = item === button;

            item.classList.toggle("active", active);
            item.setAttribute("aria-pressed", String(active));
        });

        refreshNotifications();
    });

    root.addEventListener("submit", async event => {
        const form = event.target.closest(
            "[data-notification-ajax]"
        );

        if (!form) {
            return;
        }

        event.preventDefault();

        if (submitting || sessionExpired) {
            return;
        }

        submitting = true;

        refreshController?.abort();

        const button = form.querySelector(
            'button[type="submit"]'
        );

        button.disabled = true;

        try {
            const response = await fetch(form.action, {
                method: "POST",
                body: new FormData(form),
                credentials: "same-origin",
                headers: {
                    "X-Requested-With": "XMLHttpRequest",
                    "Accept": "application/json",
                },
            });

            if (
                response.redirected
                || response.status === 401
            ) {
                sessionExpired = true;
                showStatus("Please sign in again.");
                return;
            }

            if (response.status === 403) {
                showStatus(
                    "Your session has expired. Refresh the page."
                );

                return;
            }

            if (!response.ok) {
                throw new Error("Notification action failed.");
            }

            const data = await response.json();

            updateCount(data.unread_count);

            if (data.redirect_to) {
                const destination = new URL(
                    data.redirect_to,
                    window.location.origin
                );

                if (destination.origin === window.location.origin) {
                    window.location.assign(destination.href);
                    return;
                }
            }

            if (items.contains(document.activeElement)) {
                bell.focus();
            }

            submitting = false;

            await refreshNotifications();

        } catch (error) {
            showStatus(
                "Unable to update notifications. Please try again."
            );

        } finally {
            submitting = false;
            button.disabled = false;
        }
    });

    bell.addEventListener(
        "shown.bs.dropdown",
        refreshNotifications
    );

    document.addEventListener("visibilitychange", () => {
        if (document.hidden) {
            refreshController?.abort();
        } else {
            refreshNotifications();
        }
    });

    refreshNotifications();

    window.setInterval(
        refreshNotifications,
        30000
    );
});