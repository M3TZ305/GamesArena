"use strict";

document.addEventListener("submit", event => {
    if (event.target.matches("[data-cancel-announcement]") && !confirm("Cancel this scheduled announcement?")) {
        event.preventDefault();
    }
});

document.addEventListener("arena:compose", event => {
    const form = event.target;
    const find = selector => form.querySelector(selector);
    const all = selector => form.querySelectorAll(selector);
    const fields = form.elements;
    const events = JSON.parse(find("#ann-events").textContent);
    const submit = find('[type="submit"]');
    const warning = find('[role="alert"]');
    const output = find("output");
    const modal = form.closest(".modal");
    let step = 1;
    let token = "";
    let busy = false;
    let revision = 0;
    let timer;

    function visibility(selector, visible) {
        const block = find(selector);
        block.hidden = !visible;
        block.querySelectorAll("input, select").forEach(input => input.disabled = !visible);
    }

    function sync() {
        const audience = fields.audience.value;
        const tournament = audience === "event";
        const before = fields.timing.value === "before";
        for (const [value, name] of [["user","users"], ["games","games"], ["team","teams"]]) {
            visibility('[data-picker="' + name + '"]', value === audience);
        }
        visibility('[data-for="games"]', audience === "games");
        visibility('[data-for="event"]', tournament);
        find('[data-host="' + (tournament ? "audience" : "message") + '"]').append(find("[data-event]"));
        if (tournament || before) fields.link.value = "event";
        find("[data-link]").hidden = tournament || before;
        visibility("[data-event]", tournament || before || fields.link.value === "event");
        visibility('[data-time="later"]', fields.timing.value === "later");
        visibility('[data-time="before"]', before);
        visibility("[data-confirm]", audience === "all");
    }

    function show(n) {
        step = n;
        output.hidden = n !== 1;
        all("[data-step]").forEach(panel => panel.hidden = Number(panel.dataset.step) !== n);
        all(".ann-progress li").forEach((item, i) => {
            if (i + 1 === n) item.setAttribute("aria-current", "step");
            else item.removeAttribute("aria-current");
        });
        find('[data-action="back"]').hidden = n === 1;
        find('[data-action="draft"]').hidden = n !== 2;
        warning.hidden = true;
        find(".modal-body").scrollTop = 0;
        if (n < 3) {
            token = "";
            fields.confirm_all.checked = false;
            submit.textContent = n === 1 ? "Continue" : "Preview";
        }
    }

    async function request(intent) {
        const body = new FormData(form);
        body.set("intent", intent);
        body.set("token", token);
        const response = await fetch(form.action, {method:"POST", body, headers:{"X-Requested-With":"XMLHttpRequest"}});
        if (!response.headers.get("content-type")?.includes("application/json")) {
            throw new Error("Unable to continue. Check your permissions or reload the page.");
        }
        const result = await response.json();
        if (!response.ok) throw new Error(result.error || "Please try again.");
        return result;
    }

    function updateCount() {
        const version = ++revision;
        clearTimeout(timer);
        output.textContent = "Checking audience…";
        timer = setTimeout(async () => {
            try {
                const result = await request("count");
                if (version === revision) output.textContent = result.count + " active accounts matched";
            } catch (error) {
                if (version === revision) output.textContent = error.message;
            }
        }, 250);
    }

    function preview(result) {
        const icons = {general:"megaphone", tournament:"trophy", reminder:"alarm", important:"exclamation-triangle",
                       maintenance:"tools", game:"controller", recruitment:"people"};
        find(".ann-preview i").className = "bi bi-" + icons[fields.kind.value];
        const values = {
            kind: fields.kind.selectedOptions[0].textContent,
            title: fields.namedItem("title").value,
            message: fields.message.value,
            audience: result.audience,
            delivery: result.count + " unique recipients of " + result.matched + " matched · " +
                result.app + " in-app · " + result.mail + " email",
            time: result.time
        };
        for (const [key, value] of Object.entries(values)) find('[data-value="' + key + '"]').textContent = value;
        const link = find(".ann-preview a");
        link.hidden = !result.link;
        link.href = result.link;
        token = result.token;
        show(3);
        submit.textContent = (fields.timing.value === "now" ? "Send to " : "Schedule for ") + result.count;
    }

    function template() {
        const item = fields.event.disabled ? null : events[fields.event.value];
        const games = Array.from(all('[name="games"]:checked:not(:disabled)'), box => box.closest("label").textContent.trim());
        const game = item?.game || games.join(", ") || "GameArena";
        const title = fields.namedItem("title");
        const messages = {
            general: ["GameArena news", "Here is the latest update from GameArena."],
            maintenance: ["Tournament registration paused", "Tournament registration is temporarily unavailable. We’ll notify you when it reopens."],
            game: [game + " update", "Explore the latest competitions and team openings for " + game + "."],
            recruitment: ["Looking for a " + game + " team?", "Explore open positions and find your next squad."],
            important: ["Important update", "Please review this update before your next match."],
            tournament: [item?.name, game + " · Registration opens " + item?.opening + ". Competition starts " + item?.start + "."],
            reminder: [item?.name + " reminder", "Get your team ready for " + item?.name + " on " + item?.start + "."]
        };
        if (["tournament","reminder"].includes(fields.kind.value) && !item) {
            fields.link.value = "event";
            sync();
            fields.event.focus();
            throw new Error("Choose a tournament, then apply the template.");
        }
        if ((title.value || fields.message.value) && !confirm("Replace your current title and message?")) return;
        [title.value, fields.message.value] = messages[fields.kind.value];
        if (fields.kind.value === "recruitment" && !item) fields.link.value = "teams";
        sync();
    }

    async function act(action) {
        if (busy) return;
        warning.hidden = true;
        try {
            if (action === "back") return show(step - 1);
            if (action === "template") return template();
            busy = true;
            submit.disabled = true;
            form.setAttribute("aria-busy", "true");
            find(".modal-body").inert = true;
            if (action === "draft") {
                location.assign((await request("draft")).redirect);
            } else if (step === 1) {
                if (!(await request("count")).count) throw new Error("No active accounts match this selection.");
                show(2);
            } else if (step === 2) {
                preview(await request("preview"));
            } else {
                location.assign((await request("send")).redirect);
            }
        } catch (error) {
            warning.textContent = error.message;
            warning.hidden = false;
            find(".modal-body").scrollTop = 0;
        } finally {
            busy = false;
            submit.disabled = false;
            form.removeAttribute("aria-busy");
            find(".modal-body").inert = false;
        }
    }
    form.addEventListener("submit", e => { e.preventDefault(); act("next"); });
    form.addEventListener("click", e => {
        const button = e.target.closest("[data-action]");
        if (button) act(button.dataset.action);
    });
    form.addEventListener("change", e => {
        if (!e.target.name || step === 3) return;
        sync();
        if (step === 1) updateCount();
        if (e.target === fields.kind && ["reminder", "tournament"].includes(fields.kind.value)) {
            fields.link.value = "event";
            sync();
        }
    });
    form.addEventListener("input", e => {
        if (e.target.type !== "search") return;
        const query = e.target.value.toLowerCase();
        e.target.parentElement.querySelectorAll(".ann-list label, option[value]:not([value=''])").forEach(row => {
            row.hidden = !row.textContent.toLowerCase().includes(query);
        });
    });
    const preventClose = e => { if (busy) e.preventDefault(); };
    modal.addEventListener("hide.bs.modal", preventClose);
    modal.addEventListener("hidden.bs.modal", () => {
        clearTimeout(timer);
        modal.removeEventListener("hide.bs.modal", preventClose);
    }, {once:true});
    sync();
    show(1);
    updateCount();
});
