(function () {
    "use strict";

    function initializeWebsiteTesting() {

        const el = id => document.getElementById(id);
        const page = el("website-testing-page");
        const workspace = el("workspace");

        if (!page || !workspace) return;

        const base = "/api/website-testing";

        let busy = false;
        let epoch = 0;
        let activeReportId = null;

        function node(tag, value, className) {

            const element = document.createElement(tag);

            if (value !== undefined) {
                element.textContent = String(value);
            }

            if (className) {
                element.className = className;
            }

            return element;
        }

        function button(label, action) {

            const element = node("button", label);
            element.type = "button";

            element.addEventListener("click", () => {
                perform(action);
            });

            return element;
        }

        function status(message) {
            el("wt-status").textContent = message;
        }

        function setBusy(value) {

            busy = value;

            el("wt-run").disabled = value;
            el("wt-refresh").disabled = value;
            el("wt-clear").disabled = value;
            el("wt-url").disabled = value;
            el("wt-html").disabled = value;
        }

        async function perform(action) {

            if (busy || workspace.hidden) return;

            const version = epoch;

            setBusy(true);

            try {

                await action(version);

            } catch (error) {

                if (version === epoch) {
                    status(error.message || "Request failed.");
                }

            } finally {

                if (version === epoch) {
                    setBusy(false);
                }
            }
        }

        
    // WEBSITE_CHECKLIST_V3

    let checklistJob = null;

    function stopWebsiteChecklist() {
        checklistJob?.close();
        checklistJob = null;
    }

    async function runWebsiteWithChecklist(body) {

        stopWebsiteChecklist();

        const progressId = crypto.randomUUID();
        const manual = typeof body.html === "string";

        // WEBSITE_BROWSER_CHECKLIST_V1

        const browserRequested = !manual &&
            Boolean(el("wt-browser-audit")?.checked);

        if (browserRequested) {

            if (!confirm(
                "Confirm that you have permission to perform " +
                "browser testing on this website."
            )) {
                throw new Error("Browser testing cancelled.");
            }
        }

        body = {
            ...body,
            browser_audit: browserRequested
        };

        const stages = [
            ["validate", "Validating website URL", false],
            ["fetch", "Fetching website HTML", manual],
            ["links", "Checking internal links", manual || !body.check_links],
            ["seo", "Analyzing SEO and accessibility", false],
            ["security", "Analyzing security headers", manual],
            ["performance", "Preparing performance results", manual],
            ["browser", "Browser testing and screenshots", !browserRequested],
            ["ai", "Generating AI recommendations", !body.ai_analysis],
            ["save", "Saving testing report", false]
        ];

        const panel = document.createElement("section");

        panel.id = "wt-live-progress";
        panel.className = "wt-card wt-live-progress";

        panel.innerHTML = `
            <div class="wt-progress-heading">
                <span class="wt-progress-spinner"></span>
                <strong>Website Testing in Progress</strong>
            </div>

            <div class="wt-progress-track">
                <div class="wt-progress-bar"></div>
            </div>

            <div class="wt-stage-list"></div>

            <div class="wt-progress-footer">
                <small data-elapsed>Elapsed time: 0 seconds</small>
                <small data-count></small>
            </div>

            <p class="wt-current-message" role="status">
                Connecting to testing service...
            </p>
        `;

        const form = el("wt-form");

        if (form) {
            form.after(panel);
        } else {
            el("website-testing-page").prepend(panel);
        }

        const list = panel.querySelector(".wt-stage-list");
        const bar = panel.querySelector(".wt-progress-bar");
        const message = panel.querySelector(".wt-current-message");
        const elapsed = panel.querySelector("[data-elapsed]");
        const count = panel.querySelector("[data-count]");

        const states = {};
        const rows = {};

        const icons = {
            completed: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><circle cx="12" cy="12" r="9"/><path d="m8 12 3 3 5-6"/></svg>',
            running: '<span class="wt-stage-spinner"></span>',
            pending: '<span class="wt-stage-dot"></span>',
            skipped: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><circle cx="12" cy="12" r="9"/><path d="M8 12h8"/></svg>'
        };

        for (const [id, label, skip] of stages) {

            states[id] = skip ? "skipped" : "pending";

            const row = document.createElement("div");
            row.className = "wt-stage-row";

            const icon = document.createElement("span");
            icon.className = "wt-stage-icon";
            icon.setAttribute("aria-hidden", "true");

            const text = document.createElement("span");
            text.className = "wt-stage-label";

            row.append(icon, text);
            list.appendChild(row);

            rows[id] = {row, icon, text, label};
        }

        function render() {

            for (const [id] of stages) {

                const state = states[id];
                const item = rows[id];

                item.row.dataset.state = state;
                item.icon.innerHTML = icons[state];

                item.text.textContent = item.label +
                    (state === "skipped"
                        ? (id === "browser" && browserRequested
                            ? " (Unavailable)"
                            : " (Skipped)")
                        : "");
            }

            const values = Object.values(states);

            const completed = values.filter(
                state => state === "completed"
            ).length;

            const total = values.filter(
                state => state !== "skipped"
            ).length;

            bar.style.width =
                (total ? completed / total * 100 : 0) + "%";

            count.textContent =
                completed + " of " + total + " stages completed";
        }

        function update(id, state) {

            if (
                states[id] !== "skipped" &&
                states[id] !== "completed"
            ) {
                states[id] = state;
            }
        }

        function start(id) {

            if (states[id] === "skipped") return;

            for (const [previous] of stages) {

                if (previous === id) break;

                if (states[previous] === "running") {
                    update(previous, "completed");
                }
            }

            update(id, "running");
        }

        function handleProgress(text) {

            if (typeof text !== "string") return;

            message.textContent = text.slice(0, 300);

            const value = text.toLowerCase();

            if (value.includes("validating website")) {

                start("validate");

            } else if (value.includes("fetching website")) {

                start("fetch");

                if (body.check_links) {
                    update("links", "running");
                }

            } else if (value.includes("website response received")) {

                update("fetch", "completed");
                update("links", "completed");

            } else if (
                value.includes("preparing website analysis") ||
                value.includes("analyzing website seo") ||
                value.includes("checking website accessibility")
            ) {

                start("seo");

            } else if (
                value.includes("checking available http security")
            ) {

                update("seo", "completed");
                start("security");

            } else if (
                value.includes("analyzing http performance")
            ) {

                start("performance");

            } else if (
                value.includes("running browser testing")
            ) {

                start("browser");

            } else if (
                value.includes("screenshot processing finished")
            ) {

                update("browser", "completed");

            } else if (
                value.includes("browser worker unavailable") ||
                value.includes("browser audit failed")
            ) {

                update("browser", "skipped");

            } else if (
                value.includes("generating gemini ai")
            ) {

                start("ai");

            } else if (
                value.includes("saving website testing report")
            ) {

                start("save");

            } else if (
                value.includes("report saved successfully")
            ) {

                update("save", "completed");
            }

            render();
        }

        start("validate");
        render();

        let events = null;
        let closed = false;

        const started = performance.now();

        const timer = setInterval(() => {

            elapsed.textContent =
                "Elapsed time: " +
                Math.floor((performance.now() - started) / 1000) +
                " seconds";

        }, 1000);

        const job = {
            close() {
                if (closed) return;
                closed = true;
                events?.close();
                clearInterval(timer);
                panel.remove();
            }
        };

        checklistJob = job;

        try {

            events = new EventSource(
                "/api/progress/" + progressId
            );

            events.addEventListener("progress", event => {

                if (closed) return;

                try {
                    handleProgress(JSON.parse(event.data).message);
                } catch {}
            });

            events.onerror = () => {

                if (!closed) {
                    message.textContent =
                        "Live connection interrupted. Testing continues...";
                }
            };

        } catch {
            message.textContent = "Live updates unavailable.";
        }

        try {

            const options = json("POST", body);
            const headers = new Headers(options.headers || {});

            headers.set("X-Progress-ID", progressId);

            return await api(
                base + "/run",
                {
                    ...options,
                    headers: Object.fromEntries(headers.entries())
                }
            );

        } finally {

            job.close();

            if (checklistJob === job) {
                checklistJob = null;
            }
        }
    }

function clearReport() {
        clearDetailedReport();
        stopWebsiteChecklist();
        clearPDFDownload();
        clearAIRecommendations();
        clearScreenshotGallery();

            activeReportId = null;

            el("wt-report").hidden = true;
            el("wt-report-url").textContent = "";
            el("wt-report-mode").textContent = "";

            el("wt-report-stats").replaceChildren();
            el("wt-modules").replaceChildren();
            el("wt-findings").replaceChildren();
        }

        function statCard(label, value) {

            const card = node("article", undefined, "wt-card");

            card.append(
                node("small", label),
                node("strong", value)
            );

            return card;
        }

        
    // WEBSITE_SCREENSHOT_GALLERY_V1

    function clearScreenshotGallery() {

        document.getElementById(
            "wt-screenshot-gallery"
        )?.remove();
    }

    function renderScreenshotGallery(report) {

        clearScreenshotGallery();

        const screenshots =
            report?.modules?.screenshots?.screenshots;

        const reportId = report?.report_id;

        if (
            !screenshots ||
            !/^[a-f0-9]{32}$/.test(reportId || "")
        ) return;

        const gallery = document.createElement("section");

        gallery.id = "wt-screenshot-gallery";
        gallery.className = "wt-card";

        const title = document.createElement("h3");
        title.textContent = "Website Screenshots";

        gallery.appendChild(title);

        const grid = document.createElement("div");
        grid.className = "wt-screenshot-grid";

        const devices = {
            desktop: "Desktop",
            tablet: "Tablet",
            mobile: "Mobile"
        };

        for (const device of Object.keys(devices)) {

            const screenshot = screenshots[device];

            if (!screenshot) continue;

            const card = document.createElement("div");
            card.className = "wt-screenshot-card";

            const heading = document.createElement("h4");
            heading.textContent = devices[device];

            const dimensions = document.createElement("p");

            dimensions.textContent =
                screenshot.width + " ? " + screenshot.height;

            const image = document.createElement("img");

            image.src =
                "/api/website-testing/history/" +
                encodeURIComponent(reportId) +
                "/screenshot/" + device;

            image.alt = devices[device] + " website screenshot";
            image.loading = "lazy";

            const open = document.createElement("a");

            open.href = image.src;
            open.target = "_blank";
            open.rel = "noopener noreferrer";
            open.textContent = "View full screenshot";

            card.append(heading, dimensions, image, open);

            grid.appendChild(card);
        }

        if (!grid.children.length) return;

        gallery.appendChild(grid);

        const parent =
            document.getElementById("website-testing-page");

        if (parent) {
            parent.appendChild(gallery);
        }
    }


    // WEBSITE_AI_RECOMMENDATIONS_V1

    function clearAIRecommendations() {

        document.getElementById(
            "wt-ai-recommendations"
        )?.remove();
    }

    function renderAIRecommendations(report) {

        clearAIRecommendations();

        const analysis = report?.ai_analysis;

        if (!analysis || analysis.status === "disabled") {
            return;
        }

        const section = document.createElement("section");

        section.id = "wt-ai-recommendations";
        section.className = "wt-card";

        const title = document.createElement("h3");

        title.textContent = "Gemini AI Recommendations";

        section.appendChild(title);

        const status = document.createElement("p");

        status.className = "hint";

        status.textContent =
            "AI analysis: " + analysis.status;

        section.appendChild(status);

        if (analysis.note) {

            const note = document.createElement("p");

            note.className = "hint";
            note.textContent = analysis.note;

            section.appendChild(note);
        }

        const recommendations =
            Array.isArray(analysis.recommendations)
            ? analysis.recommendations.slice(0, 12)
            : [];

        for (const item of recommendations) {

            const card = document.createElement("article");

            card.className = "wt-ai-card";

            const heading = document.createElement("h4");

            heading.textContent = (
                item.finding_id + " - " +
                (item.type || "Detected finding")
            ).replaceAll("_", " ");

            card.appendChild(heading);

            const meta = document.createElement("p");

            meta.className = "hint";

            meta.textContent = [
                item.module,
                item.severity
            ].filter(Boolean).join(" | ");

            card.appendChild(meta);

            const fields = [
                ["Issue explanation", item.explanation],
                ["Possible impact", item.possible_impact],
                ["Suggested fix", item.suggested_fix]
            ];

            for (const [label, value] of fields) {

                if (!value) continue;

                const name = document.createElement("strong");
                const text = document.createElement("p");

                name.textContent = label;
                text.textContent = value;

                card.append(name, text);
            }

            section.appendChild(card);
        }

        const parent = document.getElementById(
            "website-testing-page"
        );

        parent?.appendChild(section);
    }


    // WEBSITE_PDF_DOWNLOAD_V1

    function clearPDFDownload() {

        document.getElementById(
            "wt-pdf-download"
        )?.remove();
    }


    // WEBSITE_EMAIL_DELIVERY_V1

    let websiteEmailSending = false;

    function createWebsiteEmailForm(report) {

        const details = document.createElement("details");

        details.className = "wt-email-delivery";

        const summary = document.createElement("summary");

        summary.textContent = "Send via Email";

        details.appendChild(summary);

        const form = document.createElement("form");

        form.className = "wt-email-form";

        const createField = (label, type, value) => {

            const wrapper = document.createElement("label");

            wrapper.textContent = label;

            const input = document.createElement(
                type === "textarea" ? "textarea" : "input"
            );

            if (type !== "textarea") {
                input.type = type;
            }

            input.value = value || "";
            input.required = true;

            wrapper.appendChild(input);
            form.appendChild(wrapper);

            return input;
        };

        const recipient = createField(
            "Recipient email",
            "email",
            ""
        );

        const subject = createField(
            "Subject",
            "text",
            "Website Testing Report - Agentic Nexus"
        );

        subject.maxLength = 200;

        const body = createField(
            "Email message",
            "textarea",
            "Hello,\n\nPlease find the website testing report attached.\n\n" +
            "Report ID: " + report.report_id + "\n\n" +
            "Regards,\nAgentic Nexus"
        );

        body.rows = 6;
        body.maxLength = 5000;

        const attachment = document.createElement("div");

        attachment.className = "wt-email-attachment";

        attachment.textContent =
            "PDF attachment: Agentic_Nexus_Website_Report_" +
            report.report_id.slice(0, 12) +
            ".pdf";

        form.appendChild(attachment);

        const note = document.createElement("p");

        note.className = "hint";

        note.textContent =
            "Your connected Gmail account will be used. " +
            "Connect Gmail from the Email Agent if required.";

        form.appendChild(note);

        const send = document.createElement("button");

        send.type = "submit";
        send.className = "primary wt-send-email";
        send.textContent = "Send PDF Report";

        form.appendChild(send);

        const status = document.createElement("p");

        status.className = "hint";
        status.setAttribute("role", "status");

        form.appendChild(status);

        let attempted = false;

        form.onsubmit = async event => {

            event.preventDefault();

            if (websiteEmailSending || attempted) return;

            const to = recipient.value.trim();
            const title = subject.value.trim();
            const message = body.value.trim();

            if (!to || !title || !message) return;

            const confirmed = confirm(
                "Send website testing report?\n\n" +
                "Website: " + report.website_url + "\n" +
                "Recipient: " + to + "\n" +
                "Subject: " + title + "\n\n" +
                "The saved report PDF will be attached."
            );

            if (!confirmed) return;

            form.appendChild(status);
            status.style.color = "";
            websiteEmailSending = true;
            attempted = true;
            send.disabled = true;

            recipient.disabled = true;
            subject.disabled = true;
            body.disabled = true;

            status.textContent =
                "Generating and sending PDF report...";

            try {

                const result = await api(
                    "/api/email/send",
                    json("POST", {
                        recipients: [to],
                        cc: [],
                        bcc: [],
                        subject: title,
                        body: message,
                        delivery_format: "pdf",
                        website_report_id: report.report_id,
                        request_id: crypto.randomUUID(),
                        confirmed: true
                    })
                );

                if (!result.success) {

                    throw new Error(
                        "Email delivery not confirmed."
                    );
                }

                // WEBSITE_EMAIL_RESET_V2
                status.textContent = "Website report sent successfully.";
                details.after(status);
                status.style.color = "#22c55e";
                recipient.value = "";
                recipient.disabled = false;
                subject.disabled = false;
                body.disabled = false;
                send.disabled = false;
                send.textContent = "Send PDF Report";
                attempted = false;
                details.open = false;

            } catch (error) {

                status.textContent =
                    error.message +
                    " Check Email Agent history before retrying.";

                send.textContent = "Check Email History";

            } finally {

                websiteEmailSending = false;
            }
        };

        details.appendChild(form);

        return details;
    }


    // WEBSITE_TELEGRAM_BUTTON_V1

    function createWebsiteTelegramDelivery(report) {

        const section = document.createElement("div");

        section.className = "wt-telegram-delivery";

        const button = document.createElement("button");

        button.type = "button";
        button.className = "wt-telegram-button";
        button.textContent = "Send to Telegram";

        const note = document.createElement("p");

        note.className = "hint";

        note.textContent =
            "Send the PDF to your connected private Telegram chat.";

        const status = document.createElement("p");

        status.className = "hint";
        status.setAttribute("role", "status");

        const endpoint =
            "/api/website-testing/history/" +
            encodeURIComponent(report.report_id) +
            "/telegram";

        async function refreshDelivery() {

            try {

                const result = await api(endpoint);

                if (result.status === "sent") {

                    button.disabled = true;
                    button.textContent = "Sent to Telegram";

                } else if (
                    result.status === "pending" ||
                    result.status === "unconfirmed"
                ) {

                    button.disabled = true;

                    status.textContent =
                        "Previous delivery is " + result.status +
                        ". Check your Telegram chat.";

                } else {

                    button.disabled = false;
                }

            } catch (error) {

                button.disabled = true;

                status.textContent =
                    "Telegram report delivery is unavailable.";
            }
        }

        button.onclick = async () => {

            if (button.disabled) return;

            const confirmed = confirm(
                "Send the complete testing report PDF to your " +
                "connected private Telegram chat?\n\n" +
                "Website: " + report.website_url + "\n\n" +
                "The report may contain screenshots and private findings."
            );

            if (!confirmed) return;

            button.disabled = true;

            status.textContent =
                "Generating and sending PDF report...";

            try {

                const result = await api(
                    endpoint,
                    json("POST", {confirmed: true})
                );

                if (result.success !== true) {
                    throw new Error("Delivery not confirmed.");
                }

                button.textContent = "Sent to Telegram";

                status.textContent =
                    "Website report sent successfully.";

            } catch (error) {

                status.textContent =
                    error.message +
                    " Check Telegram before retrying.";

                await refreshDelivery();
            }
        };

        button.disabled = true;

        section.append(button, note, status);

        refreshDelivery();

        return section;
    }

    function renderPDFDownload(report) {

        clearPDFDownload();

        const reportId = report?.report_id;

        if (!/^[a-f0-9]{32}$/.test(reportId || "")) {
            return;
        }

        const container = document.createElement("div");

        container.id = "wt-pdf-download";
        container.className = "wt-export-actions";

        const title = document.createElement("strong");

        title.textContent = "Export Testing Report";

        const download = document.createElement("a");

        download.className = "wt-pdf-button";

        download.href =
            "/api/website-testing/history/" +
            encodeURIComponent(reportId) +
            "/pdf";

        download.download = "";

        const icon = document.createElement("span");

        icon.textContent = "\u2193";
        icon.setAttribute("aria-hidden", "true");

        const label = document.createElement("span");

        label.textContent = "Download PDF Report";

        download.append(icon, label);

        container.append(
            title,
            download,
            createWebsiteEmailForm(report),
            createWebsiteTelegramDelivery(report)
        );

        const form = document.getElementById("wt-form");

        form?.after(container);
    }


    
    // WEBSITE_DETAILED_REPORT_V1

    function clearDetailedReport() {

        document.getElementById(
            "wt-detailed-report"
        )?.remove();
    }

    function renderDetailedReport(report) {

        clearDetailedReport();

        if (!report?.modules) return;

        const modules = report.modules;

        const root = document.createElement("section");

        root.id = "wt-detailed-report";

        function element(tag, value, className) {

            const node = document.createElement(tag);

            if (value !== undefined && value !== null) {
                node.textContent = String(value);
            }

            if (className) {
                node.className = className;
            }

            return node;
        }

        function section(title) {

            const card = element(
                "section", null, "wt-card wt-detail-card"
            );

            card.appendChild(
                element("h3", title)
            );

            root.appendChild(card);

            return card;
        }

        function grid(parent) {

            const node = element(
                "div", null, "wt-metric-grid"
            );

            parent.appendChild(node);

            return node;
        }

        function metric(parent, label, value) {

            const card = element(
                "div", null, "wt-metric-card"
            );

            card.append(
                element("small", label),
                element("strong", value)
            );

            parent.appendChild(card);
        }

        function note(parent, value) {

            parent.appendChild(
                element("p", value, "hint")
            );
        }

        function number(value, unit = "") {

            return Number.isFinite(value)
                ? value.toFixed(2) + unit
                : "Unavailable";
        }

        // HTTP PERFORMANCE

        const performance = modules.performance || {};
        const metrics = performance.metrics || {};

        const performanceCard = section(
            "Website Performance"
        );

        const performanceGrid = grid(performanceCard);

        metric(
            performanceGrid,
            "HTTP Response Time",
            number(metrics.response_time_ms, " ms")
        );

        metric(
            performanceGrid,
            "HTML Download Time",
            number(metrics.html_download_time_ms, " ms")
        );

        metric(
            performanceGrid,
            "Total HTTP Time",
            number(metrics.http_total_time_ms, " ms")
        );

        metric(
            performanceGrid,
            "HTML Size",
            number(metrics.html_bytes / 1024, " KB")
        );

        metric(
            performanceGrid,
            "HTTP Status",
            metrics.status_code ?? "Unavailable"
        );

        metric(
            performanceGrid,
            "Redirects",
            metrics.redirect_count ?? "Unavailable"
        );

        if (performance.note) {

            note(
                performanceCard,
                performance.note
            );
        }

        // INTERNAL LINKS

        const links = modules.links || {};

        const linksCard = section(
            "Internal Link Verification"
        );

        // WEBSITE_LINK_COVERAGE_V2
        const coverage = links.coverage;
        if (coverage) {
            const coverageGrid = grid(linksCard);
            for (const [label, value] of Object.entries({
                "Anchor Links Scanned": coverage.discovered,
                "Eligible Links": coverage.eligible,
                "Excluded Links": coverage.excluded,
                "Selected Links": coverage.selected,
                "Unchecked Eligible Links": coverage.unchecked_eligible ?? coverage.eligible
            })) {
                metric(coverageGrid, label, value ?? "Unavailable");
            }
            const exclusions = element("details", null, "wt-finding-evidence");
            exclusions.append(element("summary", "View Exclusion Reasons"));
            for (const [reason, count] of Object.entries(coverage.exclusion_reasons || {})) {
                exclusions.append(element("p", reason.replaceAll("_", " ") + ": " + count));
            }
            linksCard.append(exclusions);
            if (coverage.scan_truncated) {
                note(linksCard, "Only the first 500 anchor links were scanned.");
            }
        }

        const observations = links.verification_summary;

        if (observations) {

            const linkGrid = grid(linksCard);

            for (const [name, value] of Object.entries({
                "Attempted": observations.attempted,
                "Working": observations.working,
                "Broken": observations.broken,
                "Redirects": observations.redirects,
                "Restricted": observations.restricted,
                "Server Errors": observations.server_errors,
                "Unverified": observations.unverified
            })) {

                metric(
                    linkGrid,
                    name,
                    value ?? "Unavailable"
                );
            }
        }

        const checked = Array.isArray(links.checked_links)
            ? links.checked_links.slice(0, 20)
            : [];

        if (checked.length) {

            const wrapper = element(
                "div", null, "wt-table-wrapper"
            );

            const table = element(
                "table", null, "wt-detail-table"
            );

            const head = document.createElement("thead");
            const headerRow = document.createElement("tr");

            for (const label of [
                "URL", "HTTP Status", "Method", "Result"
            ]) {

                headerRow.appendChild(
                    element("th", label)
                );
            }

            head.appendChild(headerRow);
            table.appendChild(head);

            const tbody = document.createElement("tbody");

            for (const link of checked) {

                const row = document.createElement("tr");

                row.append(
                    element("td", link.url),
                    element("td", link.status_code ?? "-"),
                    element("td", link.method ?? "-")
                );

                const status = element(
                    "span",
                    String(link.result || "unverified")
                        .replaceAll("_", " "),
                    "wt-result-status"
                );

                status.dataset.result = link.result || "unverified";

                const cell = document.createElement("td");

                cell.appendChild(status);

                row.appendChild(cell);
                tbody.appendChild(row);
            }

            table.appendChild(tbody);

            wrapper.appendChild(table);
            linksCard.appendChild(wrapper);

        } else {

            note(
                linksCard,
                "No live internal link results available."
            );
        }

        if (links.note) {
            note(linksCard, links.note);
        }

        // RESPONSIVE BROWSER TESTING

        const responsive = modules.responsive_ui || {};

        const browserCard = section(
            "Responsive UI Testing"
        );

        const deviceGrid = element(
            "div", null, "wt-device-grid"
        );

        browserCard.appendChild(deviceGrid);

        const devices = {
            desktop: ["Desktop", "1440 x 900"],
            tablet: ["Tablet", "768 x 1024"],
            mobile: ["Mobile", "390 x 844"]
        };

        for (const [device, details] of Object.entries(devices)) {

            const result = responsive.devices?.[device];

            const card = element(
                "article", null, "wt-device-card"
            );

            card.append(
                element("h4", details[0]),
                element("small", details[1])
            );

            const overflow = result?.layout?.horizontal_overflow;

            let label = "Not tested";
            let state = "unverified";

            if (result?.navigation_error) {

                label = "Incomplete measurement";

            } else if (overflow === true) {

                label = "Overflow detected";
                state = "broken";

            } else if (overflow === false) {

                label = "No overflow detected";
                state = "working";
            }

            const status = element(
                "span", label, "wt-result-status"
            );

            status.dataset.result = state;

            card.appendChild(status);

            if (result) {

                const data = [
                    [
                        "JavaScript errors",
                        result.javascript_errors?.length
                    ],
                    [
                        "Console errors",
                        result.console_errors?.length
                    ],
                    [
                        "Network errors",
                        result.network_errors?.length
                    ],
                    [
                        "HTTP errors",
                        result.http_errors?.length
                    ],
                    [
                        "Blocked requests",
                        result.blocked_requests
                    ],
                    [
                        "DOM loading",
                        number(
                            result.performance?.dom_content_loaded_ms,
                            " ms"
                        )
                    ],
                    [
                        "Page loading",
                        number(
                            result.performance?.page_load_ms,
                            " ms"
                        )
                    ]
                ];

                for (const [name, value] of data) {

                    const line = element(
                        "div", null, "wt-device-detail"
                    );

                    line.append(
                        element("span", name),
                        element("strong", value ?? "Unavailable")
                    );

                    card.appendChild(line);
                }
            }

            deviceGrid.appendChild(card);
        }

        if (responsive.note) {
            note(browserCard, responsive.note);
        }

        const parent = document.getElementById(
            "website-testing-page"
        );

        const anchor =
            document.getElementById("wt-screenshot-gallery") ||
            document.getElementById("wt-ai-recommendations");

        if (anchor) {

            anchor.before(root);

        } else {

            parent?.appendChild(root);
        }
    }


    function renderReport(report) {

        renderReportBeforeDetails(report);

        renderDetailedReport(report);
    }

    function renderReportBeforeDetails(report) {


        // WEBSITE_RENDER_ORDER_V2

        renderReportContent(report);
        renderAIRecommendations(report);
        renderScreenshotGallery(report);
        renderPDFDownload(report);
    }

    function renderReportContent(report) {



            clearReport();

            activeReportId = report.report_id;

            el("wt-report").hidden = false;

            el("wt-report-url").textContent =
                report.website_url || "";

            el("wt-report-mode").textContent =
                String(report.mode || "unknown").replaceAll("_", " ");

            const summary = report.summary || {};

            const cards = [
                ["Total findings", summary.total_findings ?? 0],
                ["High", summary.high ?? 0],
                ["Medium", summary.medium ?? 0],
                ["Low", summary.low ?? 0],
                ["Informational", summary.info ?? 0]
            ];

            for (const [label, value] of cards) {

                el("wt-report-stats").append(
                    statCard(label, value)
                );
            }

            const modules = report.modules || {};

            for (const [name, module] of Object.entries(modules)) {

                const row = node("div", undefined, "wt-module");

                const label = name.replaceAll("_", " ");

                const state = String(
                    module.status || "unknown"
                ).replaceAll("_", " ");

                row.append(
                    node("div", label + " - " + state)
                );

                if (module.note || module.reason) {

                    row.append(
                        node(
                            "small",
                            module.note || module.reason
                        )
                    );
                }

                el("wt-modules").append(row);
            }

            const findings = Array.isArray(report.findings)
                ? report.findings
                : [];

            if (!findings.length) {

                el("wt-findings").append(
                    node("p", "No findings in the completed checks.")
                );
            }

            // WEBSITE_GROUPED_FINDINGS_V1

            const groups = Array.isArray(report.finding_groups)
                ? report.finding_groups
                : [];

            if (groups.length) {

                const panel = node("details");
                panel.className = "wt-grouped-findings";

                panel.append(
                    node("summary", "Grouped Findings (" + groups.length + ")")
                );

                for (const group of groups.slice(0, 100)) {

                    const row = node("div", undefined, "wt-group-row");

                    row.append(
                        node("strong",
                            String(group.type || "Finding")
                                .replaceAll("_", " ")
                        ),
                        node("small", group.module || ""),
                        node("span",
                            String(group.count ?? 0) + " observations"
                        )
                    );

                    panel.append(row);
                }

                panel.append(
                    node("p", "Different testing modules may report overlapping issues.")
                );

                el("wt-findings").append(panel);
            }

            for (const finding of findings.slice(0, 200)) {

                const severity = [
                    "high", "medium", "low", "info"
                ].includes(finding.severity)
                    ? finding.severity
                    : "info";

                const item = node(
                    "article",
                    undefined,
                    "wt-finding"
                );

                item.append(
                    node(
                        "span",
                        severity,
                        "wt-severity wt-" + severity
                    ),
                    node(
                        "h4",
                        String(finding.type || "Finding")
                            .replaceAll("_", " ")
                    ),
                    node(
                        "small",
                        String(finding.module || "")
                            .replaceAll("_", " ")
                    ),
                    node("p", finding.message || "")
                );

                if (finding.recommendation) {

                    item.append(
                        node(
                            "p",
                            "Suggested fix: " + finding.recommendation
                        )
                    );
                }

                // WEBSITE_DASHBOARD_EVIDENCE_V1

                const evidence = node("details");
                evidence.className = "wt-finding-evidence";

                evidence.append(
                    node("summary", "View Bug Location & Evidence")
                );

                function addEvidence(data) {

                    if (data.selector) {
                        evidence.append(
                            node("strong", "Element location"),
                            node("pre", data.selector)
                        );
                    }

                    if (data.source_line) {
                        evidence.append(
                            node("p", "HTML source line: " + data.source_line)
                        );
                    }

                    if (data.html_evidence) {
                        evidence.append(
                            node("strong", "Sanitized HTML evidence"),
                            node("pre", data.html_evidence)
                        );
                    }
                }

                addEvidence(finding);

                if (finding.location_note) {
                    evidence.append(
                        node("p", finding.location_note)
                    );
                }

                if (finding.affected_count != null) {

                    evidence.append(
                        node("p", "Affected elements: " + finding.affected_count)
                    );
                }

                const elements = Array.isArray(finding.affected_elements)
                    ? finding.affected_elements
                    : [];

                for (const entry of elements.slice(0, 20)) {
                    addEvidence(entry);
                }

                if (evidence.children.length > 1) {
                    item.append(evidence);
                }

                el("wt-findings").append(item);
            }

            if (findings.length > 200) {

                el("wt-findings").append(
                    node("p", "Showing the first 200 findings.")
                );
            }
        }

        async function refresh(version) {

            const [statistics, history] = await Promise.all([
                api(base + "/statistics"),
                api(base + "/history")
            ]);

            if (version !== epoch) return;

            el("wt-total-reports").textContent =
                statistics.total_reports ?? 0;

            el("wt-total-findings").textContent =
                statistics.total_findings ?? 0;

            const root = el("wt-history");

            root.replaceChildren();

            const reports = history.history || [];

            if (!reports.length) {

                root.append(node("p", "No testing reports yet."));
                return;
            }

            for (const report of reports) {

                const row = node(
                    "article",
                    undefined,
                    "wt-history-item"
                );

                row.append(
                    node("h4", report.website_url),
                    node(
                        "small",
                        new Date(report.created_at).toLocaleString()
                    ),
                    node(
                        "p",
                        (report.total_findings ?? 0) + " findings"
                    )
                );

                const actions = node("div", undefined, "wt-actions");

                const id = encodeURIComponent(report.id);

                actions.append(

                    button("View report", async version => {

                        const result = await api(
                            base + "/history/" + id
                        );

                        if (version !== epoch) return;

                        renderReport(result);

                        status("Report loaded successfully.");

                        const reportSection = el("wt-report");

                        reportSection.setAttribute("tabindex", "-1");

                        requestAnimationFrame(() => {
                            reportSection.focus({
                                preventScroll: true
                            });

                            reportSection.scrollIntoView({
                                behavior: "smooth",
                                block: "start"
                            });
                        });

                    }),

                    button("Delete", async version => {

                        if (!confirm("Delete this testing report?")) {
                            return;
                        }

                        await api(
                            base + "/history/" + id,
                            {method: "DELETE"}
                        );

                        if (version !== epoch) return;

                        if (activeReportId === report.id) {
                            clearReport();
                        }

                        await refresh(version);

                        if (version === epoch) {
                            status("Report deleted.");
                        }
                    })
                );

                row.append(actions);
                root.append(row);
            }
        }

        el("wt-form").addEventListener("submit", event => {

            event.preventDefault();

            perform(async version => {

                // AUTOMATIC_FETCH_UI_V1

                const url = el("wt-url").value.trim();
                const html = el("wt-html").value;

                const manual = el("wt-manual-mode").open;

                if (!url) {
                    throw new Error("Enter a website URL.");
                }

                if (manual && !html.trim()) {
                    throw new Error("Enter HTML or close manual mode.");
                }

                if (
                    manual &&
                    new TextEncoder().encode(html).length > 100000
                ) {
                    throw new Error("HTML size limit exceeded.");
                }

                const ai_analysis =
                    el("wt-ai-analysis").checked;

                const body = manual
                    ? {url, html, ai_analysis}
                    : {
                        url,
                        ai_analysis,
                        check_links: el("wt-check-links").checked
                    };

                if (
                    new TextEncoder().encode(
                        JSON.stringify(body)
                    ).length > 256 * 1024
                ) {
                    throw new Error("Request size limit exceeded.");
                }

                clearReport();

                status(
                    manual
                    ? "Analyzing HTML..."
                    : "Fetching website and analyzing content..."
                );

                const report = await runWebsiteWithChecklist(body);

                if (version !== epoch) return;

                renderReport(report);

                status("Website analysis completed successfully.");

                await refresh(version);
            });
        });

        el("wt-clear").addEventListener("click", () => {

            if (busy) return;

            el("wt-form").reset();
            el("wt-manual-mode").open = false;

            clearReport();

            status("");
        });

        el("wt-refresh").addEventListener("click", () => {

            perform(async version => {

                await refresh(version);

                if (version === epoch) {
                    status("Testing history refreshed.");
                }
            });
        });

        el("website-testing-tab").addEventListener("click", () => {

            showPage("website-testing");
        });

        function resetUserData() {

            epoch++;

            setBusy(false);

            el("wt-form").reset();
            el("wt-manual-mode").open = false;

            clearReport();

            el("wt-history").replaceChildren();

            el("wt-total-reports").textContent = "0";
            el("wt-total-findings").textContent = "0";

            status("");
        }

        el("logout").addEventListener("click", resetUserData);

        new MutationObserver(() => {

            if (workspace.hidden) {
                resetUserData();
            }

        }).observe(workspace, {
            attributes: true,
            attributeFilter: ["hidden"]
        });

        new MutationObserver(() => {

            if (!page.hidden && !workspace.hidden) {
                perform(refresh);
            }

        }).observe(page, {
            attributes: true,
            attributeFilter: ["hidden"]
        });

        if (!page.hidden && !workspace.hidden) {
            perform(refresh);
        }
    }

    if (document.readyState === "loading") {

        document.addEventListener(
            "DOMContentLoaded",
            initializeWebsiteTesting,
            {once: true}
        );

    } else {

        initializeWebsiteTesting();
    }

})();


