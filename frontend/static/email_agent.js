function mountEmailAgent(api, json, toast) {

    if (document.getElementById("email-agent-panel")) return;

    const panel = document.createElement("section");
    panel.id = "email-agent-panel";
    panel.hidden = true;

    panel.innerHTML = `
        <div class="email-toolbar">
            <span id="email-connection-status"></span>
            <button type="button" id="email-connect-btn">
                Connect Gmail
            </button>
            <button type="button" id="email-history-btn">
                Email History
            </button>
            <button type="button" id="email-compose-btn" hidden>
                Send Email
            </button>
        </div>

        <form id="email-send-form" hidden>
            <h3>Send Email</h3>
            <p id="email-delivery-format" hidden></p>

            <label>From</label>
            <input id="email-sender" readonly>

            <label>Number of recipients</label>
            <input id="email-recipient-count"
                   type="number" min="1" max="50" value="1" required>

            <div id="email-recipients"></div>

            <datalist id="email-contact-list"></datalist>

            <label>CC (Optional)</label>
            <input id="email-cc" placeholder="Comma-separated emails">

            <label>BCC (Optional)</label>
            <input id="email-bcc" placeholder="Comma-separated emails">

            <label>Subject *</label>
            <input id="email-subject" maxlength="500" required>

            <label>Email Body *</label>
            <textarea id="email-body" rows="10" required></textarea>

            <button type="submit" id="email-final-send">
                Send Email
            </button>

            <button type="button" id="email-cancel">
                Cancel
            </button>

            <p id="email-send-status"></p>
        </form>

        <section id="email-history-panel" hidden>
            <h3>Email History</h3>
            <input id="email-history-search"
                   placeholder="Search previous emails">
            <div id="email-history-results"></div>
        </section>
    `;

    document.getElementById("agent-answer").after(panel);

    mountMissingEmailFields();


    const $e = id => document.getElementById(id);

    let requestId = null;
    let deliveryFormat = "text";
    let connected = false;
    let sending = false;
    let contactVersion = 0;
    let historyVersion = 0;

    async function status() {
        const d = await api("/api/email/status");

        connected = d.connected;
        $e("email-sender").value = d.sender;
        $e("email-connection-status").textContent =
            connected ? "Gmail Connected" : "Gmail Not Connected";

        $e("email-connect-btn").textContent =
            connected ? "Reconnect Gmail" : "Connect Gmail";
        // NEXUS_MIXED_LOGIN_V4
        $e("email-connect-btn").title = "Connect " + d.sender + " with Google and allow email sending. No Gmail password is entered in Agentic Nexus.";

        return d;
    }

    function recipients() {
        const root = $e("email-recipients");

        const previous = Array.from(
            root.querySelectorAll("input"),
            input => input.value
        );

        root.replaceChildren();

        const count = Math.max(1, Math.min(
            50, Number($e("email-recipient-count").value) || 1
        ));

        for (let i = 0; i < count; i++) {

            const label = document.createElement("label");
            label.textContent = "Recipient " + (i + 1) + " *";

            const input = document.createElement("input");
            input.type = "email";
            input.required = true;
            input.value = previous[i] || "";
            input.placeholder = "Enter email address";
            input.setAttribute("list", "email-contact-list");
            input.autocomplete = "off";

            let timer;

            input.addEventListener("input", () => {
                clearTimeout(timer);

                timer = setTimeout(async () => {
                    const version = ++contactVersion;

                    try {
                        const d = await api(
                            "/api/email/contacts?q=" +
                            encodeURIComponent(input.value)
                        );

                        if (version !== contactVersion) return;

                        const list = $e("email-contact-list");
                        list.replaceChildren();

                        for (const contact of d.contacts || []) {
                            const option = document.createElement("option");
                            option.value = contact.email;
                            option.label = contact.name || contact.email;
                            list.append(option);
                        }
                    } catch (e) {
                        console.error(e);
                    }
                }, 250);
            });

            root.append(label, input);
        }
    }

    $e("email-recipient-count").onchange = recipients;

    $e("email-connect-btn").onclick = async () => {
        try {
            const d = await api(
                "/api/email/connect",
                json("POST", {})
            );

            window.location.href = d.url;

        } catch (e) {
            toast(e.message);
        }
    };

    $e("email-compose-btn").onclick = async () => {
        try {
            await status();

            if (!connected) {
                return toast("Connect your login Gmail account first");
            }

            requestId = crypto.randomUUID();
            $e("email-send-status").textContent = "";
            $e("email-final-send").disabled = false;
            $e("email-send-form").hidden = false;

            recipients();

        } catch (e) {
            toast(e.message);
        }
    };

    $e("email-cancel").onclick = () => {
        $e("email-send-form").hidden = true;
    };

    function splitEmails(value) {
        return value.split(/[,;\n]/)
            .map(x => x.trim())
            .filter(Boolean);
    }

    $e("email-send-form").onsubmit = async e => {
        e.preventDefault();

        if (sending) return;

        const to = Array.from(
            $e("email-recipients").querySelectorAll("input"),
            x => x.value.trim()
        );

        const cc = splitEmails($e("email-cc").value);
        const bcc = splitEmails($e("email-bcc").value);

        const subject = $e("email-subject").value.trim();
        const body = $e("email-body").value.trim();

        if (!confirm(
            "From: " + $e("email-sender").value +
            "\nTo: " + to.join(", ") +
            "\nCC: " + cc.join(", ") +
            "\nBCC: " + bcc.join(", ") +
            "\nSubject: " + subject +
            "\n\n" + body +
            "\nFormat: " + deliveryFormat.toUpperCase() +
            "\n\nSend this email?"
        )) return;

        sending = true;
        $e("email-final-send").disabled = true;
        $e("email-send-status").textContent = "Sending email...";

        try {
            const d = await api(
                "/api/email/send",
                json("POST", {
                    recipients: to,
                    cc,
                    bcc,
                    subject,
                    body,
                    request_id: requestId,
                    delivery_format: deliveryFormat,
                    confirmed: true
                })
            );

            if (!d.success) throw Error("Sending not confirmed");

            $e("email-send-status").textContent =
                "Email sent successfully";

            $e("email-compose-btn").hidden = true;
            deliveryFormat = "text";
            $e("email-delivery-format").hidden = true;
            $e("email-final-send").textContent = "Send Email";

            showEmailSuccess();

            document.dispatchEvent(
                new CustomEvent("email-agent-sent")
            );

            $e("email-send-form").reset();
            $e("email-send-form").hidden = true;
            $e("email-recipients").replaceChildren();
            $e("email-compose-btn").hidden = true;
            $e("email-history-panel").hidden = false;

            requestAnimationFrame(() => {
                $e("email-history-panel").scrollIntoView({
                    behavior: "smooth",
                    block: "start"
                });
            });

            await status();
            await history();

        } catch (e) {
            $e("email-send-status").textContent =
                e.message + " Check history before retrying.";

        } finally {
            sending = false;
        }
    };

    async function history() {

        const version = ++historyVersion;

        const root = $e("email-history-results");

        try {
            const d = await api(
                "/api/email/history?q=" +
                encodeURIComponent(
                    $e("email-history-search").value
                )
            );

            if (version !== historyVersion) return;

            root.replaceChildren();

            for (const item of d.history || []) {

                const detail = document.createElement("details");
                const title = document.createElement("summary");

                title.textContent =
                    item.subject + " - " + item.status +
                    " - " + (item.delivery_format || "text").toUpperCase();

                const info = document.createElement("pre");

                info.style.whiteSpace = "pre-wrap";

                info.textContent =
                    "From: " + item.sender +
                    "\nTo: " + (item.recipients || []).join(", ") +
                    "\nCC: " + (item.cc || []).join(", ") +
                    "\nBCC: " + (item.bcc || []).join(", ") +
                    "\nDate: " + item.created_at +
                    "\n\n" + item.body;

                const resend = document.createElement("button");

                resend.type = "button";
                resend.textContent = "Resend Email";

                resend.onclick = async () => {

                    if(sending) return;

                    if(!confirm("Reuse this saved email? You can review the recipients before sending.")) return;

                    window.emailMissingFields?.clear();

                    panel.hidden = false;

                    $e("email-subject").value = item.subject;
                    $e("email-body").value = item.body;

                    window.emailAgentUI.setFormat(
                        item.delivery_format || "text"
                    );

                    try{

                        await status();

                        if(!connected){
                            return toast("Connect Gmail first");
                        }

                        requestId = crypto.randomUUID();

                        const savedRecipients = item.recipients || [];

                        $e("email-recipient-count").value =
                            Math.max(1, savedRecipients.length);

                        recipients();

                        $e("email-recipients")
                            .querySelectorAll("input")
                            .forEach((input, index) => {
                                input.value =
                                    savedRecipients[index] || "";
                            });

                        $e("email-cc").value =
                            (item.cc || []).join(", ");

                        $e("email-bcc").value =
                            (item.bcc || []).join(", ");

                        $e("email-send-status").textContent = "";
                        $e("email-final-send").disabled = false;
                        $e("email-send-form").hidden = false;
                        $e("email-history-panel").hidden = true;

                        window.emailMissingFields?.scan();

                        $e("email-send-form").scrollIntoView({
                            behavior: "smooth",
                            block: "start"
                        });

                    }catch(e){

                        toast(e.message);
                    }
                };

                detail.append(title, info, resend);
                root.append(detail);
            }

            if (!root.children.length) {
                root.textContent = "No emails found";
            }

        } catch (e) {
            root.textContent = e.message;
        }
    }

    $e("email-history-btn").onclick = () => {
        $e("email-history-panel").hidden = false;

            requestAnimationFrame(() => {
                $e("email-history-panel").scrollIntoView({
                    behavior: "smooth",
                    block: "start"
                });
            });
        history();
    };

    let historyTimer;

    $e("email-history-search").oninput = () => {
        clearTimeout(historyTimer);
        historyTimer = setTimeout(history, 300);
    };

    window.emailAgentUI = {

        open() {
            panel.hidden = false;
            status().catch(e => toast(e.message));
        },

        setFormat(format) {

            deliveryFormat = format === "pdf" ? "pdf" : "text";

            const label = $e("email-delivery-format");

            label.hidden = false;
            label.textContent = deliveryFormat === "pdf"
                ? "Delivery format: PDF attachment"
                : "Delivery format: Plain text";

            $e("email-final-send").textContent =
                deliveryFormat === "pdf"
                ? "Send PDF via Email"
                : "Send Email";
        },

        close() {

            window.emailMissingFields?.clear();

            deliveryFormat = "text";
            $e("email-delivery-format").hidden = true;
            $e("email-final-send").textContent = "Send Email";
            panel.hidden = true;
            $e("email-send-form").hidden = true;
            $e("email-history-panel").hidden = true;
            $e("email-compose-btn").hidden = true;
            $e("email-recipients").replaceChildren();
            $e("email-contact-list").replaceChildren();
            $e("email-history-results").replaceChildren();
            $e("email-subject").value = "";
            $e("email-body").value = "";
            $e("email-sender").value = "";
            $e("email-cc").value = "";
            $e("email-bcc").value = "";
            $e("email-history-search").value = "";
            $e("email-connection-status").textContent = "";
            $e("email-send-status").textContent = "";
            connected = false;
            requestId = null;
            contactVersion++;
            historyVersion++;
        },

        draft(answer) {

            deliveryFormat = "text";
            $e("email-delivery-format").hidden = true;
            $e("email-final-send").textContent = "Send Email";

            const text = String(answer || "");

            const match = text.match(
                /(?:\*\*)?Subject(?:\*\*)?\s*:\s*(?:\*\*)?([^\n]+)\n/i
            );

            const body = text.split(
                /(?:\*\*)?Email Body(?:\*\*)?\s*:\s*(?:\*\*)?/i
            );

            $e("email-compose-btn").hidden = true;
            $e("email-send-form").hidden = true;

            if (match && body.length > 1 && body[1].trim()) {
                $e("email-subject").value =
                    match[1].replace(/\*\*/g, "").trim();

                $e("email-body").value = body[1].trim();

                $e("email-compose-btn").hidden = false;
            }
        }
    };
}

