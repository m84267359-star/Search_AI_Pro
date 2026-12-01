function showAgentDelivery(api, json, toast, result, prompt, agentId = "automation") {

    const root = document.getElementById("agent-answer");

    document.getElementById("automation-email-actions")?.remove();

    const emailSteps = (result.steps || []).filter(
        step => step.agent_id === "email" ||
                /email/i.test(String(step.agent || ""))
    );

    const emailStep = emailSteps[emailSteps.length - 1];

    const deliveryRequested =
        /\b(send|share|deliver|email|telegram|forward|notify)\b/i
        .test(prompt);

    if (!emailStep && !deliveryRequested) return;

    const content = String(
        emailStep?.answer || result.answer || ""
    ).trim();

    if (!content) return;

    const panel = document.createElement("section");
    panel.id = "automation-email-actions";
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
        form.replaceChildren();

        window.emailAgentUI?.open();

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

                    const d = await api(
                        "/api/agents/delivery/telegram",
                        json("POST", {
                            agent_id: agentId,
                            content: message.value,
                            delivery_format: format,
                            request_id: requestId,
                            confirmed: true
                        })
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

        toast("Result retained in Agent History");
    };

    requestAnimationFrame(() => {
        if (panel.isConnected) {
            panel.scrollIntoView({
                behavior: "smooth",
                block: "start"
            });
        }
    });
}
