document.addEventListener("DOMContentLoaded", () => {

    const hero = document.getElementById(
        "homeHeroCarousel"
    );

    const toggle = document.getElementById(
        "homeHeroToggle"
    );

    if (!hero || !toggle || !window.bootstrap) {
        return;
    }

    const carousel = new bootstrap.Carousel(hero, {
        interval: 6500,
        ride: false,
        pause: false,
        touch: true,
        wrap: true
    });

    const reducedMotion = window.matchMedia(
        "(prefers-reduced-motion: reduce)"
    );

    let playing = !reducedMotion.matches;

    function updateToggle() {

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

    if (playing) {
        carousel.cycle();
    }

    toggle.hidden = false;

    updateToggle();

    toggle.addEventListener("click", () => {

        playing = !playing;

        if (playing) {
            carousel.cycle();
        } else {
            carousel.pause();
        }

        updateToggle();

    });

    reducedMotion.addEventListener("change", (event) => {

        if (event.matches) {
            playing = false;
            carousel.pause();
            updateToggle();
        }

    });

});