(() => {
    const motion = window.matchMedia("(prefers-reduced-motion: reduce)");
    let playing = !motion.matches;
    let cleanup;

    function mount() {
        cleanup?.();
        cleanup = null;
        const hero = document.getElementById("homeHeroCarousel");
        if (!hero || !window.bootstrap) return;

        const toggle = hero.querySelector("#homeHeroToggle");
        const timers = hero.querySelectorAll("[data-countdown]");
        const intro = document.getElementById("homeIntro");
        const watch = document.querySelector(".home-intro-trigger");
        let carousel, observer, countdown;
        cleanup = () => {
            clearInterval(countdown);
            observer?.disconnect();
            carousel?.pause();
            carousel?.dispose();
        };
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
            countdown = window.setInterval(updateTimers, 1000);
        }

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
            observer = new MutationObserver(() => {
                if (!intro.open) {
                    video.pause();
                    video.removeAttribute("src");
                    video.load();
                }
                if (carousel) updateToggle();
            });
            observer.observe(intro, {attributes: true, attributeFilter: ["open"]});
        }

        if (!toggle) {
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

    }
    motion.addEventListener("change", () => {
        if (motion.matches && playing) document.getElementById("homeHeroToggle")?.click();
    });
    document.addEventListener("arena:updated", mount);
    mount();
})();
