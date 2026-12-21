"use strict";
(() => {
    const list = document.querySelector("[data-report-list]");
    if (!list) return;
    let busy = false;
    let previous = list.innerHTML.trim();
    async function refresh() {
        if (document.hidden || busy) return;
        busy = true;
        try {
            const response = await fetch(list.dataset.url, {
                cache: "no-store", headers: {"X-Report": list.dataset.reportList}
            });
            if (response.redirected || !response.ok) return;
            const html = (await response.text()).trim();
            if (html === previous) return;
            const focused = document.activeElement.closest("details")?.id;
            const open = new Map(Array.from(list.querySelectorAll("details"), row => [row.id, row.open]));
            list.innerHTML = html;
            previous = html;
            list.dispatchEvent(new CustomEvent("arena:status", {bubbles: true}));
            for (const row of list.querySelectorAll("details")) {
                if (open.has(row.id)) row.open = open.get(row.id);
                if (row.id === focused) row.querySelector("summary").focus({preventScroll: true});
            }
        } catch {
            // Keep the last known status until the next refresh.
        } finally {
            busy = false;
        }
    }
    document.addEventListener("visibilitychange", refresh);
    window.addEventListener("pageshow", e => { if (e.persisted) refresh(); });
    if ("BroadcastChannel" in window) {
        const channel = new BroadcastChannel("arena-inbox");
        channel.onmessage = refresh;
    }
    setInterval(refresh, 15000);
})();
