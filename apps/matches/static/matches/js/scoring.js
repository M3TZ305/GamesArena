// Filters replace the leaderboard, including its score dialogs.
document.addEventListener("click", event => {
    const trigger = event.target.closest(".ranking-link[aria-controls]");
    if (trigger) {
        const dialog = document.getElementById(trigger.getAttribute("aria-controls"));
        if (dialog?.matches("dialog.ranking-modal")) dialog.showModal();
        return;
    }

    const dialog = event.target.closest("dialog.ranking-modal");
    if (dialog && (event.target === dialog || event.target.closest("[data-ranking-close]"))) {
        dialog.close();
    }
});
