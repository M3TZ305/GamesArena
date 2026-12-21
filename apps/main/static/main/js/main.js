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

});
