"use strict";
(() => {
    const dialog = document.getElementById("report-dialog");
    if (!dialog) return;
    const body = dialog.querySelector("[data-report-body]");
    const error = dialog.querySelector("[data-report-error]");
    const close = dialog.querySelector(".report-close");
    let loading, sending = false;

    function setForm(html) {
        body.innerHTML = html;
        const form = body.querySelector("[data-report-form]");
        if (!form) throw Error("Unable to load the report form.");
        const category = form.elements.category;
        const details = form.querySelector('[data-field="details"]');
        const submit = form.querySelector('[type="submit"]');
        function showFields() {
            details.hidden = !category.value;
            form.elements.details.disabled = details.hidden;
            submit.disabled = details.hidden;
            form.querySelector("p").hidden = details.hidden;
        }
        category.addEventListener("change", showFields);
        showFields();
        (form.querySelector('[aria-invalid="true"]') || category).focus();
    }

    async function request(url, options) {
        const response = await fetch(url, {...options, cache:"no-store", headers:{"X-Report":"form"}});
        if (response.redirected || response.status === 403) throw Error("Please sign in again to send a report.");
        if (!response.ok) throw Error("This report is unavailable. Please try again later.");
        return response;
    }

    document.addEventListener("click", async event => {
        const link = event.target.closest("a[data-report-open]");
        if (!link || event.defaultPrevented) return;
        event.preventDefault();
        if (dialog.open) return;
        error.hidden = true;
        body.textContent = "Loading report form…";
        dialog.showModal();
        loading = new AbortController();
        try {
            const response = await request(link.href, {signal: loading.signal});
            setForm(await response.text());
        } catch (err) {
            if (err.name !== "AbortError") body.textContent = err.message;
        }
    });

    dialog.addEventListener("submit", async event => {
        event.preventDefault();
        if (sending) return;
        const form = event.target;
        const button = form.querySelector('[type="submit"]');
        error.hidden = true;
        sending = close.disabled = button.disabled = true;
        try {
            const response = await request(form.action, {method:"POST", body:new FormData(form)});
            if (response.status !== 201) return setForm(await response.text());
            const {receipt} = await response.json();
            body.innerHTML = '<div class="report-confirm" role="status"><i class="bi bi-check-circle"></i><h2>Report received</h2><p></p><button class="btn btn-primary" type="button">Done</button></div>';
            body.querySelector("p").textContent = receipt;
            const done = body.querySelector("button");
            done.onclick = () => dialog.close();
            done.focus();
            document.dispatchEvent(new Event("arena:report-sent"));
        } catch (err) {
            error.hidden = false;
            error.textContent = err.message;
        } finally {
            sending = close.disabled = button.disabled = false;
        }
    });
    close.onclick = () => dialog.close();
    dialog.addEventListener("cancel", e => { if (sending) e.preventDefault(); });
    dialog.addEventListener("close", () => {
        loading?.abort();
        body.replaceChildren();
    });
})();
