"use strict";

function initializeOtpTimers() {
    const expiry = document.getElementById("otpExpiry");
    const resend = document.getElementById("otpResend");
    const input = document.getElementById("id_code");

    if (input) {
        input.addEventListener("input", () => {
            input.value = input.value.replace(/[^0-9]/g, "").slice(0, 6);
        });
    }

    if (!expiry && !resend) return;

    const deadline = expiry
        ? Date.parse(expiry.dataset.expiresAt)
        : NaN;

    const resendDeadline = Date.now()
        + Number(resend?.dataset.wait || 0) * 1000;

    function update() {
        if (expiry && Number.isFinite(deadline)) {
            const seconds = Math.max(
                0,
                Math.ceil((deadline - Date.now()) / 1000)
            );

            const minutes = String(
                Math.floor(seconds / 60)
            ).padStart(2, "0");

            const remainder = String(
                seconds % 60
            ).padStart(2, "0");

            expiry.textContent = seconds
                ? `Code expires in ${minutes}:${remainder}`
                : "Code expired";
        }

        if (resend) {
            const seconds = Math.max(
                0,
                Math.ceil((resendDeadline - Date.now()) / 1000)
            );

            resend.disabled = seconds > 0;

            resend.textContent = seconds
                ? `Resend in ${seconds}s`
                : "Resend Code";
        }
    }

    update();
    setInterval(update, 1000);
}

document.addEventListener(
    "DOMContentLoaded",
    initializeOtpTimers
);