// EMAIL_INLINE_PROCESSING_V1

(() => {

    let timer = null;
    let started = 0;
    let active = false;

    function updateEmailProgress() {

        const status = document.getElementById(
            'email-send-status'
        );

        if (!status) return;

        const sending = status.textContent
            .trim().toLowerCase()
            .startsWith('sending email');

        let panel = document.getElementById(
            'email-live-progress'
        );

        if (sending && !active) {

            active = true;
            started = performance.now();

            panel = document.createElement('div');
            panel.id = 'email-live-progress';
            panel.className = 'inline-live-progress';

            panel.innerHTML = `
                <div class="inline-progress-heading">
                    <span class="inline-spinner"></span>
                    <strong>Email delivery in progress</strong>
                </div>
                <p>Waiting for server response...</p>
                <div class="ai-processing-bar"></div>
                <small data-elapsed>
                    Elapsed time: 0 seconds
                </small>
            `;

            status.after(panel);

            timer = setInterval(() => {

                panel.querySelector('[data-elapsed]')
                    .textContent = 'Elapsed time: ' +
                    Math.floor(
                        (performance.now() - started) / 1000
                    ) + ' seconds';

            }, 1000);

            panel.scrollIntoView({
                behavior: 'smooth',
                block: 'nearest'
            });

        } else if (!sending && active) {

            active = false;
            clearInterval(timer);
            panel?.remove();

            if (status.getClientRects().length) {

                status.scrollIntoView({
                    behavior: 'smooth',
                    block: 'nearest'
                });

            }
        }
    }

    const observer = new MutationObserver(
        updateEmailProgress
    );

    observer.observe(document.body, {
        subtree: true,
        childList: true,
        characterData: true
    });

    updateEmailProgress();

})();



