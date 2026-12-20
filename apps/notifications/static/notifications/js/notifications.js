"use strict";
document.addEventListener("DOMContentLoaded", () => {
    const root = document.querySelector("#arenaNotifications");
    if (!root) return;
    const bell = root.querySelector("#notificationBell");
    const count = root.querySelector("#notificationCount");
    const items = root.querySelector("#notificationMenuItems");
    const status = root.querySelector("#notificationMenuStatus");
    const results = document.querySelector("#noticeResults");
    const feedback = document.querySelector("#noticeFeedback");
    const channel = "BroadcastChannel" in window ? new BroadcastChannel("arena-inbox") : null;
    const opened = () => bell.getAttribute("aria-expanded") === "true";
    let filter = "all", version = "", busy = false, controller;

    function message(text) {
        status.hidden = !text;
        status.textContent = text;
        if (feedback) feedback.textContent = text;
    }

    function badge(n) {
        count.hidden = n === 0;
        count.textContent = n > 99 ? "99+" : n;
        bell.setAttribute("aria-label", "Notifications, " + n + " unread");
        root.querySelector("[data-new]").textContent = n ? n + " new" : "";
        root.querySelector(".notification-text-button[type=submit]").disabled = !n;
    }

    async function refresh(force = false) {
        if (busy || document.hidden) return;
        controller?.abort();
        controller = new AbortController();
        const options = {signal:controller.signal, cache:"no-store"};
        try {
            const url = new URL(root.dataset.feedUrl, location.origin);
            url.searchParams.set("status", opened() ? filter : "count");
            if (results || opened()) url.searchParams.set("track", "1");
            const response = await fetch(url, options);
            if (response.redirected) return message("Please sign in again.");
            if (!response.ok) throw Error();
            const data = await response.json();
            badge(data.unread_count);
            if (data.html && (force || !items.contains(document.activeElement)) &&
                (force || !items.childElementCount || version !== JSON.stringify(data.version) ||
                 items.dataset.filter !== filter || opened() && !items.dataset.loaded)) {
                items.innerHTML = data.html;
                items.dataset.filter = filter;
                items.dataset.loaded = "yes";
            }
            const next = JSON.stringify(data.version);
            if (results && (force || (version && next !== version))) {
                if (!force && results.querySelector(":checked:not(option),details[open],input:focus")) return;
                const fragment = await fetch(location.href, {...options, headers:{"X-Inbox":"1"}});
                if (!fragment.ok || fragment.redirected) throw Error();
                results.innerHTML = await fragment.text();
            }
            version = next;
        } catch (err) {
            if (err.name !== "AbortError") message("Could not refresh notifications. Please retry.");
        }
    }

    document.addEventListener("click", e => {
        const button = e.target.closest("[data-notification-filter]");
        if (button) {
            filter = button.dataset.notificationFilter;
            root.querySelectorAll("[data-notification-filter]").forEach(b => {
                b.classList.toggle("active", b === button);
                b.setAttribute("aria-pressed", String(b === button));
            });
            refresh();
        }
        if (e.target.closest("[data-close-bell]")) {
            bootstrap.Dropdown.getOrCreateInstance(bell).hide();
            bell.focus();
        }
        if (e.target.closest("[data-reset-channels]")) {
            document.querySelectorAll("[data-channel-default]").forEach(el => el.checked = el.dataset.channelDefault === "1");
            document.querySelectorAll("[name=in_app_enabled],[name=email_enabled]").forEach(el => el.checked = true);
        }
        results?.querySelectorAll(".notice-options[open],.notice-tools details[open]").forEach(el => {
            if (!el.contains(e.target)) el.open = false;
        });
    });

    results?.addEventListener("change", e => {
        if (!e.target.matches("[name=selected],[data-page-all]")) return;
        const boxes = [...results.querySelectorAll("[name=selected]")];
        const all = results.querySelector("[data-page-all]");
        if (e.target === all) boxes.forEach(el => el.checked = all.checked);
        const n = boxes.filter(el => el.checked).length;
        all.checked = n === boxes.length;
        all.indeterminate = n > 0 && !all.checked;
        const button = results.querySelector("#selectedNotices button");
        button.disabled = !n;
        button.textContent = "Delete selected (" + n + ")";
    });

    document.addEventListener("submit", async e => {
        const form = e.target;
        if (!form.matches("[data-notification-ajax]")) return;
        e.preventDefault();
        if (busy) return;
        const body = new FormData(form, e.submitter);
        const question = form.id === "selectedNotices" ? "Delete " + body.getAll("selected").length + " selected notifications?" :
            form.dataset.notificationConfirm || e.submitter?.dataset.ask;
        if (question && !confirm(question)) return;
        busy = true;
        controller?.abort();
        message("");
        try {
            const response = await fetch(form.action, {method:"POST", body, headers:{"X-Requested-With":"XMLHttpRequest"}});
            if (response.redirected || response.status === 403) return message("Refresh the page and sign in again.");
            if (response.status === 404) return message("This notification is no longer available.");
            if (!response.headers.get("content-type")?.includes("application/json")) {
                return message("Could not update your inbox. Refresh and try again.");
            }
            const data = await response.json();
            if (!response.ok) return message(data.error || "Update failed.");
            badge(data.unread_count);
            channel?.postMessage("refresh");
            if (data.redirect_to) {
                const target = new URL(data.redirect_to, location.origin);
                if (target.origin === location.origin) return location.assign(target.href);
            }
            message(data.message || "Inbox updated.");
        } catch (err) {
            message("Could not confirm the update. Refresh your inbox before trying again.");
        } finally {
            busy = false;
            await refresh(true);
        }
    });
    bell.addEventListener("shown.bs.dropdown", () => { message(""); delete items.dataset.loaded; refresh(); });
    document.addEventListener("visibilitychange", () => document.hidden ? controller?.abort() : refresh());
    window.addEventListener("pageshow", e => {if (e.persisted) refresh(true);});
    if (channel) channel.onmessage = () => refresh(true);
    document.addEventListener("arena:report-sent", () => {
        channel?.postMessage("refresh");
        refresh(true);
    });
    refresh();
    setInterval(() => refresh(), 30000);
});
