"use strict";

(() => {
    const root = document.documentElement;
    const key = "gamearena-theme";
    const legacyKey = "gamesarena-theme";

    function readTheme() {
        try {
            for (const name of [key, legacyKey]) {
                const value = localStorage.getItem(name);
                if (value === "light" || value === "dark") return value;
            }
            return "dark";
        } catch {
            return root.dataset.bsTheme || "dark";
        }
    }

    function applyTheme(theme) {
        root.dataset.bsTheme = theme;
        const button = document.getElementById("themeToggle");
        const icon = document.getElementById("themeIcon");
        const dark = theme === "dark";
        if (icon) icon.className = dark ? "bi bi-sun" : "bi bi-moon-stars";
        if (button) {
            button.title = dark ? "Light Mode" : "Dark Mode";
            button.setAttribute("aria-label", dark ? "Switch to light mode" : "Switch to dark mode");
        }
    }

    // Both layouts load this script before CSS to avoid flashing the default theme.
    const restore = () => applyTheme(readTheme());
    restore();
    document.addEventListener("DOMContentLoaded", () => {
        restore();
        document.getElementById("globalSearchModal")?.addEventListener("shown.bs.modal", () => {
            document.getElementById("globalSearchInput")?.focus();
        });
        document.getElementById("themeToggle")?.addEventListener("click", () => {
            const theme = root.dataset.bsTheme === "dark" ? "light" : "dark";
            applyTheme(theme);
            try {
                localStorage.setItem(key, theme);
            } catch {
                // The switch still works on this page when browser storage is blocked.
            }
        });
    });

    window.addEventListener("pageshow", restore);
    window.addEventListener("storage", event => {
        if (event.key === key || event.key === legacyKey || event.key === null) restore();
    });
})();
