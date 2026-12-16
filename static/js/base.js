"use strict";

document.addEventListener("DOMContentLoaded", () => {

    const root = document.documentElement;
    const themeToggle = document.getElementById("themeToggle");
    const themeIcon = document.getElementById("themeIcon");

    const THEME_KEY = "gamearena-theme";


    // Get current theme
    function getTheme() {
        return root.dataset.bsTheme === "light"
            ? "light"
            : "dark";
    }


    // Update theme icon
    function updateThemeIcon(theme) {

        if (!themeToggle || !themeIcon) return;

        const isDark = theme === "dark";

        themeIcon.className = isDark
            ? "bi bi-sun"
            : "bi bi-moon-stars";

        themeToggle.title = isDark
            ? "Light Mode"
            : "Dark Mode";

        themeToggle.setAttribute(
            "aria-label",
            isDark
                ? "Switch to light mode"
                : "Switch to dark mode"
        );
    }


    // Change theme
    function setTheme(theme) {

        root.dataset.bsTheme = theme;

        try {
            localStorage.setItem(THEME_KEY, theme);
        } catch {
            // Continue without saving the preference.
        }

        updateThemeIcon(theme);
    }


    // Initialize theme
    updateThemeIcon(getTheme());


    // Theme toggle button
    if (themeToggle) {

        themeToggle.addEventListener("click", () => {

            const newTheme = getTheme() === "dark"
                ? "light"
                : "dark";

            setTheme(newTheme);
        });
    }


    // Synchronize theme across browser tabs
    window.addEventListener("storage", (event) => {

        if (event.key === THEME_KEY) {

            const theme = event.newValue === "light"
                ? "light"
                : "dark";

            root.dataset.bsTheme = theme;

            updateThemeIcon(theme);
        }
    });

    const searchModal = document.getElementById(
        "globalSearchModal"
    );

    const searchInput = document.getElementById(
        "globalSearchInput"
    );

    if (searchModal && searchInput) {
        searchModal.addEventListener("shown.bs.modal", () => {
            searchInput.focus();
        });
    }

});