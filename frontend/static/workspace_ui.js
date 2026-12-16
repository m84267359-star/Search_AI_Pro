// Agentic Nexus workspace controls. No persistent browser storage.
(function(){
 const workspace=document.getElementById('workspace');
 const side=workspace.querySelector('.sidebar');
 const menu=document.getElementById('menu');
 const mobile=window.matchMedia('(max-width: 780px)');
 const shade=document.createElement('button');
 shade.type='button';shade.className='sidebar-shade';shade.hidden=true;shade.tabIndex=-1;shade.setAttribute('aria-label','Close sidebar');workspace.append(shade);
 side.id=side.id||'workspace-sidebar';menu.setAttribute('aria-controls',side.id);
 menu.innerHTML='<svg aria-hidden="true" width="21" height="21" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round"><rect x="3" y="4" width="18" height="16" rx="3"/><path d="M9 4v16"/></svg>';
 function sync(){
  const open=mobile.matches?side.classList.contains('open'):!workspace.classList.contains('ui-sidebar-collapsed');
  shade.hidden=!mobile.matches||!open||workspace.hidden;
  menu.setAttribute('aria-expanded',String(open));menu.title=open?'Close sidebar':'Open sidebar';menu.setAttribute('aria-label',menu.title);
 }
 function closeMobile(){side.classList.remove('open');sync();}
 menu.onclick=()=>{if(mobile.matches)side.classList.toggle('open');else workspace.classList.toggle('ui-sidebar-collapsed');sync();};
 shade.onclick=()=>{closeMobile();menu.focus();};
 document.addEventListener('keydown',e=>{if(e.key==='Escape'&&mobile.matches&&side.classList.contains('open')){closeMobile();menu.focus();}});
 new MutationObserver(sync).observe(side,{attributes:true,attributeFilter:['class']});
 new MutationObserver(sync).observe(workspace,{attributes:true,attributeFilter:['hidden','class']});
 mobile.addEventListener('change',closeMobile);
 const labels={'chat-filter':'Search conversation history','prompt':'Message','document-select':'Select document','web-search':'Web search mode','voice':'Voice search','send':'Send message','email':'Email address','password':'Password'};
 for(const [id,label] of Object.entries(labels)){const el=document.getElementById(id);if(el&&!el.hasAttribute('aria-label'))el.setAttribute('aria-label',label);}
 sync();
})();

/* AGENT_SEARCH_FILTER_V1 */

(function () {

    const grid = document.getElementById("agents-grid");

    if (!grid) return;

    if (document.getElementById("agents-search")) return;

    const toolbar = document.createElement("div");
    toolbar.className = "agents-filter-bar";

    const search = document.createElement("input");

    search.id = "agents-search";
    search.type = "search";
    search.placeholder = "Search AI agents...";
    search.setAttribute("aria-label", "Search AI agents");

    const filter = document.createElement("select");

    filter.id = "agents-availability-filter";
    filter.setAttribute("aria-label", "Filter agents by availability");

    filter.add(new Option("All agents", "all"));
    filter.add(new Option("Available", "available"));
    filter.add(new Option("Coming soon", "upcoming"));

    const count = document.createElement("span");

    count.className = "agents-filter-count";
    count.setAttribute("role", "status");

    toolbar.append(search, filter, count);

    grid.before(toolbar);

    function applyFilter() {

        const query = search.value.trim().toLowerCase();

        let visible = 0;

        const cards = grid.querySelectorAll(".agent-card");

        for (const card of cards) {

            const title = card.querySelector("h3")
                ?.textContent || "";

            const description = card.querySelector("p")
                ?.textContent || "";

            const available =
                !!card.querySelector(".agent-ready");

            const matchesSearch =
                (title + " " + description)
                .toLowerCase()
                .includes(query);

            const matchesFilter =
                filter.value === "all" ||
                (filter.value === "available" && available) ||
                (filter.value === "upcoming" && !available);

            card.hidden = !(matchesSearch && matchesFilter);

            if (!card.hidden) visible++;
        }

        count.textContent = cards.length
            ? visible + " of " + cards.length + " agents"
            : "";

        if (cards.length && !visible) {
            count.textContent = "No matching agents";
        }
    }

    search.addEventListener("input", applyFilter);

    filter.addEventListener("change", applyFilter);

    new MutationObserver(applyFilter).observe(grid, {
        childList: true
    });

    document.getElementById("logout")
        ?.addEventListener("click", () => {

            search.value = "";
            filter.value = "all";

            applyFilter();
        });

    applyFilter();

})();


/* MCP_INTERACTIVE_UI_V1 */

