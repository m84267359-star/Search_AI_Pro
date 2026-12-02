
// UNIVERSAL_EMAIL_DIALOG_V1

function openUniversalEmailDialog(emailPanel, anchor) {
    const existing = document.getElementById("universal-email-dialog");

    if (existing) {
        existing.close();
    }

    const dialog = document.createElement("dialog");
    dialog.id = "universal-email-dialog";

    const heading = document.createElement("div");
    heading.className = "universal-email-header";

    const title = document.createElement("strong");
    title.textContent = "Email Delivery";

    const close = document.createElement("button");
    close.type = "button";
    close.textContent = "Close";
    close.setAttribute("aria-label", "Close email dialog");

    heading.append(title, close);
    dialog.append(heading);

    document.getElementById("workspace").append(dialog);
    dialog.append(emailPanel);

    const observer = new MutationObserver(() => {
        if (emailPanel.hidden ||
            document.getElementById("workspace").hidden) {
            if (dialog.open) dialog.close();
        }
    });

    observer.observe(emailPanel, {
        attributes: true,
        attributeFilter: ["hidden"]
    });

    observer.observe(document.getElementById("workspace"), {
        attributes: true,
        attributeFilter: ["hidden"]
    });

    close.onclick = () => dialog.close();

    dialog.addEventListener("close", () => {
        observer.disconnect();
        anchor.after(emailPanel);
        dialog.remove();
    }, {once: true});

    dialog.showModal();
}

function showAgentDelivery(api, json, toast, result, prompt, agentId = "automation", outputRoot = null) {

    const root = outputRoot || document.getElementById("agent-answer");

    root.querySelector(":scope > .agent-delivery-panel")?.remove();

    const emailSteps = (result.steps || []).filter(
        step => step.agent_id === "email" ||
                /email/i.test(String(step.agent || ""))
    );

    const emailStep = emailSteps[emailSteps.length - 1];

    const deliveryRequested =
        /\b(send|share|deliver|email|telegram|forward|notify)\b/i
        .test(prompt);

    

    const content = String(
        emailStep?.answer || result.answer || ""
    ).trim();

    if (!content) return;

    const panel = document.createElement("section");
    if (!outputRoot) panel.id = "automation-email-actions";
    panel.className = "agent-delivery-panel";

    panel.innerHTML = `
        <h3>Would you like to send this result?</h3>
        <p>Select your preferred delivery method.</p>

        <div class="agent-delivery-buttons">
            <button type="button" data-action="email">
                Send via Email
            </button>

            <button type="button" data-action="telegram">
                Send via Telegram
            </button>

            <button type="button" data-action="skip">
                Don't Send
            </button>
        </div>

        <div data-role="delivery-form"></div>
    `;

    root.append(panel);

    const form = panel.querySelector(
        '[data-role="delivery-form"]'
    );

    const emailBtn = panel.querySelector('[data-action="email"]');
    const telegramBtn = panel.querySelector('[data-action="telegram"]');
    const skipBtn = panel.querySelector('[data-action="skip"]');

    let busy = false;
    let version = 0;

    function lock(value) {
        busy = value;

        for (const b of panel.querySelectorAll("button")) {
            b.disabled = value;
        }
    }

    emailBtn.onclick = async () => {

        if (busy) return;

        const format = await chooseDeliveryFormat("Email");

        if (!format || !panel.isConnected) return;

        version++;
        const emailPanel = document.getElementById("email-agent-panel");
        const anchor = document.getElementById("agent-answer");

        if (!emailPanel || !anchor) {
            toast("Email panel is unavailable. Refresh the page and try again.");
            return;
        }

        anchor.after(emailPanel);
        form.replaceChildren();

        window.emailAgentUI?.open();

        if (outputRoot) {
            openUniversalEmailDialog(emailPanel, anchor);
        }

        const draft = emailStep
            ? content
            : "Subject: Search AI Pro Report\n\nEmail Body:\n" + content;

        window.emailAgentUI?.draft(
            format === "pdf"
                ? "Subject: Search AI Pro Report\n\nEmail Body:\n" +
                  String(result.answer || content)
                : draft
        );

        window.emailAgentUI?.setFormat(format);

        const compose = document.getElementById("email-compose-btn");

        if (compose && !compose.hidden) {
            compose.click();
        } else {
            toast("Complete the email subject and body first.");
        }

        document.getElementById("email-agent-panel")
            ?.scrollIntoView({
                behavior: "smooth",
                block: "start"
            });
    };

    telegramBtn.onclick = async () => {

        if (busy) return;

        const format = await chooseDeliveryFormat("Telegram");

        if (!format || !panel.isConnected) return;

        window.emailAgentUI?.close();

        const current = ++version;

        form.textContent = "Checking Telegram connection...";

        try {

            const status = await api("/api/telegram/link");

            if (!panel.isConnected || current !== version) return;

            form.replaceChildren();

            if (!status.linked) {

                const notice = document.createElement("p");

                notice.textContent =
                    "Telegram is not linked. Open the notification bell and link your Telegram account first.";

                form.append(notice);
                return;
            }

            const heading = document.createElement("h3");
            heading.textContent = format === "pdf"
                ? "Telegram PDF Content Preview"
                : "Telegram Message Preview";

            const destination = document.createElement("p");
            destination.textContent = "To: Your linked Telegram account";

            const message = document.createElement("textarea");
            message.rows = 10;
            message.value = format === "pdf"
                ? String(result.answer || content)
                : content;
            message.className = "agent-telegram-message";

            const counter = document.createElement("small");

            const send = document.createElement("button");
            send.type = "button";
            send.textContent = format === "pdf"
                ? "Confirm & Send PDF"
                : "Confirm & Send Text";

            const cancel = document.createElement("button");
            cancel.type = "button";
            cancel.textContent = "Cancel";

            const feedback = document.createElement("p");

            const requestId = crypto.randomUUID();

            function validate() {
                counter.textContent =
                    format === "pdf"
                    ? message.value.length + " / 100000 characters (PDF)"
                    : message.value.length + " / 4096 characters";

                send.disabled =
                    busy ||
                    !message.value.trim() ||
                    message.value.length >
                    (format === "pdf" ? 100000 : 4096);
            }

            message.oninput = validate;

            cancel.onclick = () => {
                if (!busy) form.replaceChildren();
            };

            send.onclick = async () => {

                if (busy || !panel.isConnected) return;

                if (!confirm(
                    "Send this " + format.toUpperCase() +
                    " to your linked Telegram account?"
                )) return;

                lock(true);

                message.disabled = true;
                feedback.textContent = "Sending to Telegram...";

                try {

                    const d = await telegramLiveDelivery(
                        api,
                        json,
                        {
                            agent_id: agentId,
                            content: message.value,
                            delivery_format: format,
                            request_id: requestId,
                            confirmed: true
                        }, feedback
                    );

                    if (!d.success) {
                        throw Error("Delivery not confirmed");
                    }

                    feedback.textContent = "Message sent successfully.";
                    feedback.style.color = "#22c55e";

                    toast("Message sent to Telegram successfully");

                    document.dispatchEvent(
                        new CustomEvent("agent-telegram-sent")
                    );

                } catch (e) {

                    feedback.textContent =
                        e.message + " Check delivery history before retrying.";

                    // Prevent accidental duplicate sending.
                    send.disabled = true;
                    message.disabled = true;

                } finally {

                    busy = false;

                    emailBtn.disabled = false;
                    telegramBtn.disabled = false;
                    skipBtn.disabled = false;
                    cancel.disabled = false;
                }
            };

            form.append(
                heading, destination, message,
                counter, send, cancel, feedback
            );

            validate();

            form.scrollIntoView({
                behavior: "smooth",
                block: "start"
            });

        } catch (e) {
            if (current === version && panel.isConnected) {
                form.textContent = e.message;
            }
        }
    };

    skipBtn.onclick = () => {

        if (busy) return;

        version++;

        window.emailAgentUI?.close();

        panel.remove();

        toast("Response retained");
    };

    requestAnimationFrame(() => {
        if (!outputRoot && panel.isConnected) {
            panel.scrollIntoView({
                behavior: "smooth",
                block: "start"
            });
        }
    });
}


