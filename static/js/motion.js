"use strict";
(() => {
    const reduced = matchMedia("(prefers-reduced-motion: reduce)");
    const html = document.documentElement;
    const feedback = document.createElement("div");
    feedback.className = "arena-feedback";
    feedback.setAttribute("role", "status");
    document.body.append(feedback);
    let noticeTimer, themeTimer, metrics;
    function notify(message) {
        clearTimeout(noticeTimer);
        feedback.textContent = message;
        noticeTimer = setTimeout(() => feedback.textContent = "", 4000);
    }
    document.getElementById("themeToggle")?.addEventListener("click", () => {
        clearTimeout(themeTimer);
        html.classList.add("arena-theme");
        themeTimer = setTimeout(() => html.classList.remove("arena-theme"), 260);
    }, true);

    // Observe full-page navigation without intercepting links, downloads or POSTs.
    let navigationTimer;
    function endNavigation() {
        clearTimeout(navigationTimer);
        html.classList.remove("arena-navigating");
    }
    window.navigation?.addEventListener("navigate", event => {
        if (event.destination.sameDocument || event.downloadRequest != null) return;
        endNavigation();
        navigationTimer = setTimeout(() => html.classList.add("arena-navigating"), 180);
        event.signal.addEventListener("abort", endNavigation, {once: true});
    });
    window.addEventListener("pageshow", endNavigation);
    window.addEventListener("pagehide", endNavigation);

    function reveal(element, delay = 0) {
        if (!element || reduced.matches || !element.animate) return;
        element.animate([{opacity: 0, translate: "0 6px"}, {opacity: 1, translate: "0 0"}],
            {duration: 220, easing: "ease-out", delay, fill: "backwards"});
    }
    document.addEventListener("arena:status", event => reveal(event.target));
    function animateResults(container) {
        if (reduced.matches) return;
        const cards = container.querySelectorAll(".gx-grid .gx-card, .ga-grid .ga-card, .th-grid .th-card");
        Array.from(cards).slice(0, 6).forEach((card, i) => reveal(card, i * 35));
        if (!cards.length) reveal(container.querySelector("tbody, .ga-empty, .ws-metrics, .leaderboard-table"));
        if (!("IntersectionObserver" in window)) return;
        metrics?.disconnect();
        metrics = new IntersectionObserver(entries => {
            for (const {target, isIntersecting} of entries) {
                if (!isIntersecting) continue;
                metrics.unobserve(target);
                const value = target.textContent.trim();
                if (!/^\d{1,7}$/.test(value) || !Number(value)) continue;
                const start = performance.now();
                function count(now) {
                    const t = Math.max(0, Math.min(1, (now - start) / 450));
                    target.textContent = Math.round(Number(value) * (1 - (1 - t) ** 3));
                    if (t < 1 && target.isConnected && !reduced.matches) requestAnimationFrame(count);
                    else target.textContent = value;
                }
                requestAnimationFrame(count);
            }
        });
        container.querySelectorAll(".ws-metrics .ws-tile strong, [data-count-up]").forEach(node => metrics.observe(node));
    }
    animateResults(document);
    const selector = [
        [".gx-filters", ".gx"], [".cup-search", ".cups"], [".th-directory, .th-search input[name=q]", ".th"],
        [".leaderboard-filters", ".leaderboard-page"], [".dashboard-content form[method=get]", ".dashboard-content"]
    ].find(([marker]) => document.querySelector(marker))?.[1];
    const root = selector && document.querySelector(selector);
    if (!root || !window.fetch || !window.AbortController) return;

    root.dataset.liveDirectory = "";
    const announcement = document.createElement("span");
    announcement.className = "visually-hidden";
    announcement.setAttribute("role", "status");
    root.before(announcement);
    let request, debounce, loading, typing = false;
    let rendered = location.pathname + location.search;
    function cancel() {
        clearTimeout(debounce);
        clearTimeout(loading);
        request?.abort();
        request = null;
        root.removeAttribute("aria-busy");
        html.classList.remove("arena-pending");
    }
    window.addEventListener("pagehide", cancel);
    function formURL(form) {
        const url = new URL(form.action);
        url.search = new URLSearchParams(new FormData(form));
        url.hash = "";
        return url;
    }
    // Keep the native input (including the mobile keyboard) mounted while typing.
    function render(next, form, mode) {
        const replacement = next.querySelector("form:not([method=post])");
        if (mode !== "type" || form?.parentElement !== root || replacement?.parentElement !== next ||
            form.className !== replacement.className) {
            root.replaceChildren(...next.childNodes);
            return;
        }
        while (form.previousSibling) form.previousSibling.remove();
        while (form.nextSibling) form.nextSibling.remove();
        while (replacement.previousSibling) root.insertBefore(next.firstChild, form);
        replacement.remove();
        root.append(...next.childNodes);
    }
    const selectedTab = ":is(.th-tabs, .ga-tabs) a[aria-current]";
    function slideTab(previous) {
        const tab = root.querySelector(selectedTab);
        if (!previous || !tab || reduced.matches || !tab.animate) return;
        const box = tab.getBoundingClientRect();
        if (!box.width || Math.abs(box.top - previous.top) > 8) return;
        tab.style.setProperty("--tab-shift", (previous.left - box.left) + "px");
        tab.style.setProperty("--tab-scale", previous.width / box.width);
        tab.classList.add("arena-moving-tab");
    }
    async function update(url, mode = "push") {
        cancel();
        const controller = new AbortController();
        request = controller;
        root.setAttribute("aria-busy", "true");
        loading = setTimeout(() => html.classList.add("arena-pending"), 180);
        const timeout = setTimeout(() => controller.abort(), 15000);
        try {
            const response = await fetch(url, {signal: controller.signal, cache: "no-store"});
            if (request !== controller) return;
            if (response.redirected) return location.assign(url);
            if (!response.ok) throw Error();
            const doc = new DOMParser().parseFromString(await response.text(), "text/html");
            const next = doc.querySelector(selector);
            if (request !== controller) return;
            if (controller.signal.aborted) throw Error();
            if (!next) return location.assign(url);

            const active = document.activeElement;
            const field = root.contains(active) && active.form?.method === "get" && active.name;
            const caret = field && active.selectionStart;
            const end = field && active.selectionEnd;
            const form = root.querySelector("form:not([method=post])");
            const offset = form?.getBoundingClientRect().top;
            const anchored = form && offset < innerHeight && offset > -form.offsetHeight;
            const nav = active.closest("nav");
            const focusLink = nav && active.href;
            const expanded = root.querySelector("[data-filter]")?.ariaExpanded;
            const details = root.querySelector("[data-filters] details")?.open;
            if (mode !== "pop" && url.href !== location.href) {
                if (mode === "type" && typing) history.replaceState(history.state, "", url);
                else history.pushState(null, "", url);
            }
            typing = mode === "type";
            rendered = url.pathname + url.search;
            const previous = root.querySelector(selectedTab)?.getBoundingClientRect();
            render(next, form, mode);
            document.title = doc.title;
            document.dispatchEvent(new Event("arena:updated"));
            const fresh = root.querySelector("form:not([method=post])");
            if (mode !== "pop" && (mode === "type" || field)) {
                const toggle = root.querySelector("[data-filter]");
                if (toggle && expanded && toggle.ariaExpanded !== expanded) toggle.click();
                const panel = root.querySelector("[data-filters] details");
                if (panel && details !== undefined && !panel.querySelector(".errorlist")) panel.open = details;
            }
            if (field && fresh && !active.isConnected) {
                const control = fresh.elements.namedItem(field);
                control?.focus?.({preventScroll: true});
                if (typeof caret === "number") control?.setSelectionRange(caret, end);
            }
            if (focusLink) {
                Array.from(root.querySelectorAll("nav a")).find(a => a.href === focusLink)?.focus({preventScroll:true});
            }
            if (mode === "page") {
                root.querySelector(".ga-line, .leaderboard-filters, table, .th-grid")?.scrollIntoView({block:"center"});
            } else if (mode !== "pop" && fresh && anchored && !focusLink) {
                window.scrollBy({top: fresh.getBoundingClientRect().top - offset, behavior: "instant"});
            }
            if (focusLink || mode === "pop") slideTab(previous);
            animateResults(root);
            announcement.textContent = root.querySelector(".ga-line, .dashboard-page-heading p, .leaderboard-panel-header")?.textContent.trim() || "Results updated.";
            feedback.textContent = "";
            if (mode === "refresh" && !root.querySelector(".alert")) notify("Changes saved.");
        } catch (error) {
            if (request !== controller) return;
            if (mode === "pop" || mode === "refresh") return location.reload();
            notify("Could not update results. Please try again.");
        } finally {
            clearTimeout(timeout);
            if (request === controller) cancel();
        }
    }
    root.addEventListener("submit", event => {
        const form = event.target;
        if (event.defaultPrevented || form.method !== "get" || new URL(form.action).pathname !== location.pathname) return;
        event.preventDefault();
        update(formURL(form));
    });
    root.addEventListener("change", event => {
        const control = event.target;
        const form = control.form;
        if (form?.method !== "get" || !control.matches("select, input[type=checkbox]")) return;
        if (form.matches("[data-filters]") && control.name === "game") {
            form.elements.mode.value = form.elements.role.value = "";
        }
        form.requestSubmit();
    });
    root.addEventListener("input", event => {
        const input = event.target;
        if (input.form?.method !== "get" || input.name !== "q") return;
        cancel();
        if (!event.isComposing) debounce = setTimeout(() => update(formURL(input.form), "type"), 320);
    });
    root.addEventListener("click", event => {
        const link = event.target.closest("a[href]");
        if (!link || event.defaultPrevented || event.button || event.ctrlKey || event.metaKey || event.shiftKey ||
            event.altKey || link.target || link.hasAttribute("download") || link.origin !== location.origin ||
            link.pathname !== location.pathname || link.hash || link.hasAttribute("data-management-modal")) return;
        const url = new URL(link.href);
        if (url.searchParams.has("export")) return;
        event.preventDefault();
        update(url, url.searchParams.has("page") ? "page" : "push");
    });
    document.addEventListener("arena:refresh", () => update(new URL(location.href), "refresh"));
    window.addEventListener("popstate", () => {
        cancel();
        if (rendered !== location.pathname + location.search) update(new URL(location.href), "pop");
    });
})();