(function () {

    const grid = document.getElementById("mcp-list");
    const select = document.getElementById("mcp-select");
    const form = document.getElementById("mcp-form");
    const args = document.getElementById("mcp-args");
    const result = document.getElementById("mcp-result");
    const status = document.getElementById("mcp-status");
    const run = document.getElementById("mcp-run");

    if (!grid || !select || !form || !args ||
        !result || !status || !run) return;

    if (document.getElementById("mcp-search")) return;

    function button(label, handler) {

        const btn = document.createElement("button");

        btn.type = "button";
        btn.textContent = label;
        btn.addEventListener("click", handler);

        return btn;
    }

    /* Tool search */

    const searchBar = document.createElement("div");
    searchBar.className = "mcp-search-bar";

    const search = document.createElement("input");

    search.type = "search";
    search.id = "mcp-search";
    search.placeholder = "Search MCP tools...";
    search.setAttribute("aria-label", "Search MCP tools");

    const count = document.createElement("span");

    count.id = "mcp-tool-count";
    count.setAttribute("role", "status");

    searchBar.append(search, count);
    grid.before(searchBar);


    function applyFilter() {

        const query = search.value.trim().toLowerCase();

        const cards = grid.querySelectorAll(".mcp-tool-card");

        const options = [...select.options];

        const allowed = new Set(
            options.map(option => option.value)
        );

        let visible = 0;
        let total = 0;

        for (const card of cards) {

            const name = card.querySelector("b")
                ?.textContent.trim();

            const executable = allowed.has(name);

            const matches = card.textContent
                .toLowerCase().includes(query);

            card.hidden = !executable || !matches;

            if (executable) total++;

            if (!card.hidden) visible++;
        }

        for (const option of options) {

            const matches = !query ||
                option.textContent.toLowerCase().includes(query);

            option.hidden = !matches;
            option.disabled = !matches;
        }

        if (select.selectedOptions[0]?.disabled) {

            const first = options.find(
                option => !option.disabled
            );

            select.value = first ? first.value : "";
        }

        count.textContent = total
            ? visible + " of " + total + " tools"
            : "";

        if (total && !visible) {
            count.textContent = "No matching tools";
        }
    }

    search.addEventListener("input", applyFilter);

    /* Select existing executable tool */

    function enhanceCards() {

        const allowed = new Set(
            [...select.options].map(option => option.value)
        );

        for (const card of grid.querySelectorAll(".mcp-tool-card")) {

            const name = card.querySelector("b")
                ?.textContent.trim();

            if (!name) continue;

            let action = card.querySelector(".mcp-select-tool");

            if (!action) {

                action = button("Select Tool", () => {

                    if (run.disabled) return;

                    if (![...select.options].some(
                        option => option.value === name
                    )) return;

                    select.value = name;

                    form.scrollIntoView({
                        behavior: "smooth",
                        block: "start"
                    });

                    args.focus();
                });

                action.className = "mcp-select-tool";

                card.append(action);
            }

            action.textContent = allowed.has(name)
                ? "Select Tool"
                : "Not available for manual execution";

            action.disabled =
                run.disabled || !allowed.has(name);
        }

        applyFilter();
    }

    new MutationObserver(enhanceCards).observe(grid, {
        childList: true
    });

    new MutationObserver(enhanceCards).observe(select, {
        childList: true
    });

    /* JSON editor controls */

    const editor = document.createElement("div");
    editor.className = "mcp-editor-actions";

    const format = button("Format JSON", () => {

        try {

            const parsed = JSON.parse(args.value);

            if (!parsed || typeof parsed !== "object" ||
                Array.isArray(parsed)) {

                throw Error("Arguments must be a JSON object.");
            }

            const formatted = JSON.stringify(parsed, null, 2);

            if (formatted.length > args.maxLength &&
                args.maxLength >= 0) {

                throw Error("Formatted JSON exceeds the argument limit.");
            }

            args.value = formatted;

            toast("JSON formatted successfully");

        } catch (e) {

            toast("Invalid JSON: " + e.message);
            args.focus();
        }
    });

    const reset = button("Reset Arguments", () => {

        if (args.value.trim() !== "{}" &&
            !confirm("Reset the current arguments?")) return;

        args.value = "{}";
        args.focus();
    });

    editor.append(format, reset);

    args.after(editor);

    /* Result controls */

    const resultBar = document.createElement("div");
    resultBar.className = "mcp-result-toolbar";

    const heading = document.createElement("h3");
    heading.textContent = "Execution Result";

    const copy = button("Copy Result", async () => {

        try {

            await navigator.clipboard.writeText(
                result.textContent
            );

            toast("Result copied");

        } catch {

            toast("Unable to copy result");
        }
    });

    resultBar.append(heading, copy);
    result.before(resultBar);

    function syncControls() {

        const busy = run.disabled;

        args.readOnly = busy;
        select.disabled = busy;
        format.disabled = busy;
        reset.disabled = busy;

        copy.disabled =
            busy || !result.textContent.trim();

        enhanceCards();
    }

    new MutationObserver(syncControls).observe(run, {
        attributes: true,
        attributeFilter: ["disabled"]
    });

    new MutationObserver(syncControls).observe(result, {
        childList: true,
        characterData: true,
        subtree: true
    });

    /* Actual connection status */

    function updateStatus() {

        status.dataset.state =
            /^Connected\b/i.test(status.textContent.trim())
                ? "connected"
                : "normal";
    }

    new MutationObserver(updateStatus).observe(status, {
        childList: true,
        characterData: true,
        subtree: true
    });

    document.getElementById("logout")
        ?.addEventListener("click", () => {

            search.value = "";
            applyFilter();
        });

    syncControls();
    updateStatus();

})();


/* SCHEDULER_INTERACTIVE_UI_V1 */

(function () {

    const list = document.getElementById("sched-list");
    const stats = document.getElementById("sched-stats");
    const status = document.getElementById("sched-status");
    const history = document.getElementById("sched-history");

    if (!list || !stats || !status || !history) return;

    if (document.getElementById("sched-search")) return;

    const toolbar = document.createElement("div");
    toolbar.className = "sched-filter-bar";

    const search = document.createElement("input");

    search.type = "search";
    search.id = "sched-search";
    search.placeholder = "Search scheduled tasks...";
    search.setAttribute("aria-label", "Search scheduled tasks");

    const filter = document.createElement("select");

    filter.id = "sched-filter";
    filter.setAttribute("aria-label", "Filter scheduled tasks");

    filter.add(new Option("All tasks", "all"));
    filter.add(new Option("Active", "active"));
    filter.add(new Option("Disabled", "disabled"));

    const count = document.createElement("span");

    count.id = "sched-filter-count";
    count.setAttribute("role", "status");

    toolbar.append(search, filter, count);

    list.before(toolbar);

    function applyFilter() {

        const query = search.value.trim().toLowerCase();

        const cards = list.querySelectorAll(".sched-card");

        let visible = 0;

        for (const card of cards) {

            const matchesSearch =
                card.textContent.toLowerCase().includes(query);

            const matchesFilter =
                filter.value === "all" ||
                filter.value === card.dataset.state;

            card.hidden = !(matchesSearch && matchesFilter);

            if (!card.hidden) visible++;
        }

        count.textContent = cards.length
            ? visible + " of " + cards.length + " tasks"
            : "No scheduled tasks";

        if (cards.length && !visible) {
            count.textContent = "No matching tasks";
        }
    }

    function enhanceCards() {

        for (const card of list.querySelectorAll(".sched-card")) {

            const buttons = [
                ...card.querySelectorAll(".sched-actions button")
            ];

            const stateButton = buttons.find(button =>
                ["Pause", "Resume"].includes(button.textContent.trim())
            );

            if (!stateButton) continue;

            const active =
                stateButton.textContent.trim() === "Pause";

            card.dataset.state = active ? "active" : "disabled";

            let badge = card.querySelector(".sched-state-label");

            if (!badge) {

                badge = document.createElement("span");
                badge.className = "sched-state-label";

                card.querySelector("h4")?.after(badge);
            }

            badge.dataset.state = card.dataset.state;
            badge.textContent = active ? "Active" : "Disabled";

            for (const button of buttons) {

                button.dataset.action = button.textContent
                    .trim()
                    .toLowerCase()
                    .replace(/\s+/g, "-");
            }
        }

        applyFilter();
    }

    function enhanceStats() {

        for (const item of stats.children) {

            if (item.querySelector(".sched-stat-value")) continue;

            const match = item.textContent.match(/^(.*):\s*(\d+)$/);

            if (!match) continue;

            const label = document.createElement("span");
            label.className = "sched-stat-label";
            label.textContent = match[1];

            const value = document.createElement("strong");
            value.className = "sched-stat-value";
            value.textContent = match[2];

            item.replaceChildren(label, value);
        }
    }

    function updateStatus() {

        const value = status.textContent.trim();

        status.dataset.state =
            value === "Scheduler running"
                ? "running"
                : value === "Scheduler stopped"
                    ? "stopped"
                    : "normal";
    }

    search.addEventListener("input", applyFilter);

    filter.addEventListener("change", applyFilter);

    new MutationObserver(enhanceCards).observe(list, {
        childList: true
    });

    new MutationObserver(enhanceStats).observe(stats, {
        childList: true
    });

    new MutationObserver(updateStatus).observe(status, {
        childList: true,
        characterData: true,
        subtree: true
    });

    new MutationObserver(() => {

        if (!history.children.length) return;

        if (document.getElementById("scheduler-page").hidden) return;

        history.scrollIntoView({
            behavior: "smooth",
            block: "start"
        });

    }).observe(history, {
        childList: true
    });

    document.getElementById("logout")
        ?.addEventListener("click", () => {

            search.value = "";
            filter.value = "all";
            applyFilter();
        });

    enhanceCards();
    enhanceStats();
    updateStatus();

})();