// TELEGRAM_REAL_SSE_FRONTEND_V1

async function telegramLiveDelivery(api, json, payload, feedback) {

    const progressId = crypto.randomUUID();

    const panel = document.createElement("section");

    panel.className = "inline-live-progress";
    panel.setAttribute("role", "status");

    panel.innerHTML = `
        <div class="inline-progress-heading">
            <span class="inline-spinner"></span>
            <strong>Telegram delivery in progress</strong>
        </div>

        <p data-progress aria-live="polite">
            Connecting to server...
        </p>

        <div class="ai-processing-bar"></div>

        <small data-elapsed>
            Elapsed time: 0 seconds
        </small>
    `;

    feedback.after(panel);

    const status = panel.querySelector("[data-progress]");
    const elapsed = panel.querySelector("[data-elapsed]");

    const started = performance.now();

    const timer = setInterval(() => {

        elapsed.textContent = "Elapsed time: " +
            Math.floor(
                (performance.now() - started) / 1000
            ) + " seconds";

    }, 1000);

    const scroll = element => {

        if (!element.isConnected ||
            !element.getClientRects().length) return;

        element.scrollIntoView({
            behavior: matchMedia(
                "(prefers-reduced-motion: reduce)"
            ).matches ? "auto" : "smooth",
            block: "nearest"
        });

    };

    scroll(panel);

    let events = null;

    try {

        events = new EventSource(
            "/api/progress/" + progressId
        );

        events.addEventListener("progress", event => {

            try {
                const data = JSON.parse(event.data);
                status.textContent = data.message;
            } catch (error) {
                console.warn("Invalid Telegram progress event");
            }

        });

        events.onerror = () => {

            status.textContent =
                "Live updates unavailable. Waiting for delivery result...";

        };

    } catch (error) {

        status.textContent =
            "Waiting for Telegram delivery result...";

    }

    try {

        const options = json("POST", payload);

        const headers = new Headers(options.headers || {});

        headers.set("X-Progress-ID", progressId);

        const result = await api(
            "/api/agents/delivery/telegram",
            {
                ...options,
                headers: Object.fromEntries(headers.entries())
            }
        );

        status.textContent = result.success
            ? "Telegram delivery confirmed."
            : "Delivery could not be confirmed.";

        return result;

    } catch (error) {

        status.textContent = "Delivery could not be confirmed.";

        throw error;

    } finally {

        events?.close();

        clearInterval(timer);

        panel.remove();

        requestAnimationFrame(() => scroll(feedback));

    }

}

