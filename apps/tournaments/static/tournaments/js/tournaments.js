"use strict";

(() => {
    const root = document.querySelector(".cups");
    if (!root) return;
    const all = s => Array.from(root.querySelectorAll(s));
    const one = s => root.querySelector(s);
    const slides = all("[data-slide]");
    if (slides.length > 1) {
        let current = 0, paused = matchMedia("(prefers-reduced-motion: reduce)").matches;
        const control = one("[data-pause]");
        function shift(step) {
            current = (current + step + slides.length) % slides.length;
            slides.forEach((slide, index) => slide.hidden = current !== index);
        }
        function update() {
            control.firstChild.className = paused ? "bi bi-play-fill" : "bi bi-pause-fill";
            control.ariaLabel = paused ? "Play rotation" : "Pause rotation";
        }
        update();
        control.onclick = () => { paused = !paused; update(); };
        all("[data-step]").forEach(b => b.onclick = () => shift(Number(b.dataset.step)));
        setInterval(() => {
            if (!paused && !document.hidden && !one(".cup-reel").matches(":focus-within, :hover")) shift(1);
        }, 8000);
    }
    const clocks = all("[data-clock]");
    function tick() {
        for (const clock of clocks) {
            const seconds = Math.ceil((Date.parse(clock.dataset.clock) - Date.now()) / 1000);
            const pair = n => String(Math.floor(n)).padStart(2,"0");
            clock.textContent = seconds <= 0 ? "Ended · Refresh" :
                (seconds >= 86400 ? Math.floor(seconds / 86400) + "d " : "") +
                [seconds / 3600 % 24, seconds / 60 % 60, seconds % 60].map(pair).join(":");
        }
    }
    if (clocks.length) { tick(); setInterval(tick, 1000); }

    const filter = one("[data-filter]");
    if (filter) {
        const extra = one(".cup-more");
        extra.hidden = !all(".cup-more select, .cup-more input:checked").some(input => input.value);
        filter.ariaExpanded = String(!extra.hidden);
        filter.onclick = () => { extra.hidden = !extra.hidden; filter.ariaExpanded = String(!extra.hidden); };
    }
    if (one("[data-tabs]")) {
        function showPanel() {
            const panels = all("[data-panel]");
            const hash = ({"#players":"#participants", "#matches":"#bracket", "#prizes":"#overview"})[location.hash] || location.hash;
            const active = panels.find(p => "#" + p.id === hash) || panels[0];
            panels.forEach(p => p.hidden = p !== active);
            all("[data-tabs] a").forEach(a => {
                if (a.hash === "#" + active.id) a.setAttribute("aria-current","page");
                else a.removeAttribute("aria-current");
            });
            if (location.hash) {
                const current = one("[data-tabs] [aria-current]");
                (current || one("[data-tabs]")).scrollIntoView({block:"nearest", inline:"center"});
                if (["#players", "#prizes"].includes(location.hash)) one(location.hash)?.scrollIntoView();
            }
        }
        window.addEventListener("hashchange", showPanel);
        showPanel();
        one("[data-share]").onclick = async e => {
            const button = e.currentTarget;
            const url = location.origin + location.pathname;
            try {
                await navigator.clipboard.writeText(url);
                button.textContent = "Link copied";
            } catch { window.prompt("Copy tournament link", url); }
        };
    }
    const form = one("[data-wizard]");
    if (!form) return;
    const panels = all("fieldset");
    const last = panels.length - 1;
    let step = Math.max(0, panels.findIndex(p => p.querySelector(".errorlist")));
    let preview;
    function review() {
        const data = form.elements;
        const box = one(".cup-banner");
        box.querySelector("h2").textContent = data.title.value;
        one("[data-summary]").textContent = data.game.selectedOptions[0].text + " / " + data.max_teams.selectedOptions[0].text;
        box.querySelector("p").textContent = data.prize_pool.value + " SAR pool · " + (data.entry_fee.value || "0") + " SAR entry · " + data.start_date.value.replace("T", " ");
        if (preview) URL.revokeObjectURL(preview);
        const file = data.banner.files[0];
        const img = box.querySelector("img");
        img.hidden = !file;
        if (file) img.src = preview = URL.createObjectURL(file);
        const list = one("[data-review]");
        list.replaceChildren();
        for (const field of all(".ga-field")) {
            const input = field.querySelector("input:not([type=checkbox]),select,textarea");
            if (!input?.value || input.type === "file") continue;
            const row = document.createElement("div");
            row.className = "ga-row";
            const value = document.createElement("b");
            value.textContent = input.selectedOptions ? input.selectedOptions[0].text : input.value;
            row.append(field.querySelector("label").textContent, value);
            list.append(row);
        }
    }
    function draw() {
        panels.forEach((p,i) => p.hidden = i !== step);
        all(".ga-tabs span").forEach((tab,i) => tab.classList.toggle("selected", i === step));
        one("[data-back]").hidden = !step;
        one("[data-next]").hidden = step === last;
        all("button[type=submit]").forEach(button => button.hidden = step !== last);
        if (step === last) review();
    }
    function next() {
        const invalid = panels[step].querySelector(":invalid");
        if (invalid) return invalid.reportValidity();
        if (step < last) { step++; draw(); form.scrollIntoView(); }
    }
    one("[data-next]").onclick = next;
    one("[data-back]").onclick = () => { step--; draw(); form.scrollIntoView(); };
    form.noValidate = true;
    form.onsubmit = e => { if (step !== last) { e.preventDefault(); next(); } };
    draw();
})();