/* SCHEDULER_BUTTON_ICONS_V1 */

(function () {

    const page = document.getElementById("scheduler-page");

    if (!page) return;

    const icons = {

        refresh: '<path d="M20 7v5h-5M4 17v-5h5"/><path d="M6 7a7 7 0 0 1 12-1l2 6M4 12l2 6a7 7 0 0 0 12-1"/>',

        save: '<path d="M19 21H5a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2h12l4 4v12a2 2 0 0 1-2 2z"/><path d="M7 3v6h10V3M7 21v-8h10v8"/>',

        reset: '<path d="M3 12a9 9 0 1 1 3 7M3 4v8h8"/>',

        pause: '<path d="M9 5v14M15 5v14"/>',

        resume: '<path d="M8 5l12 7-12 7z"/>',

        run: '<path d="M8 5l12 7-12 7z"/>',

        edit: '<path d="M12 20h9M16 4l4 4M4 16L16 4l4 4L8 20H4z"/>',

        history: '<circle cx="12" cy="12" r="9"/><path d="M12 7v5l3 2"/>',

        delete: '<path d="M3 6h18M9 6V3h6v3M6 6l1 15h10l1-15M10 10v7M14 10v7"/>',

        total: '<path d="M9 6h12M9 12h12M9 18h12M3 6h1M3 12h1M3 18h1"/>',

        active: '<circle cx="12" cy="12" r="9"/><path d="M10 8l6 4-6 4z"/>',

        disabled: '<circle cx="12" cy="12" r="9"/><path d="M10 8v8M14 8v8"/>',

        failed: '<circle cx="12" cy="12" r="9"/><path d="M12 7v6M12 17h.01"/>'

    };

    function addIcon(element, name) {

        if (!element || !icons[name]) return;

        if (element.querySelector(".sched-ui-icon")) return;

        const svg = document.createElementNS(
            "http://www.w3.org/2000/svg",
            "svg"
        );

        svg.setAttribute("viewBox", "0 0 24 24");
        svg.setAttribute("fill", "none");
        svg.setAttribute("stroke", "currentColor");
        svg.setAttribute("stroke-width", "1.8");
        svg.setAttribute("stroke-linecap", "round");
        svg.setAttribute("stroke-linejoin", "round");
        svg.setAttribute("aria-hidden", "true");
        svg.setAttribute("class", "sched-ui-icon");

        svg.innerHTML = icons[name];

        element.prepend(svg);
    }

    addIcon(document.getElementById("sched-refresh"), "refresh");
    addIcon(document.getElementById("sched-save"), "save");
    addIcon(document.getElementById("sched-cancel"), "reset");

    function enhance() {

        const labels = {
            "Pause": "pause",
            "Resume": "resume",
            "Run Now": "run",
            "Edit": "edit",
            "History": "history",
            "Delete": "delete"
        };

        page.querySelectorAll(".sched-actions button")
            .forEach(button => {

                const name = button.textContent.trim();

                addIcon(button, labels[name]);

            });

        const statIcons = [
            "total",
            "active",
            "disabled",
            "failed"
        ];

        page.querySelectorAll(".sched-stat-label")
            .forEach((label, index) => {

                addIcon(label, statIcons[index]);

                const svg = label.querySelector("svg");

                if (svg) label.append(svg);

            });

    }

    for (const id of ["sched-list", "sched-stats"]) {

        const root = document.getElementById(id);

        if (root) {

            new MutationObserver(enhance).observe(root, {
                childList: true
            });

        }
    }

    enhance();

})();


/* GITHUB_BUTTON_ICONS_V2 */

(function () {

    const page = document.getElementById("github-page");

    if (!page) return;

    const icons = {

        folder: '<path d="M3 7V5h7l2 2h9v12H3z"/>',

        analyze: '<path d="M4 20V10M10 20V4M16 20V13M22 20V7"/>',

        ai: '<path d="M12 2l3 7 7 3-7 3-3 7-3-7-7-3 7-3z"/>',

        chat: '<path d="M21 11a9 9 0 0 1-9 9H3l2-5a9 9 0 1 1 16-4z"/>',

        architecture: '<rect x="9" y="2" width="6" height="6" rx="1"/><rect x="2" y="16" width="6" height="6" rx="1"/><rect x="16" y="16" width="6" height="6" rx="1"/><path d="M12 8v4M5 16v-4h14v4"/>',

        download: '<path d="M12 3v12M7 10l5 5 5-5M4 16v5h16v-5"/>',

        history: '<circle cx="12" cy="12" r="9"/><path d="M12 6v6l4 2"/>',

        clear: '<path d="M6 6l12 12M18 6L6 18"/>',

        search: '<circle cx="10" cy="10" r="6"/><path d="M15 15l6 6"/>',

        copy: '<rect x="8" y="8" width="12" height="12" rx="2"/><path d="M16 8V4H4v12h4"/>',

        refresh: '<path d="M20 7v5h-5M4 17v-5h5M6 7a7 7 0 0 1 12-1l2 6M4 12l2 6a7 7 0 0 0 12-1"/>',

        send: '<path d="M3 3l18 9-18 9 4-9zM7 12h14"/>'

    };

    function addIcon(element, name) {

        if (!element || !icons[name]) return;

        if (element.querySelector(".gh-ui-icon")) return;

        const svg = document.createElementNS(
            "http://www.w3.org/2000/svg",
            "svg"
        );

        svg.setAttribute("viewBox", "0 0 24 24");
        svg.setAttribute("fill", "none");
        svg.setAttribute("stroke", "currentColor");
        svg.setAttribute("stroke-width", "1.8");
        svg.setAttribute("stroke-linecap", "round");
        svg.setAttribute("stroke-linejoin", "round");
        svg.setAttribute("aria-hidden", "true");
        svg.setAttribute("class", "gh-ui-icon");

        svg.innerHTML = icons[name];

        element.prepend(svg);
    }

    const buttons = {

        "#gh-open-form button[type=submit]": "folder",

        "#gh-analyze": "analyze",

        "#gh-ai-analyze": "ai",

        "#gh-ask": "chat",

        "#gh-architecture": "architecture",

        "#gh-report-pdf": "download",

        "#gh-clear-repo": "clear",

        "#gh-history-toggle": "history",

        "#gh-history-clear": "clear",

        "#gh-search-form button[type=submit]": "search",

        "#gh-clear-search": "clear",

        "#gh-ai-copy": "copy",

        "#gh-ai-clear": "clear",

        "#gh-chat-clear": "clear",

        "#gh-chat-form button[type=submit]": "send",

        "#gh-arch-copy": "copy",

        "#gh-arch-export": "download",

        "#gh-arch-retry": "refresh",

        "#gh-arch-clear": "clear"

    };

    function enhance() {

        for (const [selector, icon] of Object.entries(buttons)) {

            addIcon(page.querySelector(selector), icon);

        }
    }

    enhance();

    new MutationObserver(enhance).observe(page, {
        childList: true,
        subtree: true
    });

})();