// WEBSITE_HISTORY_TOGGLE_V1

(() => {

    function setupWebsiteHistory() {

        const page = document.getElementById("website-testing-page");
        const refresh = document.getElementById("wt-refresh");

        if (!page || !refresh) return;

        if (document.getElementById("wt-history-toggle")) return;

        const heading = [...page.querySelectorAll("h2,h3,h4")]
            .find(node => /history/i.test(node.textContent));

        const historyList = page.querySelector(
            "#wt-history-list, #wt-history"
        );

        const panel = heading?.closest(".wt-card")
            || historyList?.closest(".wt-card");

        if (!panel || panel.contains(refresh) ||
            panel.contains(document.getElementById("wt-form"))) {

            console.warn("Website history panel not found");
            return;
        }

        panel.setAttribute("data-wt-history-panel", "");
        panel.hidden = true;

        const toggle = document.createElement("button");

        toggle.id = "wt-history-toggle";
        toggle.type = "button";
        toggle.className = refresh.className;

        toggle.innerHTML = `
            <svg width="16" height="16"
                 viewBox="0 0 24 24"
                 fill="none"
                 stroke="currentColor"
                 stroke-width="1.8">
                <path d="M3 12a9 9 0 1 0 3-6.7"/>
                <path d="M3 3v6h6"/>
                <path d="M12 7v5l3 2"/>
            </svg>
            <span>History</span>
        `;

        toggle.setAttribute("aria-expanded", "false");

        
        const actions = document.createElement("div");
        actions.className = "wt-header-actions";

        refresh.before(actions);
        actions.append(toggle, refresh);


        function closeHistory() {

            panel.hidden = true;

            toggle.setAttribute("aria-expanded", "false");

            toggle.querySelector("span").textContent = "History";
        }

        toggle.addEventListener("click", () => {

            if (!panel.hidden) {
                closeHistory();
                return;
            }

            panel.hidden = false;

            toggle.setAttribute("aria-expanded", "true");

            toggle.querySelector("span").textContent = "Close History";

            panel.scrollIntoView({
                behavior: "smooth",
                block: "start"
            });
        });

        document.getElementById("wt-form")
            ?.addEventListener("submit", closeHistory);

        document.getElementById("wt-clear")
            ?.addEventListener("click", closeHistory);

        document.getElementById("website-testing-tab")
            ?.addEventListener("click", closeHistory);

        document.getElementById("logout")
            ?.addEventListener("click", closeHistory);

        new MutationObserver(() => {

            if (page.hidden) closeHistory();

        }).observe(page, {
            attributes: true,
            attributeFilter: ["hidden"]
        });

        console.info("Website history toggle initialized");
    }

    if (document.readyState === "loading") {

        document.addEventListener(
            "DOMContentLoaded",
            setupWebsiteHistory,
            {once: true}
        );

    } else {

        setupWebsiteHistory();
    }

})();


