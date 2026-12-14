"use strict";
(() => {
    const gallery = document.querySelector(".gx-reel");
    if (gallery && gallery.querySelector("[data-pause]")) {
        const slides = [...gallery.querySelectorAll("[data-slide]")];
        const buttons = [...gallery.querySelectorAll("[data-pick]")];
        const pause = gallery.querySelector("[data-pause]");
        let current = 0;
        let paused = matchMedia("(prefers-reduced-motion: reduce)").matches;
        function select(index) {
            current = index;
            slides.forEach((slide, i) => {
                slide.hidden = i !== index;
                buttons[i].setAttribute("aria-pressed", String(i === index));
            });
        }
        function updatePause() {
            pause.ariaLabel = paused ? "Play slideshow" : "Pause slideshow";
            pause.firstChild.className = paused ? "bi bi-play-fill" : "bi bi-pause-fill";
        }
        updatePause();
        pause.onclick = () => { paused = !paused; updatePause(); };
        buttons.forEach((b,i) => b.onclick = () => select(i));
        setInterval(() => {
            if (!document.hidden && !paused && !gallery.matches(":focus-within,:hover")) {
                select((current + 1) % slides.length);
            }
        }, 7500);
    }
    const search = document.querySelector("[data-search]");
    if (!search) return;
    const input = search.elements.q;
    let timer, pending;
    input.addEventListener("input", () => {
        clearTimeout(timer);
        pending?.abort();
        timer = setTimeout(async () => {
            pending = new AbortController();
            const url = location.pathname + "?" + new URLSearchParams(new FormData(search));
            try {
                const response = await fetch(url, {signal:pending.signal});
                if (!response.ok) return;
                const doc = new DOMParser().parseFromString(await response.text(), "text/html");
                const next = doc.querySelector("#game-results");
                if (next) {
                    document.querySelector("#game-results").replaceWith(next);
                    history.replaceState(null, "", url);
                }
            } catch (error) {
                if (error.name !== "AbortError") search.requestSubmit();
            }
        }, 280);
    });
})();