// EMAIL_REAL_SSE_FRONTEND_V1

(() => {

    const originalFetch = window.fetch.bind(window);

    window.fetch = async function(input, options = {}) {

        const address = input instanceof Request
            ? input.url : String(input);

        const url = new URL(address, location.href);

        if (url.origin !== location.origin ||
            url.pathname !== '/api/email/send') {

            return originalFetch(input, options);
        }

        const progressId = crypto.randomUUID();

        const headers = new Headers(
            options.headers ||
            (input instanceof Request ? input.headers : {})
        );

        headers.set('X-Progress-ID', progressId);

        const events = new EventSource(
            '/api/progress/' + progressId
        );

        events.addEventListener('progress', event => {

            try {

                const data = JSON.parse(event.data);

                const panel = document.getElementById(
                    'email-live-progress'
                );

                const status = panel?.querySelector('p');

                if (status) {
                    status.textContent = data.message;
                }

            } catch (error) {

                console.warn('Invalid progress event');

            }

        });

        events.onerror = () => {

            const panel = document.getElementById(
                'email-live-progress'
            );

            const status = panel?.querySelector('p');

            if (status) {
                status.textContent =
                    'Live updates unavailable. Waiting for email result...';
            }

        };

        try {

            const response = await originalFetch(
                input,
                {...options, headers}
            );

            return response;

        } finally {

            events.close();

        }

    };

})();

