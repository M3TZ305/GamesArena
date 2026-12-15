"use strict";

document.addEventListener("DOMContentLoaded", () => {
    const sidebar = document.getElementById("dashboardSidebar");

    if (!sidebar) {
        return;
    }

    const activeLink = sidebar.querySelector(
        ".dashboard-nav-link.active"
    );

    if (activeLink) {
        activeLink.setAttribute("aria-current", "page");
    }

    sidebar.querySelectorAll("a.dashboard-nav-link").forEach(link => {
        link.addEventListener("click", () => {
            if (window.innerWidth < 992) {
                bootstrap.Offcanvas.getInstance(sidebar)?.hide();
            }
        });
    });
});