// WEBSITE_EXPORT_BUTTONS_V1

(() => {
    const page = document.getElementById("website-testing-page");
    if (!page) return;

    function setupExportButtons() {

        const summary = [...page.querySelectorAll("details > summary")]
            .find(el => el.textContent.trim() === "Send via Email");

        if (!summary) return;

        const details = summary.parentElement;

        if (details.dataset.exportUpdated === "true") return;

        let panel = details.parentElement;
        let pdf, telegram;

        while (panel && panel !== page) {

            pdf = [...panel.querySelectorAll("a, button")]
                .find(el => el.textContent.includes("Download PDF Report"));

            telegram = [...panel.querySelectorAll("button")]
                .find(el => el.textContent.trim() === "Send to Telegram");

            if (pdf && telegram) break;

            panel = panel.parentElement;
        }

        if (!panel || panel === page || !pdf || !telegram) return;

        if (pdf.closest("form") || telegram.closest("form")) return;

        const toolbar = document.createElement("div");
        toolbar.className = "wt-export-toolbar";

        const email = document.createElement("button");

        email.type = "button";
        email.className = "wt-email-export-btn";

        email.innerHTML = `
            <svg width="18" height="18" viewBox="0 0 24 24"
                 fill="none" stroke="currentColor" stroke-width="1.8">
                <rect x="3" y="5" width="18" height="14" rx="2"/>
                <path d="m3 7 9 6 9-6"/>
            </svg>
            <span>Send via Email</span>
        `;

        function syncEmail() {
            email.setAttribute("aria-expanded", String(details.open));
            email.querySelector("span").textContent =
                details.open ? "Close Email" : "Send via Email";
        }

        email.onclick = () => {
            details.open = !details.open;
            syncEmail();
        };

        details.addEventListener("toggle", syncEmail);

        details.before(toolbar);
        toolbar.append(pdf, email, telegram);

        summary.hidden = true;
        details.dataset.exportUpdated = "true";

        syncEmail();
    }

    new MutationObserver(setupExportButtons).observe(page, {
        childList: true,
        subtree: true
    });

    setupExportButtons();
})();
