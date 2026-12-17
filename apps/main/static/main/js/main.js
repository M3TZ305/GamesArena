document.addEventListener("DOMContentLoaded", () => {

    const motion = window.matchMedia("(prefers-reduced-motion: reduce)");
    const rail = document.querySelector(".game-rail");
    if (rail) {
        const arrows = document.querySelectorAll("[data-scroll]");
        function syncArrows() {
            for (const arrow of arrows) {
                arrow.disabled = arrow.dataset.scroll === "-1"
                    ? rail.scrollLeft <= 1
                    : rail.scrollLeft + rail.clientWidth >= rail.scrollWidth - 1;
            }
        }
        for (const arrow of arrows) {
            arrow.addEventListener("click", () => {
                rail.scrollBy({
                    left: (rail.clientWidth + 16) * Number(arrow.dataset.scroll),
                    behavior: motion.matches ? "instant" : "smooth"
                });
            });
        }
        rail.addEventListener("scroll", syncArrows, {passive: true});
        window.addEventListener("resize", syncArrows);
        syncArrows();
    }

    const timers = document.querySelectorAll("[data-countdown]");
    function updateTimers() {
        for (const timer of timers) {
            const seconds = Math.ceil((Date.parse(timer.dateTime) - Date.now()) / 1000);
            if (seconds <= 0) {
                if (timer.isConnected) timer.parentElement.textContent = "Scheduled start reached";
                continue;
            }
            const time = [Math.floor(seconds / 3600), Math.floor(seconds / 60) % 60, seconds % 60];
            timer.textContent = time.map(n => String(n).padStart(2, "0")).join(":");
        }
    }
    if (timers.length) {
        updateTimers();
        window.setInterval(updateTimers, 1000);
    }

    if (!motion.matches && "IntersectionObserver" in window) {
        const observer = new IntersectionObserver(entries => {
            for (const entry of entries) {
                if (!entry.isIntersecting) continue;
                const element = entry.target;
                observer.unobserve(element);
                const label = element.textContent;
                const total = Number(label.replaceAll(",", ""));
                if (!Number.isFinite(total)) continue;
                const start = performance.now();
                function frame(now) {
                    const progress = Math.min(1, Math.max(0, (now - start) / 650));
                    element.textContent = progress === 1 ? label :
                        Math.round(total * (1 - (1 - progress) ** 3)).toLocaleString("en-US");
                    if (progress < 1) requestAnimationFrame(frame);
                }
                requestAnimationFrame(frame);
            }
        });
        document.querySelectorAll("[data-total]").forEach(el => observer.observe(el));
    }

    const hero = document.getElementById(
        "homeHeroCarousel"
    );

    const toggle = document.getElementById(
        "homeHeroToggle"
    );

    const intro = document.getElementById("homeIntro");
    const watch = document.querySelector(".home-intro-trigger");
    let carousel;
    let playing = !motion.matches;

    if (watch && intro?.showModal) {
        const video = intro.querySelector("video");
        const error = intro.querySelector("[role=status]");
        watch.hidden = false;
        watch.addEventListener("click", () => {
            const light = document.documentElement.dataset.bsTheme === "light";
            error.hidden = true;
            video.hidden = false;
            intro.showModal();
            video.src = light ? video.dataset.light : video.dataset.dark;
            // Native controls remain available if autoplay is restricted.
            video.play().catch(() => {});
        });
        video.addEventListener("error", () => {
            if (!intro.open) return;
            video.hidden = true;
            error.hidden = false;
        });
        video.addEventListener("ended", () => intro.close());
        intro.querySelector("button").addEventListener("click", () => intro.close());
        intro.addEventListener("click", event => {
            if (event.target === intro) intro.close();
        });
        // Follow the actual dialog state, including Escape and rapid reopening.
        const visibility = new MutationObserver(() => {
            if (!intro.open) {
                video.pause();
                video.removeAttribute("src");
                video.load();
            }
            if (carousel) updateToggle();
        });
        visibility.observe(intro, {attributes: true, attributeFilter: ["open"]});
    }

    if (!hero || !toggle || !window.bootstrap) {
        return;
    }

    carousel = new bootstrap.Carousel(hero, {
        interval: 6500,
        ride: false,
        pause: false,
        touch: true,
        wrap: true
    });

    function updateToggle() {
        const active = playing && !intro?.open;
        if (active) carousel.cycle();
        else carousel.pause();
        hero.classList.toggle("paused", !active);
        toggle.innerHTML = playing
            ? '<i class="bi bi-pause-fill"></i>'
            : '<i class="bi bi-play-fill"></i>';

        toggle.setAttribute(
            "aria-label",
            playing
                ? "Pause carousel"
                : "Play carousel"
        );

    }

    toggle.hidden = false;

    updateToggle();

    toggle.addEventListener("click", () => {

        playing = !playing;

        updateToggle();

    });

    motion.addEventListener("change", (event) => {

        if (event.matches) {
            playing = false;
            updateToggle();
        }

    });

});
