(() => {
    const devices = document.getElementById("team-devices");
    if (devices) {
        const supported = JSON.parse(devices.textContent);
        const game = document.getElementById("id_game");
        const platform = document.getElementById("id_platform");
        const update = () => {
            for (const option of platform.options) {
                const hide = !!option.value && !supported[game.value]?.includes(option.value);
                option.disabled = option.hidden = hide;
                if (hide && option.selected) platform.value = "";
            }
        };
        game.addEventListener("change", update);
        update();
    }
    const form = document.querySelector("[data-filters]");
    if (form) {
        const details = form.querySelector("details");
        const mobile = matchMedia("(max-width:760px)");
        if (mobile.matches && !form.querySelector(".errorlist")) details.open = false;
        form.elements.game.addEventListener("change", () => {
            form.elements.mode.value = form.elements.role.value = "";
            form.requestSubmit();
        });
        form.elements.sort.addEventListener("change", () => form.requestSubmit());
        document.addEventListener("keydown", event => {
            if (event.key === "Escape") details.open = false;
        });
    }
    const share = document.querySelector("[data-share]");
    if (share) share.addEventListener("click", async () => {
        const url = location.origin + location.pathname;
        if (navigator.share) {
            try {
                await navigator.share({title: document.title, url});
                return;
            } catch (error) {
                if (error.name === "AbortError") return;
            }
        }
        try {
            await navigator.clipboard.writeText(url);
            const status = document.querySelector("[data-share-status]");
            if (status) {
                status.textContent = "Link copied";
                share.title = "Link copied";
                share.querySelector("i").className = "bi bi-check-lg";
                setTimeout(() => {
                    share.querySelector("i").className = "bi bi-box-arrow-up";
                    share.title = "Share profile";
                    status.textContent = "";
                }, 2000);
            } else {
                share.textContent = "Link copied";
            }
        } catch {
            window.prompt("Copy this profile link", url);
        }
    });
    const selected = document.querySelector(".th-tabs [aria-current]");
    if (selected) selected.parentElement.scrollLeft = selected.offsetLeft - selected.parentElement.offsetLeft - 16;
    for (const node of document.querySelectorAll("[data-until]")) {
        const update = () => {
            const mins = Math.ceil((Date.parse(node.dataset.until) - Date.now()) / 60000);
            node.textContent = mins > 0 ? "in " + Math.floor(mins / 1440) + "d " +
                Math.floor(mins % 1440 / 60) + "h " + mins % 60 + "m" : "Starting now";
        };
        update();
        setInterval(update, 30000);
    }
})();
