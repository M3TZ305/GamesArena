"use strict";
(() => {
    const nav = document.querySelector(".dashboard-navigation");
    const finder = document.getElementById("ws-finder");
    const drawer = document.getElementById("ws-drawer");
    const input = finder.querySelector("input");
    const links = Array.from(nav.querySelectorAll("a"));
    const local = {
        get(key) { try { return localStorage.getItem("arena-nav-" + key); } catch { return null; } },
        set(key, value) { try { localStorage.setItem("arena-nav-" + key, value); } catch { /* Storage disabled */ } }
    };
    const collapse = document.getElementById("ws-collapse");
    function compact(value) {
        document.body.classList.toggle("ws-compact", value);
        collapse.setAttribute("aria-expanded", String(!value));
        for (const group of nav.querySelectorAll("details")) {
            const key = group.querySelector("summary").textContent;
            group.open = value || !!group.querySelector(".active") || local.get(key) !== "false";
        }
    }
    compact(local.get("compact") === "true");
    collapse.addEventListener("click", () => {
        const value = !document.body.classList.contains("ws-compact");
        compact(value);
        local.set("compact", value);
    });
    for (const link of document.querySelectorAll(".dashboard-sidebar .dashboard-nav-link")) {
        link.title = link.textContent.trim();
        link.setAttribute("aria-label", link.title);
    }
    const filterKey = "arena-filter:" + document.body.dataset.workspaceUser + ":" + document.body.dataset.space + ":";
    const recordFilter = document.querySelector("form.ws-filters");
    if (recordFilter) {
        const url = new URL(location.href);
        url.searchParams.delete("export");
        try {
            const key = filterKey + location.pathname;
            if (url.search) sessionStorage.setItem(key, url.search);
            else sessionStorage.removeItem(key);
        } catch { /* Storage disabled */ }
    }
    for (const link of links) {
        const url = new URL(link.href);
        if (!url.pathname.includes("/manage/") || url.search) continue;
        try {
            const saved = sessionStorage.getItem(filterKey + url.pathname);
            if (saved?.startsWith("?")) {
                const params = new URLSearchParams(saved);
                for (const key of ["q", "game", "status"]) {
                    if (params.get(key)) url.searchParams.set(key, params.get(key));
                }
                link.href = url.href;
            }
        } catch { /* Storage disabled */ }
    }
    for (const item of document.querySelectorAll("#attention a.ws-line:not([data-drawer])")) {
        const target = links.find(link => new URL(link.href).pathname === new URL(item.href).pathname);
        const count = item.querySelector(".ws-badge");
        if (target && count) {
            const badge = document.createElement("span");
            badge.className = "ws-nav-count";
            badge.textContent = count.textContent;
            target.append(badge);
        }
    }
    for (const group of nav.querySelectorAll("details")) {
        const key = group.querySelector("summary").textContent;
        group.addEventListener("toggle", () => {
            if (!document.body.classList.contains("ws-compact")) local.set(key, group.open);
        });
    }
    nav.querySelector(".active")?.scrollIntoView({block: "nearest"});
    function search() {
        const results = finder.querySelector(".ws-links");
        results.replaceChildren();
        const term = input.value.trim().toLowerCase();
        for (const link of links) {
            const url = new URL(link.href);
            const target = document.createElement("a");
            const name = link.title;
            if (name.toLowerCase().includes(term)) target.textContent = name;
            else if (url.pathname.includes("/manage/") && !url.pathname.endsWith("/settings/")) {
                url.search = "";
                url.searchParams.set("q", input.value.trim());
                target.textContent = "Search " + name + " for “" + input.value.trim() + "”";
            } else continue;
            target.href = url;
            target.className = "ws-line";
            results.append(target);
        }
        if (!results.children.length) results.textContent = "No matching sections.";
    }
    function openSearch() {
        if (document.querySelector(".modal.show,dialog[open],.offcanvas.show")) return;
        input.value = "";
        search();
        finder.showModal();
        input.focus();
    }
    input.addEventListener("input", search);
    input.addEventListener("keydown", e => {
        if (e.key === "Enter") finder.querySelector(".ws-links a")?.click();
    });
    document.getElementById("ws-search").addEventListener("click", openSearch);
    document.addEventListener("keydown", e => {
        if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === "k") {
            e.preventDefault();
            openSearch();
        }
    });
    let current;
    drawer.addEventListener("close", () => {
        if (!drawer.open) current?.abort();
    });
    document.addEventListener("click", async e => {
        const dialog = e.target.closest("dialog");
        if (dialog && (e.target === dialog || e.target.closest("[data-close-drawer],[data-management-modal]"))) {
            dialog.close();
        }
        const link = e.target.closest("a[data-drawer]");
        if (!link || e.ctrlKey || e.metaKey || e.shiftKey || e.defaultPrevented) return;
        e.preventDefault();
        current?.abort();
        const controller = new AbortController();
        current = controller;
        drawer.textContent = "Loading…";
        drawer.showModal();
        try {
            const response = await fetch(link.href, {
                signal: controller.signal, headers: {"X-Drawer": "1"}, mode: "same-origin"
            });
            if (!response.ok || response.redirected) throw new Error();
            const html = await response.text();
            if (!controller.signal.aborted) {
                drawer.innerHTML = html;
                drawer.scrollTop = 0;
                drawer.querySelector("button")?.focus();
            }
        } catch (error) {
            if (!controller.signal.aborted) location.assign(link.href);
        }
    }, true);
})();