/* DOCUMENT_INTERACTIVE_UI_V1 */

(function () {

    const page = document.getElementById("documents-page");
    const upload = document.getElementById("upload");
    const uploadBtn = document.getElementById("upload-btn");
    const list = document.getElementById("document-list");
    const kb = document.getElementById("kb-status");
    const refresh = document.getElementById("kb-refresh");

    if (!page || !upload || !uploadBtn ||
        !list || !kb || !refresh) return;

    if (document.getElementById("doc-search")) return;

    const icons = {

        upload: '<path d="M12 16V3M7 8l5-5 5 5M4 15v6h16v-6"/>',

        refresh: '<path d="M20 7v5h-5M4 17v-5h5M6 7a7 7 0 0 1 12-1l2 6M4 12l2 6a7 7 0 0 0 12-1"/>',

        delete: '<path d="M3 6h18M9 6V3h6v3M6 6l1 15h10l1-15M10 10v7M14 10v7"/>',

        file: '<path d="M5 3h9l5 5v13H5zM14 3v6h5M8 13h8M8 17h8"/>'

    };

    function addIcon(element, name) {

        if (!element || !icons[name]) return;

        if (element.querySelector(".doc-ui-icon")) return;

        const svg = document.createElementNS(
            "http://www.w3.org/2000/svg",
            "svg"
        );

        svg.setAttribute("viewBox", "0 0 24 24");
        svg.setAttribute("fill", "none");
        svg.setAttribute("stroke", "currentColor");
        svg.setAttribute("stroke-width", "1.8");
        svg.setAttribute("stroke-linecap", "round");
        svg.setAttribute("stroke-linejoin", "round");
        svg.setAttribute("aria-hidden", "true");
        svg.setAttribute("class", "doc-ui-icon");

        svg.innerHTML = icons[name];

        element.prepend(svg);
    }

    /* Professional upload area */

    const uploadBox = document.createElement("section");
    uploadBox.className = "doc-upload-box";

    const uploadIcon = document.createElement("div");
    uploadIcon.className = "doc-upload-icon";

    addIcon(uploadIcon, "upload");

    const heading = document.createElement("h3");
    heading.textContent = "Upload a document";

    const hint = document.createElement("p");
    hint.textContent =
        "Supported formats: PDF, TXT and Markdown";

    const fileInfo = document.createElement("p");
    fileInfo.className = "doc-file-info";
    fileInfo.setAttribute("role", "status");
    fileInfo.textContent = "No file selected";

    upload.before(uploadBox);

    uploadBox.append(
        uploadIcon,
        heading,
        hint,
        upload,
        fileInfo,
        uploadBtn
    );

    addIcon(uploadBtn, "upload");

    function updateFileInfo() {

        const file = upload.files[0];

        fileInfo.textContent = file
            ? file.name + " - " +
              (file.size / 1024).toFixed(1) + " KB"
            : "No file selected";
    }

    upload.addEventListener("change", updateFileInfo);

    /* Document library header */

    const libraryHeader = document.createElement("div");
    libraryHeader.className = "doc-library-header";

    const libraryTitle = document.createElement("h3");
    libraryTitle.textContent = "Your Documents";

    const count = document.createElement("span");
    count.className = "doc-library-count";
    count.setAttribute("role", "status");

    libraryHeader.append(libraryTitle, count);

    const search = document.createElement("input");

    search.type = "search";
    search.id = "doc-search";
    search.placeholder = "Search your documents...";
    search.setAttribute("aria-label", "Search documents");

    list.before(libraryHeader, search);

    function filterDocuments() {

        const query = search.value.trim().toLowerCase();

        const cards = list.querySelectorAll(".doc-row");

        let visible = 0;

        for (const card of cards) {

            const name = card.querySelector("span")
                ?.textContent || "";

            card.hidden =
                !name.toLowerCase().includes(query);

            if (!card.hidden) visible++;
        }

        count.textContent =
            visible + " of " + cards.length + " documents";

        if (cards.length && !visible) {
            count.textContent = "No matching documents";
        }
    }

    search.addEventListener("input", filterDocuments);

    function enhanceDocuments() {

        list.querySelectorAll(".doc-row button")
            .forEach(button => {

                if (button.textContent.trim() === "Delete") {
                    addIcon(button, "delete");
                }

            });

        filterDocuments();
        updateFileInfo();
    }

    new MutationObserver(enhanceDocuments).observe(list, {
        childList: true
    });

    /* Knowledge Base header */

    const kbHeading = [...page.children].find(element =>

        element.tagName === "H3" &&
        element.textContent.trim() === "Knowledge Base"

    );

    if (kbHeading) {

        const kbHeader = document.createElement("div");
        kbHeader.className = "doc-kb-header";

        kbHeading.before(kbHeader);

        kbHeader.append(kbHeading, refresh);
    }

    addIcon(refresh, "refresh");

    function enhanceKnowledgeBase() {

        for (const row of kb.querySelectorAll(".doc-row")) {

            const label =
                row.querySelector("span")?.textContent || "";

            row.dataset.indexState =
                /Indexed\s*\(/i.test(label)
                    ? "indexed"
                    : /\bPending\s*$/i.test(label)
                        ? "pending"
                        : "unknown";

            for (const button of row.querySelectorAll("button")) {

                if (button.textContent.trim() === "Reindex") {
                    addIcon(button, "refresh");
                }

            }
        }
    }

    new MutationObserver(enhanceKnowledgeBase).observe(kb, {
        childList: true
    });

    document.getElementById("logout")
        ?.addEventListener("click", () => {

            search.value = "";
            filterDocuments();
            fileInfo.textContent = "No file selected";
        });

    enhanceDocuments();
    enhanceKnowledgeBase();

})();


/* ANALYTICS_DASHBOARD_INTERACTIVE_V1 */

(function () {

    const usage = document.getElementById("usage-stats");
    const admin = document.getElementById("admin-stats");

    if (!usage || !admin) return;

    if (document.getElementById("analytics-charts")) return;

    const icons = {

        activity: '<path d="M3 12h4l3-8 4 16 3-8h4"/>',

        tokens: '<ellipse cx="12" cy="5" rx="8" ry="3"/><path d="M4 5v14a8 3 0 0 0 16 0V5M4 12a8 3 0 0 0 16 0"/>',

        cost: '<path d="M12 2v20M17 6H9a4 4 0 0 0 0 8h6a4 4 0 0 1 0 8H6" transform="translate(0 -2)"/>',

        users: '<circle cx="12" cy="7" r="4"/><path d="M4 21v-3a8 8 0 0 1 16 0v3"/>',

        chat: '<path d="M21 11a9 9 0 0 1-9 9H3l2-5a9 9 0 1 1 16-4z"/>',

        refresh: '<path d="M20 7v5h-5M4 17v-5h5M6 7a7 7 0 0 1 12-1l2 6M4 12l2 6a7 7 0 0 0 12-1"/>'

    };

    function svg(name) {

        const element = document.createElementNS(
            "http://www.w3.org/2000/svg",
            "svg"
        );

        element.setAttribute("viewBox", "0 0 24 24");
        element.setAttribute("fill", "none");
        element.setAttribute("stroke", "currentColor");
        element.setAttribute("stroke-width", "1.8");
        element.setAttribute("stroke-linecap", "round");
        element.setAttribute("stroke-linejoin", "round");
        element.setAttribute("aria-hidden", "true");

        element.innerHTML = icons[name];

        return element;
    }

    function node(tag, className, text) {

        const element = document.createElement(tag);

        if (className) element.className = className;

        if (text !== undefined) {
            element.textContent = text;
        }

        return element;
    }

    /* Right-aligned refresh buttons */

    function enhanceHeader(pageId, tabId, description) {

        const page = document.getElementById(pageId);

        if (!page || page.querySelector(".analytics-header")) return;

        const heading = page.querySelector("h2");

        if (!heading) return;

        const header = node("div", "analytics-header");
        const title = node("div");

        const refresh = node(
            "button",
            "analytics-refresh",
            "Refresh"
        );

        refresh.type = "button";

        refresh.prepend(svg("refresh"));

        refresh.addEventListener("click", () => {

            document.getElementById(tabId)?.click();

        });

        heading.before(header);

        title.append(
            heading,
            node("p", "", description)
        );

        header.append(title, refresh);
    }

    enhanceHeader(
        "usage-page",
        "usage-tab",
        "Monitor AI requests, token usage and estimated costs."
    );

    enhanceHeader(
        "admin-page",
        "admin-tab",
        "Monitor application usage and platform statistics."
    );

    /* Real statistics cards */

    function enhanceCards(root) {

        for (const card of root.querySelectorAll(".stat")) {

            if (card.dataset.analyticsReady === "true") continue;

            const value = card.querySelector("b");
            const label = card.querySelector("span");

            if (!value || !label) continue;

            const labelText = label.textContent.trim();

            let iconName = "activity";

            if (/cost/i.test(labelText)) {

                iconName = "cost";
                card.dataset.metric = "cost";

            } else if (/token/i.test(labelText)) {

                iconName = "tokens";

            } else if (/users/i.test(labelText)) {

                iconName = "users";

            } else if (/chat/i.test(labelText)) {

                iconName = "chat";
            }

            const labelRow = node(
                "div",
                "analytics-stat-label"
            );

            const iconBox = node(
                "div",
                "analytics-stat-icon"
            );

            iconBox.append(svg(iconName));

            labelRow.append(label, iconBox);

            card.prepend(labelRow);

            card.dataset.metricLabel = labelText;
            card.dataset.analyticsReady = "true";
        }
    }

    /* Chart area */

    const charts = node("div", "analytics-charts");

    charts.id = "analytics-charts";

    usage.after(charts);

    function metric(label) {

        const card = [...usage.querySelectorAll(".stat")]
            .find(item => item.dataset.metricLabel === label);

        if (!card) return null;

        const raw = card.querySelector("b")
            ?.textContent.trim();

        if (!raw || !/^\d+$/.test(raw.replace(/,/g, ""))) {
            return null;
        }

        const value = Number(raw.replace(/,/g, ""));

        return Number.isSafeInteger(value) ? value : null;
    }

    function makeChart(title, description, entries) {

        const panel = node("section", "analytics-chart");

        panel.append(
            node("h3", "", title),
            node("p", "", description)
        );

        if (entries.some(item => item.value === null)) {

            panel.append(node(
                "div",
                "analytics-empty",
                "Usage data is not available."
            ));

            return panel;
        }

        const total = entries.reduce(
            (sum, item) => sum + item.value, 0
        );

        if (!total) {

            panel.append(node(
                "div",
                "analytics-empty",
                "No usage recorded yet."
            ));

            return panel;
        }

        entries.forEach((entry, index) => {

            const percentage = entry.value / total * 100;

            const row = node(
                "div",
                "analytics-bar-row"
            );

            const label = node(
                "div",
                "analytics-bar-label"
            );

            label.append(
                node("span", "", entry.label),
                node(
                    "strong",
                    "",
                    entry.value.toLocaleString() +
                    " (" + percentage.toFixed(1) + "%)"
                )
            );

            const track = node(
                "div",
                "analytics-bar-track"
            );

            track.setAttribute("role", "img");

            track.setAttribute(
                "aria-label",
                entry.label + ": " + percentage.toFixed(1) + "%"
            );

            const fill = node(
                "div",
                "analytics-bar-fill" +
                (index === 1 ? " secondary" : "")
            );

            fill.style.width = percentage + "%";

            track.append(fill);

            row.append(label, track);

            panel.append(row);
        });

        panel.append(node(
            "div",
            "analytics-chart-total",
            "Total: " + total.toLocaleString()
        ));

        return panel;
    }

    function updateUsage() {

        enhanceCards(usage);

        charts.replaceChildren(
            makeChart(
                "Token Consumption",
                "Input and reported output tokens",
                [
                    {
                        label: "Input tokens",
                        value: metric("Input tokens")
                    },
                    {
                        label: "Output tokens",
                        value: metric(
                            "Output tokens (incl. reported thinking)"
                        )
                    }
                ]
            ),

            makeChart(
                "Request Distribution",
                "Chat and specialized agent requests",
                [
                    {
                        label: "Chat requests",
                        value: metric("Chat requests")
                    },
                    {
                        label: "Agent requests",
                        value: metric("Agent requests")
                    }
                ]
            )
        );
    }

    new MutationObserver(updateUsage).observe(usage, {
        childList: true
    });

    new MutationObserver(() => {
        enhanceCards(admin);
    }).observe(admin, {
        childList: true
    });

    /* Accurate billing information */

    const usageHint = document.querySelector(
        "#usage-page > .hint"
    );

    if (usageHint) {

        usageHint.textContent =
            "Token-based cost estimates only. Other tool charges " +
            "may not be included. Check your AI provider's billing " +
            "dashboard for actual costs.";
    }

    document.getElementById("logout")
        ?.addEventListener("click", () => {

            usage.replaceChildren();
            admin.replaceChildren();
            charts.replaceChildren();
        });

    updateUsage();
    enhanceCards(admin);

})();


/* SETTINGS_AUTH_INTERACTIVE_UI_V1 */

(function () {

    const settings = document.getElementById("settings-page");
    const auth = document.getElementById("auth");

    if (!settings || !auth) return;

    if (settings.querySelector(".settings-section")) return;

    const icons = {

        settings: '<circle cx="12" cy="12" r="3"/><path d="M12 2v4M12 18v4M2 12h4M18 12h4M5 5l3 3M16 16l3 3M5 19l3-3M16 8l3-3"/>',

        memory: '<rect x="4" y="4" width="16" height="16" rx="3"/><path d="M9 9h6v6H9zM9 1v3M15 1v3M9 20v3M15 20v3M1 9h3M1 15h3M20 9h3M20 15h3"/>',

        shield: '<path d="M12 2l9 4v6c0 5-5 9-9 10-4-1-9-5-9-10V6zM8 12l3 3 5-5"/>',

        save: '<path d="M19 21H5a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2h12l4 4v12a2 2 0 0 1-2 2zM7 3v6h10V3M7 21v-8h10v8"/>',

        add: '<path d="M12 5v14M5 12h14"/>',

        delete: '<path d="M3 6h18M9 6V3h6v3M6 6l1 15h10l1-15M10 10v7M14 10v7"/>'

    };

    function addIcon(element, name) {

        if (!element || !icons[name]) return;

        if (element.querySelector(".settings-ui-icon")) return;

        const svg = document.createElementNS(
            "http://www.w3.org/2000/svg",
            "svg"
        );

        svg.setAttribute("viewBox", "0 0 24 24");
        svg.setAttribute("fill", "none");
        svg.setAttribute("stroke", "currentColor");
        svg.setAttribute("stroke-width", "1.8");
        svg.setAttribute("stroke-linecap", "round");
        svg.setAttribute("stroke-linejoin", "round");
        svg.setAttribute("aria-hidden", "true");
        svg.setAttribute("class", "settings-ui-icon");

        svg.innerHTML = icons[name];

        element.prepend(svg);
    }

    function section(title, description, iconName, elements) {

        const nodes = elements.filter(Boolean);

        if (!nodes.length) return;

        const box = document.createElement("section");
        box.className = "settings-section";

        const header = document.createElement("div");
        header.className = "settings-section-header";

        const icon = document.createElement("div");
        icon.className = "settings-section-icon";

        addIcon(icon, iconName);

        const text = document.createElement("div");

        const heading = document.createElement("h3");
        heading.textContent = title;

        const desc = document.createElement("p");
        desc.textContent = description;

        text.append(heading, desc);

        header.append(icon, text);

        nodes[0].before(box);

        box.append(header, ...nodes);

        return box;
    }

    const el = id => document.getElementById(id);

    const label = id => el(id)?.closest("label");

    /* Preserve existing settings controls */

    const modelLabel = label("model");
    const themeLabel = label("theme");
    const instructionsLabel = label("instructions");

    const memoryHeading = [...settings.children].find(
        item => item.tagName === "H3" &&
            item.textContent.trim() === "AI Memory"
    );

    const privacyHeading = [...settings.children].find(
        item => item.tagName === "H3" &&
            item.textContent.trim() === "Privacy & history"
    );

    const memoryHint = [...settings.children].find(
        item => item.tagName === "P" &&
            item.textContent.includes("Saved memories")
    );

    const privacyHint = [...settings.children].find(
        item => item.tagName === "P" &&
            item.textContent.includes("uploaded documents")
    );

    section(
        "General Settings",
        "Manage your AI model and workspace appearance.",
        "settings",
        [
            modelLabel,
            themeLabel,
            instructionsLabel,
            el("save-settings")
        ]
    );

    const memorySection = section(
        "AI Memory",
        "Manage information remembered by your AI assistant.",
        "memory",
        [
            label("memory-enabled"),
            memoryHint,
            el("memory-list"),
            label("memory-new"),
            el("memory-add"),
            el("memory-clear")
        ]
    );

    section(
        "Privacy & History",
        "Manage your stored conversation history.",
        "shield",
        [
            el("delete-all"),
            privacyHint
        ]
    );

    if (memorySection) {
        label("memory-enabled")
            ?.classList.add("settings-memory-toggle");
    }

    memoryHeading?.remove();
    privacyHeading?.remove();

    for (const line of settings.querySelectorAll(":scope > hr")) {
        line.remove();
    }

    /* Button icons */

    addIcon(el("save-settings"), "save");
    addIcon(el("memory-add"), "add");
    addIcon(el("memory-clear"), "delete");
    addIcon(el("delete-all"), "delete");

    const memoryList = el("memory-list");

    function enhanceMemory() {

        memoryList?.querySelectorAll("button")
            .forEach(button => {

                const text = button.textContent.trim();

                if (text === "Save") addIcon(button, "save");
                if (text === "Delete") addIcon(button, "delete");

            });
    }

    if (memoryList) {

        new MutationObserver(enhanceMemory).observe(
            memoryList,
            { childList: true }
        );
    }

    enhanceMemory();

    /* Character counters */

    function addCounter(id) {

        const input = el(id);

        if (!input || input.maxLength < 0) return;

        const count = document.createElement("small");
        count.className = "settings-character-count";

        input.after(count);

        function update() {

            count.textContent =
                input.value.length + " / " +
                input.maxLength + " characters";
        }

        input.addEventListener("input", update);

        el("settings-tab")?.addEventListener("click", () => {
            setTimeout(update, 0);
        });

        update();
    }

    addCounter("instructions");
    addCounter("memory-new");

    /* Authentication labels */

    const email = el("email");
    const password = el("password");

    function wrapLabel(input, text) {

        if (!input) return;

        if (input.closest("label")) return;

        const field = document.createElement("label");
        field.htmlFor = input.id;

        const caption = document.createElement("span");
        caption.textContent = text;

        input.before(field);
        field.append(caption, input);
    }

    wrapLabel(email, "Email address");
    wrapLabel(password, "Password");

    /* Password visibility */

    if (password && !el("auth-password-toggle")) {

        const wrapper = document.createElement("span");
        wrapper.className = "auth-password-wrap";

        password.before(wrapper);
        wrapper.append(password);

        const toggle = document.createElement("button");

        toggle.id = "auth-password-toggle";
        toggle.type = "button";
        toggle.innerHTML = `<svg width="20" height="20" viewBox="0 0 24 24"
fill="none" stroke="currentColor" stroke-width="1.7"
stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">
<path d="M2 12s4-7 10-7 10 7 10 7-4 7-10 7-10-7-10-7z"/>
<circle cx="12" cy="12" r="3"/>
</svg>`;
        toggle.setAttribute("aria-label", "Show password");
        toggle.setAttribute("aria-pressed", "false");

        function hidePassword() {

            password.type = "password";
            toggle.innerHTML = `<svg width="20" height="20" viewBox="0 0 24 24"
fill="none" stroke="currentColor" stroke-width="1.7"
stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">
<path d="M2 12s4-7 10-7 10 7 10 7-4 7-10 7-10-7-10-7z"/>
<circle cx="12" cy="12" r="3"/>
</svg>`;
            toggle.setAttribute("aria-label", "Show password");
            toggle.setAttribute("aria-pressed", "false");
        }

        toggle.addEventListener("click", () => {

            if (password.type === "password") {

                password.type = "text";
                toggle.innerHTML = `<svg width="20" height="20" viewBox="0 0 24 24"
fill="none" stroke="currentColor" stroke-width="1.7"
stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">
<path d="M3 3l18 18M10 5h2c6 0 10 7 10 7a15 15 0 0 1-3 4M6 6C3 9 2 12 2 12s4 7 10 7a10 10 0 0 0 5-1"/>
</svg>`;
                toggle.setAttribute("aria-label", "Hide password");
                toggle.setAttribute("aria-pressed", "true");

            } else {

                hidePassword();
            }
        });

        wrapper.append(toggle);

        el("toggle-auth")?.addEventListener(
            "click", hidePassword
        );

        el("auth-form")?.addEventListener(
            "submit", hidePassword
        );

        el("logout")?.addEventListener(
            "click", hidePassword
        );
    }

    const note = document.createElement("p");
    note.className = "auth-security-note";
    note.textContent =
        "Use a strong password of at least 12 characters.";

    auth.querySelector(".auth-card")?.append(note);

})();


/* SIDEBAR_PERMANENT_FOOTER_JS_V1 */

(function () {

    function fixSidebar() {

        const sidebar = document.querySelector(
            "#workspace .sidebar"
        );

        const history = document.getElementById(
            "chat-history-panel"
        );

        const logout = document.getElementById("logout");

        const menu = sidebar?.querySelector(".side-bottom");

        if (!sidebar || !history || !logout || !menu) return;

        if (sidebar.querySelector(".sidebar-fixed-footer")) return;

        const scrollArea = document.createElement("div");

        scrollArea.className = "sidebar-scroll-area";

        history.before(scrollArea);

        scrollArea.append(history, menu);

        const footer = document.createElement("div");

        footer.className = "sidebar-fixed-footer";

        footer.append(logout);

        sidebar.append(footer);
    }

    if (document.readyState === "loading") {

        document.addEventListener(
            "DOMContentLoaded",
            fixSidebar
        );

    } else {

        fixSidebar();
    }

})();


// AUTO_SCROLL_OUTPUT_V1
(() => {

    let observer = null;
    let scrollTimer = null;

    function scrollToOutput(id) {

        const target = document.getElementById(id);

        if (!target || !target.getClientRects().length) {
            return;
        }

        target.scrollIntoView({
            behavior: window.matchMedia(
                '(prefers-reduced-motion: reduce)'
            ).matches ? 'instant' : 'smooth',
            block: 'start'
        });

        target.classList.remove('output-highlight');

        requestAnimationFrame(() => {
            target.classList.add('output-highlight');
        });

        setTimeout(() => {
            target.classList.remove('output-highlight');
        }, 1800);
    }

    function watchOutput(id) {

        if (observer) observer.disconnect();
        clearTimeout(scrollTimer);

        const target = document.getElementById(id);

        if (!target) return;

        function reveal() {

            if (target.getClientRects().length) {
                scrollToOutput(id);
                return true;
            }

            return false;
        }

        requestAnimationFrame(() => reveal());

        observer = new MutationObserver(() => {

            clearTimeout(scrollTimer);

            scrollTimer = setTimeout(() => {
                if (reveal()) {
                    observer.disconnect();
                }
            }, 150);

        });

        observer.observe(target, {
            childList: true,
            subtree: true,
            attributes: true,
            characterData: true,
            attributeFilter: ['hidden']
        });

    }

    const buttons = {

        'gh-ask': 'gh-chat-panel',

        'gh-ai-analyze': 'gh-ai-panel',

        'gh-architecture': 'gh-architecture-panel',

        'gh-arch-retry': 'gh-architecture-panel',

        'gh-history-toggle': 'gh-history-panel',

        'gh-analyze': 'gh-analysis'

    };

    document.addEventListener('click', event => {

        const button = event.target.closest('button');

        if (!button || button.disabled) return;

        if (buttons[button.id]) {
            watchOutput(buttons[button.id]);
        }

        if (button.hasAttribute('data-gh-question')) {
            watchOutput('gh-chat-messages');
        }

    });

    document.addEventListener('submit', event => {

        const forms = {
            'gh-open-form': 'gh-summary',
            'gh-chat-form': 'gh-chat-messages'
        };

        if (forms[event.target.id]) {
            watchOutput(forms[event.target.id]);
        }

    });

})();


// RESPONSE_COMPLETION_SCROLL_V2
(() => {

    const targets = [
        '#gh-ai-report',
        '#gh-arch-report',
        '.gh-chat-answer'
    ].join(',');

    const seen = new WeakMap();

    function checkResults() {

        document.querySelectorAll(targets).forEach(el => {

            const raw = el.dataset.raw;

            if (!raw || !raw.trim()) return;

            if (!el.getClientRects().length) return;

            if (seen.get(el) === raw) return;

            seen.set(el, raw);

            requestAnimationFrame(() => {

                if (!el.isConnected ||
                    !el.getClientRects().length) return;

                el.scrollIntoView({
                    behavior: matchMedia(
                        '(prefers-reduced-motion: reduce)'
                    ).matches ? 'auto' : 'smooth',
                    block: 'start'
                });

            });

        });

    }

    let timer;

    const observer = new MutationObserver(() => {
        clearTimeout(timer);
        timer = setTimeout(checkResults, 150);
    });

    observer.observe(document.body, {
        subtree: true,
        childList: true,
        attributes: true,
        attributeFilter: ['data-raw', 'hidden']
    });

})();


// MODERN_UI_ICONS_V1

(function () {
    const icons = {
        plus: '<path d="M12 5v14M5 12h14"/>',
        history: '<path d="M3 12a9 9 0 1 0 9-9 9 9 0 0 0-6 2.3L3 8"/><path d="M3 3v5h5M12 7v5l4 2"/>',
        clock: '<circle cx="12" cy="12" r="9"/><path d="M12 7v5l3 2"/>',
        tools: '<path d="M14 6l4 4M5 19l9-9M14 6a5 5 0 0 0-6 6L3 17l4 4 5-5a5 5 0 0 0 6-6"/>',
        bot: '<rect x="4" y="7" width="16" height="13" rx="3"/><path d="M12 3v4M8 12h.01M16 12h.01M9 16h6"/>',
        code: '<path d="m8 6-6 6 6 6m8-12 6 6-6 6M14 4l-4 16"/>',
        file: '<path d="M6 3h8l4 4v14H6zM14 3v5h4M9 13h6M9 17h6"/>',
        chart: '<path d="M4 3v17h17M8 15v-4M12 15V6M16 15v-6M20 15V4"/>',
        settings: '<circle cx="12" cy="12" r="3"/><circle cx="12" cy="12" r="9" stroke-dasharray="5 3"/>',
        logout: '<path d="M10 17l5-5-5-5M15 12H3M14 3h6v18h-6"/>',
        mic: '<rect x="9" y="2" width="6" height="13" rx="3"/><path d="M5 10v2a7 7 0 0 0 14 0v-2M12 19v3M8 22h8"/>',
        bell: '<path d="M18 8a6 6 0 0 0-12 0c0 7-3 7-3 9h18c0-2-3-2-3-9M10 21h4"/>'
    };

    function addIcon(button, name, label) {
        if (!button || button.querySelector('.modern-ui-icon')) return;

        const span = document.createElement('span');
        span.className = 'modern-ui-icon';
        span.setAttribute('aria-hidden', 'true');

        span.innerHTML =
            '<svg width="18" height="18" viewBox="0 0 24 24" fill="none" ' +
            'stroke="currentColor" stroke-width="1.7" ' +
            'stroke-linecap="round" stroke-linejoin="round">' +
            icons[name] + '</svg>';

        if (label) {
            button.setAttribute('aria-label', label);
            button.replaceChildren(span);

            const text = document.createElement('span');
            text.textContent = label;
            button.appendChild(text);
        } else {
            button.prepend(span);
        }
    }

    function applyModernIcons() {
        addIcon(
            document.getElementById('new-chat'),
            'plus',
            'New chat'
        );

        const items = {
            'Workflow Scheduler': 'clock',
            'MCP Tools': 'tools',
            'AI Agents': 'bot',
            'GitHub Repository': 'code',
            'Documents': 'file',
            'Usage dashboard': 'chart',
            'Settings': 'settings'
        };

        document.querySelectorAll(
            '#workspace .sidebar .side-bottom > button'
        ).forEach(button => {
            const content = button.textContent.trim();

            for (const [label, icon] of Object.entries(items)) {
                if (content.toLowerCase().includes(label.toLowerCase())) {
                    addIcon(button, icon, label);
                    break;
                }
            }
        });

        addIcon(
            document.getElementById('logout'),
            'logout',
            'Logout'
        );
    }

    if (document.readyState === 'loading') {
        document.addEventListener('DOMContentLoaded', applyModernIcons);
    } else {
        applyModernIcons();
    }

    window.addEventListener('load', applyModernIcons);
})();


// MCP_AUTO_RESULT_RESET_V1

(function () {
    const page = document.getElementById("mcp-page");
    const result = document.getElementById("mcp-result");

    if (!page || !result) return;

    function clearResult() {
        result.textContent = "";
    }

    const observer = new MutationObserver(() => {
        clearResult();
    });

    observer.observe(page, {
        attributes: true,
        attributeFilter: ["hidden"]
    });

    const resultObserver = new MutationObserver(() => {
        if (page.hidden && result.textContent) {
            clearResult();
        }
    });

    resultObserver.observe(result, {
        childList: true,
        subtree: true,
        characterData: true
    });
})();

/* NEXUS_AGENT_HISTORY_ICON_V1 */

(function () {
    const grid = document.getElementById("agents-grid");

    if (!grid) return;

    function updateHistoryButtons() {
        grid.querySelectorAll(".agent-card").forEach(card => {

            const history = card.querySelector(
                "button[data-agent-history]"
            );

            const open = card.querySelector(
                "button[data-enabled]:not([data-agent-history])"
            ) || card.querySelector(
                "button:not([data-agent-history])"
            );

            if (!history || !open) return;

            if (history.dataset.iconReady === "true") return;

            history.innerHTML = `
                <svg width="21" height="21"
                    viewBox="0 0 24 24"
                    fill="none"
                    stroke="currentColor"
                    stroke-width="1.8"
                    stroke-linecap="round"
                    stroke-linejoin="round"
                    aria-hidden="true">
                    <path d="M3 12a9 9 0 1 0 9-9
                             9 9 0 0 0-6.5 2.8L3 8"/>
                    <path d="M3 3v5h5"/>
                    <path d="M12 7v5l4 2"/>
                </svg>
            `;


            const historyLabel = document.createElement("span");
            historyLabel.textContent = "History";
            historyLabel.className = "agent-history-label";
            history.appendChild(historyLabel);

            history.title = "Agent History";

            history.setAttribute(
                "aria-label", "Agent History"
            );

            history.dataset.iconReady = "true";

            const row = document.createElement("div");
            row.className = "agent-card-button-row";

            open.before(row);
            row.append(open, history);
        });
    }

    new MutationObserver(updateHistoryButtons).observe(
        grid, { childList: true, subtree: true }
    );

    updateHistoryButtons();
})();

/* NEXUS_PROFESSIONAL_AGENT_ICONS_V1 */

(function () {
    const grid = document.getElementById("agents-grid");

    if (!grid) return;

    const icons = {
        "Research Agent":
            '<circle cx="11" cy="11" r="7"/><path d="m20 20-4-4"/>',

        "Coding Agent":
            '<path d="m8 6-6 6 6 6m8-12 6 6-6 6M14 4l-4 16"/>',

        "Document Agent":
            '<path d="M6 3h8l4 4v14H6zM14 3v5h4M9 13h6M9 17h6"/>',

        "Data Analyst Agent":
            '<path d="M3 3v18h18M7 17v-5M12 17V7M17 17v-9"/>',

        "Email Agent":
            '<rect x="3" y="5" width="18" height="14" rx="3"/><path d="m3 7 9 6 9-6"/>',

        "Automation Agent":
            '<rect x="3" y="3" width="6" height="6" rx="1"/><rect x="15" y="15" width="6" height="6" rx="1"/><path d="M9 6h9v9M6 9v9h9"/>',

        "GitHub Agent":
            '<circle cx="6" cy="5" r="2"/><circle cx="18" cy="6" r="2"/><circle cx="6" cy="19" r="2"/><path d="M6 7v10M18 8v2c0 5-12 5-12 7"/>',

        "SQL Agent":
            '<ellipse cx="12" cy="5" rx="8" ry="3"/><path d="M4 5v14c0 4 16 4 16 0V5M4 12c0 4 16 4 16 0"/>'
    };

    function svg(content, size = 22) {
        return '<svg width="' + size +
            '" height="' + size +
            '" viewBox="0 0 24 24" fill="none" ' +
            'stroke="currentColor" stroke-width="1.8" ' +
            'stroke-linecap="round" stroke-linejoin="round" ' +
            'aria-hidden="true" style="pointer-events:none">' +
            content + '</svg>';
    }

    function updateCards() {
        grid.querySelectorAll(".agent-card").forEach(card => {
            const name = card.querySelector("h3")
                ?.textContent.trim();

            const icon = card.querySelector(".agent-icon");

            if (icon && icons[name] &&
                icon.dataset.professionalIcon !== "true") {

                icon.dataset.professionalIcon = "true";
                icon.innerHTML = svg(icons[name]);
            }

            const open = card.querySelector(
                ".agent-card-button-row button:not([data-agent-history])"
            );

            if (open && !open.disabled &&
                open.dataset.arrowReady !== "true") {

                open.dataset.arrowReady = "true";

                open.insertAdjacentHTML(
                    "beforeend",
                    svg('<path d="M5 12h14m-6-6 6 6-6 6"/>', 15)
                );
            }

            const history = card.querySelector(
                "button[data-agent-history]"
            );

            if (history) {
                history.title = "View " + (name || "agent") + " history";
                history.setAttribute("aria-label", history.title);
            }
        });
    }

    new MutationObserver(updateCards).observe(
        grid, {childList: true, subtree: true}
    );

    updateCards();
})();
