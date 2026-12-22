"use strict";

(() => {

    const root = document.querySelector(".cups");

    if (!root) return;

    const all = s => Array.from(root.querySelectorAll(s));
    const one = s => root.querySelector(s);

    let countdown, listeners, scopes;
    function setupDirectory() {
        const previousScroll = scopes?.scrollLeft || 0;
        scopes = one(".cup-scopes");
        const current = scopes?.querySelector("[aria-current]");
        if (current && scopes.scrollWidth > scopes.clientWidth) {
            scopes.scrollLeft = previousScroll;
            const rail = scopes.getBoundingClientRect();
            const tab = current.getBoundingClientRect();
            if (tab.left < rail.left + 6) scopes.scrollLeft += tab.left - rail.left - 6;
            else if (tab.right > rail.right - 6) scopes.scrollLeft += tab.right - rail.right + 6;
        }
        clearInterval(countdown);
        listeners?.abort();
        listeners = new AbortController();
        const clocks = all("[data-clock]");
        function tick() {
            for (const clock of clocks) {
                const seconds = Math.ceil(
                    (Date.parse(clock.dataset.clock) - Date.now()) / 1000
                );
                const pair = n => String(
                    Math.floor(n)
                ).padStart(2, "0");
                clock.textContent = seconds <= 0
                    ? "Ended · Refresh"
                    : (seconds >= 86400
                        ? Math.floor(seconds / 86400) + "d "
                        : "") +
                        [
                            seconds / 3600 % 24,
                            seconds / 60 % 60,
                            seconds % 60
                        ].map(pair).join(":");
            }
        }
        if (clocks.length) {
            tick();
            countdown = setInterval(tick, 1000);
        }
        const filter = one("[data-filter]");
        if (filter) {
            const extra = one(".cup-more");
            const badge = filter.querySelector("[data-count]");
            function updateCount() {
                const count = all(".cup-more select, .cup-more input:checked")
                    .filter(input => input.value).length;
                badge.textContent = String(count);
                badge.hidden = count === 0;
            }
            function setExpanded(open) {
                extra.hidden = !open;
                filter.setAttribute("aria-expanded", String(open));
            }
            updateCount();
            setExpanded(!badge.hidden);
            extra.addEventListener("change", updateCount, {signal: listeners.signal});
            window.addEventListener("pageshow", updateCount, {signal: listeners.signal});
            filter.onclick = () => setExpanded(extra.hidden);
        }
    }
    setupDirectory();
    document.addEventListener("arena:updated", setupDirectory);

    if (one("[data-tabs]")) {

        function showPanel() {

            const panels = all("[data-panel]");

            const hash = ({
                "#players": "#participants",
                "#matches": "#bracket",
                "#prizes": "#overview"
            })[location.hash] || location.hash;

            const active = panels.find(
                panel => "#" + panel.id === hash
            ) || panels[0];

            panels.forEach(panel => {

                panel.hidden = panel !== active;

            });

            all("[data-tabs] a").forEach(link => {

                if (link.hash === "#" + active.id) {

                    link.setAttribute("aria-current", "page");

                } else {

                    link.removeAttribute("aria-current");

                }

            });

            if (location.hash) {

                const current = one(
                    "[data-tabs] [aria-current]"
                );

                (current || one("[data-tabs]"))
                    .scrollIntoView({
                        block: "nearest",
                        inline: "center"
                    });

                if (
                    ["#players", "#prizes"].includes(location.hash)
                ) {

                    one(location.hash)?.scrollIntoView();

                }

            }

        }

        window.addEventListener("hashchange", showPanel);

        showPanel();

        one("[data-share]").onclick = async event => {

            const button = event.currentTarget;

            const url = location.origin + location.pathname;

            try {

                await navigator.clipboard.writeText(url);

                button.querySelector("span").textContent = "Copied";

            } catch {

                window.prompt("Copy tournament link", url);

            }

        };

    }

    const form = one("[data-wizard]");

    if (!form) return;

    const panels = all("[data-editor-panel]");
    const stepList = one("[data-wizard-steps]");
    const tabs = Array.from(stepList.children);
    const last = panels.length - 1;
    const progress = one("[data-editor-progress]");
    const data = form.elements;
    const rulesByMode = JSON.parse(one("#cup-rule-options").textContent);

    function showMatchRules() {
        const rules = rulesByMode[data.game_mode.value] || [];
        for (const panel of all("[data-match-rules]")) {
            panel.hidden = !rules.length;
            panel.replaceChildren();
            if (!rules.length) continue;

            const title = document.createElement("strong");
            title.textContent = data.game_mode.selectedOptions[0].text + " match rules";
            const list = document.createElement("ol");
            list.className = "cup-match-rules";
            for (const rule of rules) {
                const item = document.createElement("li");
                item.textContent = rule;
                list.append(item);
            }
            panel.append(title, list);
        }
    }

    let step = Math.max(
        0,
        panels.findIndex(
            panel => panel.querySelector(".errorlist")
        )
    );

    let preview;

    const checkin = one("[data-checkin-toggle]");
    const checkinStart = data.check_in_start;
    const checkinEnd = data.check_in_end;

    const locked = checkinStart.disabled || checkinEnd.disabled;

    const checkinError = one("[data-checkin-fields]")
        .querySelector(".errorlist");

    checkin.checked = Boolean(
        checkinStart.value ||
        checkinEnd.value ||
        checkinError
    );

    checkin.disabled = locked;

    one("[data-checkin-control]").hidden = false;
    one("[data-schedule-preview]").hidden = false;

    function formatTime(value) {

        if (!value) return "Not set";

        const date = new Date(value + "+03:00");

        if (Number.isNaN(date.getTime())) {

            return value.replace("T", " ");

        }

        return new Intl.DateTimeFormat("en-GB", {

            timeZone: "Asia/Riyadh",
            day: "numeric",
            month: "short",
            year: "numeric",
            hour: "numeric",
            minute: "2-digit",
            hour12: true

        }).format(date);

    }

    function syncSchedule() {

        one("[data-checkin-fields]").hidden = !checkin.checked;

        one("[data-checkin-off]").hidden = checkin.checked;

        one("[data-checkin-note]").hidden = !checkin.checked;

        all("[data-checkin-fields] .cup-field-label small")
            .forEach(label => {

                label.hidden = checkin.checked;

            });

        all("[data-checkin-preview]").forEach(item => {

            item.hidden = !checkin.checked;

        });

        if (!locked) {

            checkinStart.required = checkin.checked;
            checkinEnd.required = checkin.checked;

        }

        all("[data-time-for]").forEach(label => {

            label.textContent = formatTime(
                data[label.dataset.timeFor].value
            );

        });

    }

    function riyadhNextMinute() {

        const parts = new Intl.DateTimeFormat("en-GB", {

            timeZone: "Asia/Riyadh",
            year: "numeric",
            month: "2-digit",
            day: "2-digit",
            hour: "2-digit",
            minute: "2-digit",
            hourCycle: "h23"

        }).formatToParts(
            new Date(Date.now() + 60000)
        );

        const time = Object.fromEntries(
            parts.map(part => [
                part.type,
                part.value
            ])
        );

        return time.year + "-" +
            time.month + "-" +
            time.day + "T" +
            time.hour + ":" +
            time.minute;

    }

    function validateSchedule() {

        const {
            registration_start: opens,
            registration_end: closes,
            start_date: start,
            end_date: end
        } = data;

        const inputs = [
            opens,
            closes,
            start,
            end,
            checkinStart,
            checkinEnd
        ];

        inputs.forEach(input => {

            input.setCustomValidity("");
            input.removeAttribute("min");
            input.removeAttribute("max");

        });

        const min = (input, value) => {

            if (value) input.min = value;

        };

        const max = (input, value) => {

            if (value) input.max = value;

        };

        const error = (input, message) => {

            if (!input.disabled) {

                input.setCustomValidity(message);

            }

        };

        const future = riyadhNextMinute();

        closes.removeAttribute("min");
        if (!closes.disabled && closes.value !== closes.dataset.original) {

            min(
                closes,
                [opens.value, future].sort().pop()
            );

            if (
                closes.value &&
                closes.value < future
            ) {

                error(
                    closes,
                    "Choose a future closing time."
                );

            }

        }

        min(start, closes.value);
        min(end, start.value);

        if (
            opens.value &&
            closes.value &&
            closes.value <= opens.value
        ) {

            error(
                closes,
                "Registration must close after it opens."
            );

        }

        if (
            closes.value &&
            start.value &&
            start.value < closes.value
        ) {

            error(
                start,
                "Tournament must start after registration closes."
            );

        }

        if (
            start.value &&
            end.value &&
            end.value <= start.value
        ) {

            error(
                end,
                "Tournament must end after it starts."
            );

        }

        if (checkin.checked) {

            min(checkinStart, closes.value);

            min(
                checkinEnd,
                checkinStart.value || closes.value
            );

            max(checkinStart, start.value);
            max(checkinEnd, start.value);

            if (
                closes.value &&
                checkinStart.value &&
                checkinStart.value < closes.value
            ) {

                error(
                    checkinStart,
                    "Check-in cannot open before registration closes."
                );

            }

            if (
                checkinStart.value &&
                checkinEnd.value &&
                checkinEnd.value <= checkinStart.value
            ) {

                error(
                    checkinEnd,
                    "Check-in must close after it opens."
                );

            }

            if (
                start.value &&
                checkinEnd.value &&
                checkinEnd.value > start.value
            ) {

                error(
                    checkinEnd,
                    "Check-in must close before the tournament starts."
                );

            }

        }

    }

    checkin.addEventListener("change", () => {

        if (!checkin.checked && !locked) {

            checkinStart.value = "";
            checkinEnd.value = "";

        }

        syncSchedule();
        validateSchedule();

    });

    one('[data-editor-panel="schedule"]')
        .addEventListener("input", () => {

            syncSchedule();
            validateSchedule();

        });

    syncSchedule();
    validateSchedule();

    const prizes = [
        data.first,
        data.second,
        data.third
    ];

    const prizePreset = one("[data-prize-preset]");
    const freeEntry = one("[data-free-entry]");
    const prizePreview = one("[data-prize-preview]");

    const prizePanel = one(
        '[data-editor-panel="prizes"]'
    );

    const money = new Intl.NumberFormat("en-SA", {
        minimumFractionDigits: 0,
        maximumFractionDigits: 2
    });

    const cents = input => Math.round(
        (Number(input.value) || 0) * 100
    );

    const sar = amount =>
        money.format(amount / 100) + " SAR";

    freeEntry.checked = false;

    freeEntry.disabled = data.entry_fee.disabled;

    prizePreset.value = prizes.every(
        input => input.value === ""
    ) ? "winner" : "custom";

    prizePreset.disabled = prizes.some(
        input => input.disabled
    );

    one("[data-free-control]").hidden = false;

    one("[data-preset-control]").hidden = false;

    prizePreview.hidden = false;

    function syncFee() {

        if (data.entry_fee.disabled) return;

        const feeField = one('[data-field="entry_fee"]');

        feeField.hidden = freeEntry.checked;

        data.entry_fee.readOnly = freeEntry.checked;

        if (freeEntry.checked) {

            data.entry_fee.value = "0";

        }

    }

    function syncPrizes() {

        const pool = cents(data.prize_pool);

        const automatic =
            prizePreset.value !== "custom";

        if (!prizePreset.disabled) {

            prizes.forEach(input => {

                input.readOnly = automatic;

            });

            if (prizePreset.value === "winner") {

                prizes.forEach((input, index) => {

                    input.value = (
                        (index === 0 ? pool : 0) / 100
                    ).toFixed(2);

                });

            } else if (prizePreset.value === "split") {

                const second = Math.floor(pool * .30);

                const third = Math.floor(pool * .10);

                const amounts = [
                    pool - second - third,
                    second,
                    third
                ];

                prizes.forEach((input, index) => {

                    input.value = (
                        amounts[index] / 100
                    ).toFixed(2);

                });

            }

        }

        const amounts = prizes.map(cents);

        const total = amounts.reduce(
            (sum, amount) => sum + amount,
            0
        );

        const remaining = pool - total;

        data.first.setCustomValidity("");

        let message = "";

        if (remaining !== 0) {

            message = remaining > 0

                ? "Distribute the remaining " +
                    sar(remaining) + "."

                : "Prize amounts exceed the pool by " +
                    sar(-remaining) + ".";

        } else if (
            amounts[0] < amounts[1] ||
            amounts[1] < amounts[2]
        ) {

            message =
                "Higher places must receive at least as much as lower places.";

        }

        if (message && !data.first.disabled) {

            data.first.setCustomValidity(message);

        }

        one("[data-pool-total]").textContent =
            sar(pool);

        one("[data-prize-total]").textContent =
            sar(total);

        one("[data-prize-progress]").value =
            pool > 0

                ? Math.max(
                    0,
                    Math.min(100, total / pool * 100)
                )

                : 0;

        one("[data-prize-balance-label]").textContent =
            remaining < 0
                ? "Over allocated"
                : "Remaining";

        one("[data-prize-balance]").textContent =
            sar(Math.abs(remaining));

        one("[data-prize-status]").textContent =
            message || "Prize pool fully distributed.";

        prizePreview.dataset.state = message

            ? (remaining > 0 ? "pending" : "invalid")

            : "valid";

    }

    freeEntry.addEventListener("change", () => {

        syncFee();

        if (!freeEntry.checked) {

            data.entry_fee.focus();

        }

    });

    prizePanel.addEventListener(
        "input",
        syncPrizes
    );

    prizePreset.addEventListener(
        "change",
        syncPrizes
    );

    syncFee();

    syncPrizes();

    function reviewValue(input) {
        if (input.selectedOptions) return input.selectedOptions[0]?.text;
        if (input.type === "datetime-local") return formatTime(input.value);
        if (input === data.entry_fee && !cents(input)) return "Free";
        if (input === data.entry_fee || input === data.prize_pool || prizes.includes(input)) {
            return sar(cents(input));
        }
        return input.value;
    }

    function review() {
        const box = one(".cup-review-summary");
        box.querySelector("h2").textContent = data.title.value;
        one("[data-summary]").textContent =
            reviewValue(data.game) + " / " + reviewValue(data.max_teams);
        one("[data-review-pool]").textContent = reviewValue(data.prize_pool);
        one("[data-review-entry]").textContent = reviewValue(data.entry_fee);
        one("[data-review-start]").textContent = reviewValue(data.start_date);

        if (preview) {

            URL.revokeObjectURL(preview);

        }

        const file = data.banner.files[0];

        const img = box.querySelector("img");

        const savedBanner = img.dataset.existingBanner;

        const clear = form.querySelector(
            'input[name="banner-clear"]'
        )?.checked;

        img.hidden = !file && (!savedBanner || clear);

        if (file) {

            img.src = preview = URL.createObjectURL(file);

        } else if (savedBanner && !clear) {

            img.src = savedBanner;

        }

        const list = one("[data-review]");

        list.replaceChildren();

        for (const panel of panels.slice(0, last)) {

            const group = document.createElement("section");

            group.className = "cup-review-group";

            const heading = document.createElement("h3");

            heading.textContent =
                panel.querySelector("legend").textContent;

            group.append(heading);

            for (
                const field of panel.querySelectorAll(".cup-field")
            ) {

                const input = field.querySelector(
                    "input:not([type=checkbox]),select,textarea"
                );

                if (!input?.value || input.type === "file") {

                    continue;

                }

                const row = document.createElement("div");

                if (input.type === "textarea") row.className = "cup-review-note";

                const label = document.createElement("span");
                label.textContent = field.querySelector("label").textContent
                    .trim().replace(/(?: \(SAR\))?:$/, "");

                const value = document.createElement("b");
                value.dir = "auto";
                value.textContent = reviewValue(input);

                row.append(label, value);

                group.append(row);

            }

            list.append(group);

        }

    }

    function draw() {
        showMatchRules();

        panels.forEach((panel, index) => {

            panel.hidden = index !== step;

        });

        tabs.forEach((tab, index) => {

            tab.classList.toggle(
                "completed",
                index < step
            );

            if (index === step) {

                tab.setAttribute("aria-current", "step");

            } else {

                tab.removeAttribute("aria-current");

            }

        });

        progress.textContent =
            "Step " + (step + 1) + " of " + panels.length;

        one("[data-back]").hidden = !step;

        one("[data-next]").hidden = step === last;

        all("button[type=submit]").forEach(button => {

            button.hidden = step !== last;

        });

        if (step === last) {

            review();

        }

    }

    function reveal() {

        draw();

        form.scrollIntoView({

            block: "start",

            behavior: window.matchMedia(
                "(prefers-reduced-motion: reduce)"
            ).matches

                ? "auto"

                : "smooth"

        });

    }

    let busy = false;

    let revision = 0;

    function clearErrors(panel) {

        panel.querySelectorAll(
            ".errorlist, .cup-step-error"
        ).forEach(element => {

            element.remove();

        });

        panel.querySelectorAll(
            "[aria-invalid]"
        ).forEach(input => {

            input.removeAttribute("aria-invalid");

        });

    }

    function showErrors(panel, errors) {

        let firstInput;

        for (
            const [name, messages] of Object.entries(errors)
        ) {

            const field = Array.from(
                panel.querySelectorAll("[data-field]")
            ).find(
                element => element.dataset.field === name
            );

            const input = field?.querySelector(
                "input:not([type=checkbox]), select, textarea"
            );

            const list = document.createElement("ul");

            list.className = field
                ? "errorlist"
                : "cup-step-error";

            list.setAttribute("role", "alert");

            for (const message of messages) {

                const item = document.createElement("li");

                item.textContent = message;

                list.append(item);

            }

            if (field) {

                field.append(list);

                if (input) {

                    input.setAttribute(
                        "aria-invalid",
                        "true"
                    );

                    if (!firstInput && !input.disabled) {

                        firstInput = input;

                    }

                }

            } else {

                panel.prepend(list);

            }

        }

        firstInput?.focus();

    }

    function localErrors(panel) {

        const errors = {};

        panel.querySelectorAll(
            "input, select, textarea"
        ).forEach(input => {

            if (
                input.name &&
                input.willValidate &&
                !input.validity.valid
            ) {

                errors[input.name] = [
                    input.validationMessage
                ];

            }

        });

        return errors;

    }

    form.addEventListener("input", () => {

        revision++;

    });

    form.addEventListener("change", () => {

        revision++;

    });

    async function next() {

        if (busy || step === last) return;

        const panel = panels[step];

        validateSchedule();

        syncPrizes();

        clearErrors(panel);

        const errors = localErrors(panel);

        if (Object.keys(errors).length) {

            showErrors(panel, errors);

            return;

        }

        const payload = new FormData(form);

        payload.set(
            "_validate_step",
            panel.dataset.editorPanel
        );

        if (panel.dataset.editorPanel !== "basics") {

            payload.delete("banner");

        }

        const originalRevision = revision;

        const nextButton = one("[data-next]");

        const backButton = one("[data-back]");

        const label = nextButton.innerHTML;

        busy = true;

        nextButton.disabled = true;

        backButton.disabled = true;

        nextButton.textContent = "Checking...";

        try {

            const response = await fetch(form.action, {

                method: "POST",

                body: payload,

                headers: {
                    "X-Requested-With": "XMLHttpRequest"
                }

            });

            if (!response.ok) {

                throw new Error("Validation failed");

            }

            const result = await response.json();

            if (revision !== originalRevision) return;

            if (!result.valid) {

                showErrors(panel, result.errors);

                return;

            }

            step++;

            reveal();

        } catch {

            showErrors(panel, {

                __all__: [
                    "Unable to validate this step. Please try again."
                ]

            });

        } finally {

            busy = false;

            nextButton.disabled = false;

            backButton.disabled = false;

            nextButton.innerHTML = label;

        }

    }

    one("[data-next]").onclick = next;

    one("[data-back]").onclick = () => {

        if (busy) return;

        step--;

        reveal();

    };

    form.noValidate = true;

    form.onsubmit = event => {

        if (busy || step !== last) {

            event.preventDefault();

            if (!busy) next();

            return;

        }

        validateSchedule();

        syncPrizes();

        const invalidStep = panels.findIndex(

            panel => Object.keys(
                localErrors(panel)
            ).length

        );

        if (invalidStep !== -1) {

            event.preventDefault();

            step = invalidStep;

            reveal();

            clearErrors(panels[step]);

            showErrors(
                panels[step],
                localErrors(panels[step])
            );

        }

    };

    stepList.hidden = false;

    progress.hidden = false;

    draw();

})();
