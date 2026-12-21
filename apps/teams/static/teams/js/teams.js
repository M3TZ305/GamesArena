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
    const filters = document.querySelector("[data-filters]");
    if (filters && matchMedia("(max-width:760px)").matches && !filters.querySelector(".errorlist")) {
        filters.querySelector("details").open = false;
    }
    document.addEventListener("keydown", event => {
        const details = document.querySelector("[data-filters] details");
        if (details && event.key === "Escape") details.open = false;
    });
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
    function updateTimes() {
        for (const node of document.querySelectorAll("[data-until]")) {
            const mins = Math.ceil((Date.parse(node.dataset.until) - Date.now()) / 60000);
            node.textContent = mins > 0 ? "in " + Math.floor(mins / 1440) + "d " +
                Math.floor(mins % 1440 / 60) + "h " + mins % 60 + "m" : "Starting now";
        }
    }
    function setupTeams() {
        const selected = document.querySelector(".th-tabs [aria-current]");
        if (selected) selected.parentElement.scrollLeft = selected.offsetLeft - selected.parentElement.offsetLeft - 16;
        updateTimes();
    }
    setupTeams();
    document.addEventListener("arena:updated", setupTeams);
    if (document.querySelector("[data-until], .th-directory")) setInterval(updateTimes, 30000);
})();
