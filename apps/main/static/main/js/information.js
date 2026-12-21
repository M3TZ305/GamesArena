"use strict";
(() => {
    const category = document.querySelector("#request select[name=category]");
    if (category) {
        const topics = document.querySelectorAll("[data-topic]");
        function highlight() {
            for (const link of topics) {
                if (link.dataset.topic === category.value) link.setAttribute("aria-current", "true");
                else link.removeAttribute("aria-current");
            }
        }
        for (const link of topics) {
            link.addEventListener("click", event => {
                if (event.ctrlKey || event.metaKey || event.shiftKey || event.altKey) return;
                event.preventDefault();
                category.value = link.dataset.topic;
                highlight();
                history.replaceState(history.state, "", link.href);
                category.focus({preventScroll: true});
                document.getElementById("request").scrollIntoView();
            });
        }
        category.addEventListener("change", highlight);
        highlight();
    }

    const copy = document.querySelector("[data-copy]");
    if (copy && navigator.clipboard?.writeText) {
        copy.hidden = false;
        copy.onclick = async () => {
            const status = copy.nextElementSibling;
            try {
                await navigator.clipboard.writeText(copy.previousElementSibling.textContent.trim());
                status.textContent = "Copied";
            } catch {
                status.textContent = "Select the address to copy it manually.";
            }
        };
    }

    const button = document.querySelector("[data-expand]");
    if (button) {
        const sections = [...document.querySelectorAll(".info-list details")];
        function refresh() {
            button.textContent = sections.every(section => section.open) ? "Collapse all" : "Expand all";
        }
        button.hidden = false;
        button.onclick = () => {
            const expand = sections.some(section => !section.open);
            sections.forEach(section => section.open = expand);
        };
        sections.forEach(section => section.addEventListener("toggle", refresh));
        refresh();
    }
})();
