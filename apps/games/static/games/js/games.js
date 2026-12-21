"use strict";
(() => {
    let rotation;
    function setupGallery() {
        clearInterval(rotation);
        const gallery = document.querySelector(".gx-reel");
        if (!gallery?.querySelector("[data-pause]")) return;
        const slides = [...gallery.querySelectorAll("[data-slide]")];
        const buttons = [...gallery.querySelectorAll("[data-pick]")];
        const pause = gallery.querySelector("[data-pause]");
        let current = 0;
        let paused = true;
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
        rotation = setInterval(() => {
            if (!document.hidden && !paused && !gallery.matches(":focus-within,:hover")) {
                select((current + 1) % slides.length);
            }
        }, 7500);
    }
    setupGallery();
    document.addEventListener("arena:updated", setupGallery);
})();
