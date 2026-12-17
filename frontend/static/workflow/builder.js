// VISUAL_WORKFLOW_BUILDER_V1
document.getElementById('workflow-builder-tab')
    .addEventListener('click', () => {
        showPage('workflow-builder');
    });


// VISUAL_WORKFLOW_CANVAS_V1
(() => {
    const page = document.getElementById('workflow-builder-page');
    const canvas = document.getElementById('wf-canvas');
    // NEXUS_CANVAS_VIEW_V1
    const world = document.createElement('div');
    world.className = 'wf-world';
    canvas.append(world);
    let view = {x:0, y:0, scale:1};
    let redrawMap = () => {};
    function worldPoint(x,y) {
        const r = world.getBoundingClientRect();
        return {x:(x-r.left)/view.scale, y:(y-r.top)/view.scale};
    }

    const properties = page.querySelector('.wf-properties');
    const counter = page.querySelector('.wf-statusbar span:last-child');

    const types = [
        ['trigger', 'Manual Trigger', '#22c55e', '\u25B6'],
        ['agent', 'AI Agent', '#a78bfa', '\u2726'],
        ['search', 'Web Search', '#60a5fa', '\u2315'],
        ['mcp', 'MCP Tool', '#f59e0b', '\u2699'],
        ['condition', 'Condition', '#eab308', '\u25C7'],
        ['pdf', 'Generate Document', '#f87171', '\u25A4'],
        ['email', 'Send Email', '#ec4899', '\u2709'],
        ['telegram', 'Send Telegram', '#38bdf8', '\u27A4'],
        ['end', 'End Workflow', '#94a3b8', '\u25A0'],
        ['merge', 'Merge', '#a78bfa', '\u2442'],
        ['switch', 'Switch', '#22c55e', '\u21C4'],
        ['filter', 'Filter', '#60a5fa', '\u25BD'],
        ['edit_fields', 'Edit Fields', '#f59e0b', '\u270E'],
        ['json_parser', 'JSON Parser', '#38bdf8', '{}'],
        ['sort', 'Sort', '#ec4899', '\u2195'],
        ['human_approval', 'Human Approval', '#f59e0b', '\u2713'],
        ['resume_upload', 'Resume Upload', '#38bdf8', '\u25A4'],
        ['resume_analyzer', 'Resume Analyzer', '#8b5cf6', '\u2726'],
        ['linkedin_profile_analyzer', 'LinkedIn Profile Analyzer', '#0a66c2', '\u25C9'],
        ['job_preferences', 'Job Preferences', '#64748b', '\u2699'],
        ['job_search', 'Job Search', '#60a5fa', '\u2315'],
        ['job_matching', 'Job Matching', '#22c55e', '\u2713'],
        ['job_verification', 'Job Verification', '#14b8a6', '\u2713'],
        ['job_recommendations', 'Job Recommendations', '#a78bfa', '\u2605'],
        ['application_preparation', 'Application Preparation', '#f59e0b', '\u270E'],
        ['cover_letter_generator', 'Cover Letter Generator', '#ec4899', '\u2709'],
        ['job_application', 'Job Application (Assisted)', '#f97316', '\u2197'],
        ['application_tracker', 'Application Tracker', '#94a3b8', '\u25A3']
    ];


    // VISUAL_WORKFLOW_CONNECTIONS_V1
    const nodes = [];
    let lastRun = null;
    let lastRunDefinition = null;
    let canvasExecution = null;
    let executionChip = null;
    const edges = [];
    let pendingConnection = null;

    const svgNS = 'http://www.w3.org/2000/svg';
    const edgeLayer = document.createElementNS(svgNS, 'svg');

    edgeLayer.classList.add('wf-edge-layer');
    world.prepend(edgeLayer);

    function reaches(start, target, visited = new Set()) {
        if (start === target) return true;
        if (visited.has(start)) return false;

        visited.add(start);

        return edges
            .filter(e => e.source_node === start)
            .some(e => reaches(e.target_node, target, visited));
    }

    function startConnection(id, condition = '') {
        pendingConnection = {
            source_node: id,
            condition_value: condition
        };

        // WORKFLOW_CONNECTION_EVENT_FIX_V2
        canvas.querySelectorAll('.wf-flow-node').forEach(el => {
            el.classList.toggle(
                'wf-connecting',
                el.dataset.nodeId === id
            );
        });

        toast('Select the input port of another node.');
    }

    function connectNode(target) {
        if (!pendingConnection) {
            toast('Select an output port first.');
            return;
        }

        const source = pendingConnection.source_node;
        const condition = pendingConnection.condition_value;

        if (source === target || reaches(target, source)) {
            toast('Circular connections are not allowed.');
            return;
        }

        if (edges.some(e =>
            e.source_node === source &&
            e.target_node === target &&
            e.condition_value === condition
        )) {
            toast('Connection already exists.');
            return;
        }

        if (edges.length >= 100) {
            toast('Maximum 100 connections.');
            return;
        }

        edges.push({
            id: crypto.randomUUID(),
            source_node: source,
            target_node: target,
            condition_value: condition
        });

        pendingConnection = null;
        render();
        renderProperties();
        updateStorageStatus();
    }


    // WORKFLOW_SMOOTH_CONNECTION_V3
    let connectionDrag = null;

    const previewLayer = document.createElementNS(svgNS, 'svg');
    previewLayer.classList.add('wf-preview-layer');
    world.append(previewLayer);

    const previewPath = document.createElementNS(svgNS, 'path');
    previewPath.setAttribute('fill', 'none');
    previewPath.setAttribute('stroke-width', '2.5');
    previewPath.setAttribute('stroke-linecap', 'round');
    previewLayer.append(previewPath);

    function clearConnectionDrag() {
        connectionDrag = null;
        previewPath.removeAttribute('d');

        canvas.querySelectorAll('.wf-port-target').forEach(port => {
            port.classList.remove('wf-port-target');
        });
    }

    function updateConnectionPreview(event) {
        if (!connectionDrag) return;

        const source = connectionDrag.port.getBoundingClientRect();
        const {x:x1,y:y1} = worldPoint(source.left+source.width/2,source.top+source.height/2);
        const {x:x2,y:y2} = worldPoint(event.clientX,event.clientY);

        const bend = Math.max(35, Math.abs(y2 - y1) / 2);

        previewPath.setAttribute(
            'd',
            `M ${x1} ${y1} C ${x1} ${y1 + bend},
             ${x2} ${y2 - bend}, ${x2} ${y2}`
        );

        const target = document.elementFromPoint(
            event.clientX, event.clientY
        )?.closest('.wf-port-input');

        canvas.querySelectorAll('.wf-port-input').forEach(port => {
            const id = port.closest('.wf-flow-node')?.dataset.nodeId;

            port.classList.toggle(
                'wf-port-target',
                port === target &&
                id !== connectionDrag.source &&
                !reaches(id, connectionDrag.source)
            );
        });
    }

    document.addEventListener('pointermove', event => {
        if (!connectionDrag) return;
        updateConnectionPreview(event);
    });

    document.addEventListener('pointerup', event => {
        if (!connectionDrag) return;

        const drag = connectionDrag;

        const target = document.elementFromPoint(
            event.clientX, event.clientY
        )?.closest('.wf-port-input');

        const targetId = target?.closest(
            '.wf-flow-node'
        )?.dataset.nodeId;

        const moved = Math.hypot(
            event.clientX - drag.x,
            event.clientY - drag.y
        ) > 5;

        clearConnectionDrag();

        if (targetId && targetId !== drag.source) {
            pendingConnection = {
                source_node: drag.source,
                condition_value: drag.condition
            };

            connectNode(targetId);
        } else if (!moved) {
            startConnection(drag.source, drag.condition);
        } else {
            pendingConnection = null;
            render();
        }
    });

    document.addEventListener('pointercancel', () => {
        if (!connectionDrag) return;
        clearConnectionDrag();
        pendingConnection = null;
        render();
    });

    document.addEventListener('keydown', event => {
        if (event.key === 'Escape') clearConnectionDrag();
    });

    document.getElementById('logout').addEventListener(
        'click', clearConnectionDrag
    );


    function makePort(label, className, action) {
        const button = document.createElement('button');

        button.type = 'button';
        button.className = 'wf-port ' + className;
        button.title = label;
        button.setAttribute('aria-label', label);

        button.addEventListener('pointerdown', event => {
            event.preventDefault();
            event.stopPropagation();

            if (event.button !== 0) return;

            if (button.classList.contains('wf-port-output')) {
                const source = button.closest(
                    '.wf-flow-node'
                ).dataset.nodeId;

                const condition = button.dataset.branch ?? (
                    button.classList.contains('wf-port-true') ? 'true' :
                    button.classList.contains('wf-port-false') ? 'false' : '');

                connectionDrag = {
                    port: button,
                    source,
                    condition,
                    x: event.clientX,
                    y: event.clientY
                };

                previewPath.setAttribute(
                    'stroke',
                    condition === 'true' ? '#22c55e' :
                    condition === 'false' ? '#ef4444' : '#a78bfa'
                );

                updateConnectionPreview(event);
            }
        });

        button.addEventListener('pointerup', event => {
            if (connectionDrag) return;

            event.preventDefault();
            event.stopPropagation();

            if (button.classList.contains('wf-port-input')) {
                action();
            }
        });

        button.addEventListener('click', event => {
            event.preventDefault();
            event.stopPropagation();

            if (event.detail === 0) action();
        });

        return button;
    }

    function switchBranches(node) {
        const rules = Array.isArray(node.config.rules) ? node.config.rules.slice(0, 10) : [];
        return [...rules.map((_, i) => 'case_' + i), 'default'];
    }

    function outputX(node, branch) {
        if (node.node_type === 'switch') {
            const branches = switchBranches(node);
            const index = branches.indexOf(branch);
            return index < 0 ? 90 : 180 * (index + 1) / (branches.length + 1);
        }
        return branch === 'true' ? 45 : branch === 'false' ? 135 : 90;
    }

    // NEXUS_WORKFLOW_USABILITY_V2
    const edgeCutLayer = document.createElement('div');
    edgeCutLayer.className='wf-edge-cut-layer';
    world.append(edgeCutLayer);
    const executionLabels={queued:'Queued',pending:'Pending',running:'Running',completed:'Completed',failed:'Failed',skipped:'Skipped',waiting_approval:'Waiting approval',cancelled:'Cancelled',interrupted:'Interrupted',not_executed:'Not executed'};
    const executionColors={queued:'#eab308',pending:'#94a3b8',running:'#38bdf8',completed:'#22c55e',failed:'#ef4444',skipped:'#94a3b8',waiting_approval:'#f59e0b',cancelled:'#94a3b8',interrupted:'#f97316',not_executed:'#94a3b8'};
    function canvasStatusMap() {
        if(!canvasExecution || canvasExecution.definition_matches!==true || hasChanges())return new Map();
        const active=['queued','running','waiting_approval'].includes(canvasExecution.run.status);
        return new Map(nodes.map(n=>{
            const recorded=canvasExecution.steps.find(s=>s.node_id===n.id)?.status;
            return [n.id,recorded==='pending'&&!active?'not_executed':recorded|| (active?'pending':'not_executed')];
        }));
    }
    function paintExecution() {
        const statuses=canvasStatusMap();
        for (const el of canvas.querySelectorAll('.wf-flow-node')) {
            el.removeAttribute('data-execution-status');
            el.setAttribute('aria-label',nodes.find(n=>n.id===el.dataset.nodeId)?.label||'Workflow node');
            el.querySelector('.wf-node-state')?.remove();
            el.classList.remove('wf-run-completed','wf-run-failed','wf-run-skipped','wf-run-waiting',...['running','completed','failed','skipped','waiting_approval','cancelled'].map(v=>'wf-monitor-'+v));
            const status=statuses.get(el.dataset.nodeId);
            if(status && executionLabels[status]){
                el.dataset.executionStatus=status;
                const symbols={completed:'\u2713',running:'\u25D4',failed:'!',waiting_approval:'\u23F3',cancelled:'\u00D7',skipped:'\u2013',interrupted:'!',pending:'\u2022',queued:'\u2022',not_executed:'\u2013'};
                const badge=element('span',symbols[status]||'\u2022','wf-node-state');
                badge.title=executionLabels[status];
                badge.setAttribute('aria-label',executionLabels[status]);
                el.setAttribute('aria-label', (nodes.find(n=>n.id===el.dataset.nodeId)?.label||'Node')+' - '+executionLabels[status]);
                badge.style.setProperty('--wf-state-color',executionColors[status]);
                el.append(badge);
            }
        }
        if(executionChip){
            const status=canvasExecution?.run?.status;
            executionChip.hidden=!status;
            executionChip.dataset.status=status||'';
            executionChip.textContent=status?(executionLabels[status]||status)+(canvasExecution.definition_matches===false||hasChanges()?' (saved version)':'')+(Number.isFinite(canvasExecution.processed)?' | '+canvasExecution.processed+'/'+canvasExecution.total:''):'';
            executionChip.style.setProperty('--wf-state-color',executionColors[status]||'#94a3b8');
        }
        renderEdges();
    }
    function renderEdges() {
        edgeLayer.replaceChildren();
        edgeCutLayer.replaceChildren();
        const states=canvasStatusMap();

        const defs = document.createElementNS(svgNS, 'defs');

        const colors = {
            normal: '#94a3b8',
            true: '#22c55e',
            false: '#ef4444'
        };

        for (const [key, color] of Object.entries(colors)) {
            const marker = document.createElementNS(svgNS, 'marker');

            marker.setAttribute('id', 'wf-arrow-' + key);
            marker.setAttribute('markerWidth', '7');
            marker.setAttribute('markerHeight', '7');
            marker.setAttribute('refX', '6');
            marker.setAttribute('refY', '3');
            marker.setAttribute('orient', 'auto');

            const arrow = document.createElementNS(svgNS, 'path');
            arrow.setAttribute('d', 'M0 0 L6 3 L0 6 Z');
            arrow.setAttribute('fill', color);

            marker.append(arrow);
            defs.append(marker);
        }

        edgeLayer.append(defs);

        for (const edge of edges) {
            const source = nodes.find(n => n.id === edge.source_node);
            const target = nodes.find(n => n.id === edge.target_node);

            if (!source || !target) continue;

            const condition = edge.condition_value || 'normal';

            const x1 = source.position_x + outputX(source, condition);

            const y1 = source.position_y + 72;
            const x2 = target.position_x + 90;
            const y2 = target.position_y;

            const bend = Math.max(35, Math.abs(y2 - y1) / 2);

            const path = document.createElementNS(svgNS, 'path');

            path.setAttribute(
                'd',
                `M ${x1} ${y1} C ${x1} ${y1 + bend},
                 ${x2} ${y2 - bend}, ${x2} ${y2}`
            );

            path.setAttribute('stroke', colors[condition] || '#a78bfa');
            path.setAttribute('stroke-width', '2');
            path.setAttribute('fill', 'none');
            path.setAttribute(
                'marker-end',
                'url(#wf-arrow-' + (colors[condition] ? condition : 'normal') + ')'
            );

            // Highlight unambiguous target execution state; do not guess a merge's chosen inputs.
            const status=states.get(target.id);
            if (status && states.get(source.id)==='completed' && edges.filter(e=>e.target_node===target.id).length===1) {
                path.style.stroke=executionColors[status]||'#94a3b8';
                path.dataset.executionStatus=status;
            }
            edgeLayer.append(path);
            const cut=element('button','\u00D7','wf-edge-cut');
            cut.type='button';
            cut.title='Remove connection: '+source.label+' to '+target.label;
            cut.setAttribute('aria-label',cut.title);
            cut.style.left=((x1+x2)/2)+'px';
            cut.style.top=((y1+y2)/2)+'px';
            cut.addEventListener('pointerdown',e=>e.stopPropagation());
            cut.addEventListener('click',e=>{
                e.preventDefault();e.stopPropagation();
                if(storageBusy)return;
                if(!confirm('Remove this connection only? You can undo this change.'))return;
                const i=edges.indexOf(edge);if(i<0)return;
                edges.splice(i,1);pendingConnection=null;
                render();renderProperties();updateStorageStatus();
            });
            edgeCutLayer.append(cut);
        }
        redrawMap();
    }

    new ResizeObserver(renderEdges).observe(canvas);

    document.addEventListener('keydown', event => {
        if (event.key === 'Escape' && pendingConnection) {
            pendingConnection = null;
            render();
        }
    });

    let selected = null;
    // NEXUS_EDIT_HISTORY_V1
    const multiSelected = new Set();
    let editHistory = [], historyIndex = -1, historyReady = false;
    let historyRestoring = false, nodeClipboard = null, editGroup = null;
    let undoButton, redoButton, copyButton, pasteButton, nodeDuplicateButton, bulkDeleteButton;


    const empty = canvas.querySelector('.wf-empty');
    empty.querySelector('small').textContent =
        'Drag a node here or click a node in the library.';

    function element(tag, text, className) {
        const el = document.createElement(tag);
        if (text) el.textContent = text;
        if (className) el.className = className;
        return el;
    }

    function bounds(x, y) {
        return {
            x: Math.max(-99000, Math.min(x, 99000)),
            y: Math.max(-99000, Math.min(y, 99000))
        };
    }

    function updateCounter() {
        counter.textContent =
            `${nodes.length} nodes | ${edges.length} connections`;

        empty.hidden = nodes.length > 0;
    }

    function addNode(type, x, y) {
        if (nodes.length >= 50) {
            toast('Maximum 50 nodes per workflow.');
            return;
        }

        const definition = types.find(t => t[0] === type);
        if (!definition) return;

        const pos = bounds(x, y);

        const node = {
            id: crypto.randomUUID(),
            node_type: type,
            label: definition[1],
            config: {},
            position_x: pos.x,
            position_y: pos.y
        };

        nodes.push(node);
        render();
        selectNode(node.id);
    }

    function selectNode(id, additive = false) {
        if (id) page.dispatchEvent(new Event('nexus-open-properties'));
        if (!additive || !id) multiSelected.clear();
        if (id) {
            if (additive && multiSelected.has(id)) multiSelected.delete(id);
            else multiSelected.add(id);
        }
        selected = multiSelected.has(id) ? id : [...multiSelected].at(-1) || null;

        canvas.querySelectorAll('.wf-flow-node').forEach(el => {
            el.classList.toggle(
                'wf-selected',
                multiSelected.has(el.dataset.nodeId)
            );
        });

        renderProperties();
        updateEditButtons();
    }


    // VISUAL_WORKFLOW_NODE_CONFIG_V1

    let capabilities = null;
    let capabilityRequest = 0;

    async function loadCapabilities() {
        const requestId = ++capabilityRequest;

        try {
            const data = await api(
                '/api/visual-workflows/capabilities'
            );

            if (requestId !== capabilityRequest) return;

            capabilities = data;
            renderProperties();
        } catch (error) {
            if (requestId === capabilityRequest) {
                toast('Unable to load workflow capabilities.');
            }
        }
    }

    document.getElementById('workflow-builder-tab')
        .addEventListener('click', () => {
            if (!capabilities) loadCapabilities();
        });

    function renderNodeConfig(node, target = properties) {
        const config = node.config;

        const panel = element('div', '', 'wf-config-panel');

        panel.append(element('h4', 'Configuration'));

        function field(label, key, options = {}) {
            const wrapper = element('label', label);
            const input = element(
                options.multiline ? 'textarea' : 'input'
            );

            if (!options.multiline) {
                input.type = options.type || 'text';
            }

            if (options.multiline) input.rows = 4;

            input.maxLength = options.maxLength || 4000;
            input.placeholder = options.placeholder || '';
            input.value = config[key] ?? options.defaultValue ?? '';

            input.addEventListener('input', () => {
                config[key] = input.value;
            });

            wrapper.append(input);
            panel.append(wrapper);

            return input;
        }

        function deliveryModeField() {
            const wrapper=element('label','Delivery mode');
            const select=element('select');
            for (const [id,name] of [['approval','Ask before sending'],['automatic','Automatic - no manual approval']]) {
                const option=element('option',name);option.value=id;select.append(option);
            }
            select.value=config.delivery_mode==='automatic'?'automatic':'approval';
            select.addEventListener('change',()=>{
                if (select.value==='automatic' && !confirm('Allow this saved workflow to send messages without asking each time? Add a Human Approval node wherever you want a review.')) {
                    select.value=config.delivery_mode==='automatic'?'automatic':'approval';return;
                }
                config.delivery_mode=select.value;
            });
            wrapper.append(select);panel.append(wrapper);
        }
        function dropdown(label, key, values) {
            const wrapper = element('label', label);
            const input = element('select');

            for (const value of values) {
                const option = element('option', value.name);
                option.value = value.id;
                input.append(option);
            }

            if (!values.length) {
                const option = element('option', 'Not available');
                option.value = '';
                input.append(option);
                input.disabled = true;
            }

            if (values.length && !values.some(
                v => v.id === config[key]
            )) {
                config[key] = values[0].id;
            }

            input.value = config[key] || '';

            input.addEventListener('change', () => {
                config[key] = input.value;
            });

            wrapper.append(input);
            panel.append(wrapper);

            return input;
        }

        function credentialSelect(provider,key='credential_id') {
            const wrapper=element('label',provider+' credential');
            const select=element('select');
            const current=config[key]||'';
            const opts=[{id:'',name:'Server default'},...savedCredentials.filter(c=>c.provider===provider)];
            if(current&&!opts.some(c=>c.id===current)) opts.push({id:current,name:'Saved reference (unavailable)'});
            for(const c of opts){const opt=element('option',c.name);opt.value=c.id;select.append(opt);}
            select.value=current;
            select.addEventListener('change',()=>{config[key]=select.value;});
            wrapper.append(select);panel.append(wrapper);
        }

        function jsonField(label, key, fallback, check) {
            const wrapper = element('label', label);
            const input = element('textarea');
            input.rows = 5;
            input.maxLength = 8000;
            input.value = JSON.stringify(config[key] ?? fallback, null, 2);
            input.addEventListener('input', () => {
                try {
                    const parsed = JSON.parse(input.value);
                    if (!check(parsed)) throw Error('Invalid configuration');
                    config[key] = parsed;
                    input.setCustomValidity('');
                } catch {
                    input.setCustomValidity('Enter valid JSON with the required structure.');
                }
            });
            if (target === properties && key === 'rules') {
                input.addEventListener('change', () => {
                    if (input.validity.valid) render();
                });
            }
            wrapper.append(input);
            panel.append(wrapper);
            return input;
        }

        function note(text) {
            panel.append(element('p', text, 'hint'));
        }

        function model() {
            dropdown(
                'AI Model',
                'model',
                capabilities?.models || []
            );

            note('Auto mode uses configured fallback models. AI input is sent to the configured provider.');
        }

        switch (node.node_type) {

            case 'trigger':
                // NEXUS_DAILY_SCHEDULE_V1
                const triggerMode = dropdown('Trigger type','trigger_mode',[
                    {id:'manual',name:'Manual Trigger'},
                    {id:'schedule',name:'Schedule Trigger'},
                    {id:'interval',name:'Interval Trigger'},
                    {id:'daily',name:'Daily Trigger'},
                    {id:'webhook',name:'Webhook Trigger'}
                ]);
                const dateInput = field('Schedule date and time (DD/MM/YYYY HH:mm)','run_at',{
                    placeholder:'09/12/2026 09:00',maxLength:16
                });
                const savedDate = /^([0-9]{4})-([0-9]{2})-([0-9]{2})T([0-9]{2}:[0-9]{2})$/.exec(config.run_at || '');
                if (savedDate) dateInput.value = `${savedDate[3]}/${savedDate[2]}/${savedDate[1]} ${savedDate[4]}`;
                const parseDate = () => {
                    const raw = dateInput.value.trim();
                    const m = /^([0-9]{2})\/([0-9]{2})\/([0-9]{4}) ([0-9]{2}):([0-9]{2})$/.exec(raw);
                    let valid = false;
                    if (m) {
                        const d = new Date(`${m[3]}-${m[2]}-${m[1]}T${m[4]}:${m[5]}:00Z`);
                        valid = !Number.isNaN(d.getTime()) && d.toISOString().slice(0,16) === `${m[3]}-${m[2]}-${m[1]}T${m[4]}:${m[5]}`;
                    }
                    dateInput.setCustomValidity(triggerMode.value === 'schedule' && !valid ? 'Use a valid DD/MM/YYYY HH:mm date (24-hour time).' : '');
                    if (valid) config.run_at = `${m[3]}-${m[2]}-${m[1]}T${m[4]}:${m[5]}`;
                    else if (triggerMode.value === 'schedule') config.run_at = raw;
                };
                dateInput.addEventListener('input',parseDate);
                const zoneInput = field('Timezone','timezone',{defaultValue:'Asia/Kolkata',placeholder:'Asia/Kolkata'});
                const intervalInput = field('Interval minutes','minutes',{type:'number',placeholder:'15 to 10080'});
                const dailyInput = field('Daily time (24-hour)','daily_time',{type:'time',defaultValue:'09:00'});
                const syncTrigger = () => {
                    const mode = triggerMode.value;
                    dateInput.parentElement.hidden = mode !== 'schedule';
                    zoneInput.parentElement.hidden = !['schedule','daily'].includes(mode);
                    intervalInput.parentElement.hidden = mode !== 'interval';
                    dailyInput.parentElement.hidden = mode !== 'daily';
                    parseDate();
                };
                triggerMode.addEventListener('change',syncTrigger);
                syncTrigger();
                note('Save, then activate using Schedule or Webhook controls. Webhook uses incoming JSON as trigger input. Saving changes disables automatic triggers.');
                field('Workflow input', 'input', {
                    multiline: true,
                    placeholder: 'Enter the initial workflow input'
                });
                break;

            case 'agent':
                credentialSelect('gemini');
                credentialSelect('tavily','tavily_credential_id');
                dropdown(
                    'Select Agent',
                    'agent',
                    capabilities?.agents || []
                );

                model();

                field('Prompt', 'prompt', {
                    multiline: true,
                    placeholder: 'Describe the agent task; use {{ input.topic }}',
                    maxLength: 8000
                });

                dropdown('Input source', 'input_source', [
                    {id: 'previous', name: 'Previous node output'},
                    {id: 'trigger', name: 'Workflow input'},
                    {id: 'none', name: 'Prompt only'}
                ]);
                note('Research with connected context uses that evidence. Prompt only can perform its own web search. Individual tests use the saved trigger input in Workflow input mode.');
                break;

            case 'search':
                credentialSelect('tavily');
                field('Search query', 'query', {
                    multiline: true,
                    placeholder: 'Search for {{ input.topic }}',
                    maxLength: 400
                });

                dropdown('Maximum results', 'limit', [
                    {id: '3', name: '3 results'},
                    {id: '5', name: '5 results'},
                    {id: '10', name: '10 results'}
                ]);
                break;

            case 'mcp': {
                const tools = capabilities?.tools || [];

                // MCP_DYNAMIC_INPUT_V1

                if (!config.input_source) {
                    config.input_source = 'previous';
                }

                const sourceSelect = dropdown(
                    'Input Source',
                    'input_source',
                    [
                        {
                            id: 'previous',
                            name: 'Previous node output'
                        },
                        {
                            id: 'manual',
                            name: 'Manual arguments'
                        },
                        {
                            id: 'mapping',
                            name: 'Dynamic mapping'
                        }
                    ]
                );


                sourceSelect.dataset.nexusSource = 'true';
                const toolSelect = dropdown(
                    'MCP Tool',
                    'tool',
                    tools.map(t => ({
                        id: t.id,
                        name: t.id.replaceAll('_', ' ')
                    }))
                );

                toolSelect.dataset.nexusTool = 'true';
                const wrapper = element('label', 'Arguments (JSON)');
                wrapper.classList.add('nexus-arguments-json');
                const input = element('textarea');

                input.rows = 5;
                input.dataset.nexusArguments = 'true';
                input.maxLength = 4000;

                input.value = JSON.stringify(
                    config.arguments || {}, null, 2
                );

                input.addEventListener('input', () => {
                    try {
                        const parsed = JSON.parse(input.value);

                        if (!parsed || typeof parsed !== 'object' ||
                            Array.isArray(parsed)) {
                            throw Error('Object required');
                        }

                        config.arguments = parsed;
                        input.setCustomValidity('');
                    } catch {
                        input.setCustomValidity('Enter a valid JSON object');
                    }
                });

                function updateTool() {
                    const tool = tools.find(
                        t => t.id === toolSelect.value
                    );

                    config.arguments = Object.fromEntries(
                        (tool?.arguments || []).map(key => [
                            key,
                            key === 'a' || key === 'b' ? 0 :
                            key === 'operation' ? 'add' : ''
                        ])
                    );

                    input.value = JSON.stringify(
                        config.arguments, null, 2
                    );
                    input.setCustomValidity('');
                }

                toolSelect.addEventListener('change', updateTool);

                if (!config.arguments && tools.length) {
                    updateTool();
                }


                // DYNAMIC_MAPPING_UI_V1
                const mappingHint = element(
                    'p',
                    'Use {{ input.field }} to map connected input values.',
                    'hint'
                );

                panel.append(mappingHint);

                function updateInputSource() {
                    wrapper.hidden =
                        sourceSelect.value === 'previous';

                    input.disabled = wrapper.hidden;

                    mappingHint.hidden =
                        sourceSelect.value !== 'mapping';

                }

                sourceSelect.addEventListener(
                    'change', updateInputSource
                );

                wrapper.append(input);
                panel.append(wrapper);

                updateInputSource();

                note('Previous node output must contain valid JSON arguments.');
                note('Only approved read-only tools are available.');
                break;
            }

            case 'merge':
                note('Append active inputs in stable source ID order. Connect at least two sources. Inactive branches are ignored.');
                note('Run the complete workflow to test Merge.');
                break;

            case 'switch':
                jsonField('Rules (JSON array)', 'rules', [], value => Array.isArray(value) && value.length <= 10 && value.every(rule => rule && typeof rule === 'object' && !Array.isArray(rule) && typeof (rule.field ?? '') === 'string' && ['equals','not_equals','contains','greater_than','less_than','is_empty'].includes(rule.operator ?? 'equals')));
                note('Example: [{"field":"score","operator":"greater_than","value":"90"}]. First matching rule wins. Connect all rule ports and Default. After changing rules, check existing connections.');
                break;

            case 'edit_fields':
                jsonField('Fields to add or update (JSON)', 'fields', {}, value => value && typeof value === 'object' && !Array.isArray(value));
                jsonField('Fields to remove (JSON array)', 'remove_fields', [], value => Array.isArray(value) && value.every(v => typeof v === 'string'));
                note('Use {{ input.field }} for a dynamic value.');
                break;

            case 'json_parser':
                note('Parse connected JSON text into structured data.');
                break;

            case 'sort':
                field('Sort field', 'field', {placeholder: 'score'});
                dropdown('Direction', 'direction', [{id:'asc',name:'Ascending'},{id:'desc',name:'Descending'}]);
                break;

            case 'filter':
            case 'condition':
                field('Output field', 'field', {
                    placeholder: 'answer'
                });

                dropdown('Operator', 'operator', [
                    {id: 'equals', name: 'Equals'},
                    {id: 'not_equals', name: 'Not equals'},
                    {id: 'contains', name: 'Contains'},
                    {id: 'greater_than', name: 'Greater than'},
                    {id: 'less_than', name: 'Less than'},
                    {id: 'is_empty', name: 'Is empty'}
                ]);

                field('Comparison value', 'value');
                note(node.node_type === 'filter' ? 'Keep only matching input items.' : 'Green output = True. Red output = False.');
                break;

            case 'pdf':
                dropdown('Document format', 'format', [
                    {id: 'pdf', name: 'PDF document'},
                    {id: 'csv', name: 'CSV spreadsheet'},
                    {id: 'xlsx', name: 'Excel workbook'}
                ]);
                field('Report title', 'title', {
                    placeholder: 'Agentic Nexus Report or {{ input.title }}',
                    maxLength: 120
                });

                dropdown('Content source', 'content_source', [
                    {id: 'previous', name: 'Previous node output'},
                    {id: 'all', name: 'All previous outputs'}
                ]);
                note('Save and run the full workflow to generate a downloadable file.');
                break;

            case 'human_approval':
                field('Approval instructions','message',{multiline:true,maxLength:1000,placeholder:'Review this step before continuing.'});
                note('Pauses the run for Approve or Reject. Approval passes the previous output unchanged; rejection stops the run.');
                break;
            case 'resume_upload':
                field('Saved resume ID (optional)', 'resume_id', {placeholder:'Use the latest reviewed resume'});
                note('Upload and review a PDF, DOCX, or TXT resume in Job Agent before running this workflow.');
                break;
            case 'resume_analyzer':
                field('Saved resume ID (optional)', 'resume_id', {placeholder:'Use the latest reviewed resume'});
                note('Reads only the current user’s encrypted resume. Workflow output excludes contact details and resume text.');
                break;
            case 'linkedin_profile_analyzer':
                field('Saved resume ID (optional)', 'resume_id', {placeholder:'Use the latest reviewed resume'});
                note('Uses only the LinkedIn URL and information you supplied. It does not scrape LinkedIn.');
                break;
            case 'job_preferences':
                note('Uses the current user’s saved Job Agent preferences.');
                break;
            case 'job_search':
                jsonField('Role queries (JSON array)', 'roles', [], value => Array.isArray(value) && value.length <= 5 && value.every(role => typeof role === 'string' && role.length <= 100));
                note('Searches current provider listings only. Configure Adzuna API credentials and Job Agent preferences.');
                break;
            case 'job_matching':
                note('Ranks connected discovered jobs using skills, stated experience, domain, qualifications, and preferences; protected traits are not used.');
                break;
            case 'job_verification':
                note('Reports provider-source verification time. It does not bypass employer access controls or crawl job pages.');
                break;
            case 'job_recommendations':
                note('Returns the highest ranked current-user job listings from the connected result or saved discovery history.');
                break;
            case 'application_preparation':
                field('Discovered job ID (optional)', 'job_id', {placeholder:'Use the first connected job result'});
                note('Creates an encrypted application draft. Add a Human Approval node before any assisted application step.');
                break;
            case 'cover_letter_generator':
                field('Application ID (optional)', 'application_id', {placeholder:'Use the connected application-preparation result'});
                note('Generates a factual draft from reviewed resume facts; review and edit before using it.');
                break;
            case 'job_application':
                field('Application ID (optional)', 'application_id', {placeholder:'Use the connected application-preparation result'});
                note('Assisted only: returns the original employer link. Place Human Approval before this node. It never submits.');
                break;
            case 'application_tracker':
                field('Application ID (optional)', 'application_id', {placeholder:'Use the connected application result'});
                note('Reads tracked status. External statuses are changed only by the user.');
                break;
            case 'email':
                field('Recipient', 'recipient', {
                    maxLength: 254,
                    placeholder: 'recipient@example.com'
                });

                field('Subject', 'subject', {
                    maxLength: 200
                });

                field('Message', 'message', {
                    multiline: true
                });

                dropdown('Attachment', 'attachment', [
                    {id: 'none', name: 'No attachment'},
                    {id: 'pdf', name: 'Generated PDF'}
                ]);

                deliveryModeField();
                note('Dynamic fields: {{ input.field }}. Automatic email requires fixed recipients. PDF must come from the connected document node.');
                break;

            case 'telegram':
                {
                    const sourceLabel=element('label','Message source');
                    const source=element('select');
                    for(const [id,label] of [['previous','Previous node output'],['custom','Custom message or mapping']]){
                        const option=element('option',label);option.value=id;source.append(option);
                    }
                    source.value=config.message==='{{ input }}'?'previous':'custom';
                    sourceLabel.append(source);panel.append(sourceLabel);
                    const message=field('Message','message',{multiline:true,placeholder:'Enter a message or select Previous node output'});
                    let custom=config.message==='{{ input }}'?'':(config.message||'');
                    message.addEventListener('input',()=>{custom=message.value;});
                    function syncMessage(){message.parentElement.hidden=source.value==='previous';message.disabled=source.value==='previous';}
                    source.addEventListener('change',()=>{
                        config.message=source.value==='previous'?'{{ input }}':custom;
                        message.value=config.message;syncMessage();
                    });syncMessage();
                }
                deliveryModeField();
                note('Text only. Uses your linked Telegram account. Enable automatic Telegram delivery in Settings for unattended sending.');
                break;

            case 'end':
                dropdown('Final output', 'output_source', [
                    {id: 'previous', name: 'Previous node output'},
                    {id: 'all', name: 'All workflow results'}
                ]);
                break;
        }

        target.append(panel);
    }


    // VISUAL_WORKFLOW_STORAGE_V1

    const workflowBase = '/api/visual-workflows';

    let workflowId = null;
    let savedSnapshot = null;
    let storageBusy = false;
    let storageEpoch = 0;

    const toolbar = page.querySelector('.wf-toolbar');
    const draftBadge = page.querySelector('.wf-draft');

    const workflowName = element('input');
    workflowName.type = 'text';
    workflowName.value = 'Untitled Workflow';
    workflowName.maxLength = 120;
    workflowName.className = 'wf-name-input';
    workflowName.placeholder = 'Workflow name';
    workflowName.setAttribute('aria-label', 'Workflow name');

    const workflowSelect = element('select');
    workflowSelect.className = 'wf-saved-select';
    workflowSelect.setAttribute('aria-label', 'My Workflows');

    const description = element('textarea');
    description.rows = 2;
    description.maxLength = 2000;
    description.placeholder = 'Workflow description (optional)';
    description.className = 'wf-description';
    description.setAttribute('aria-label', 'Workflow description');

    function makeButton(text, action, className = '') {
        const button = element('button', text, className);
        button.type = 'button';
        button.onclick = action;
        return button;
    }

    // NEXUS_COMPACT_SAVED_HEADER_V1
    const nameGroup = element('div', '', 'wf-name-group');
    const titleText = element('strong', '', 'wf-saved-title');
    let editingDetails = false;
    const editDetails = makeButton('Edit', () => {
        editingDetails = true;
        syncDetailsHeader();
        workflowName.focus();
    }, 'wf-edit-details');
    const doneDetails = makeButton('Done', () => {
        if (!workflowName.value.trim()) return toast('Enter a workflow name.');
        editingDetails = false;
        syncDetailsHeader();
    }, 'wf-edit-details');
    nameGroup.append(workflowName, titleText, editDetails, doneDetails);
    function syncDetailsHeader() {
        const editing = !workflowId || editingDetails;
        workflowName.hidden = !editing;
        description.hidden = !editing;
        titleText.hidden = editing;
        editDetails.hidden = editing;
        doneDetails.hidden = !workflowId || !editing;
        titleText.textContent = workflowName.value.trim() || 'Untitled Workflow';
        titleText.title = description.value;
    }

    function definition() {
        return {
            name: workflowName.value.trim(),
            description: description.value.trim(),
            nodes: nodes,
            edges: edges.map(e => ({
                source_node: e.source_node,
                target_node: e.target_node,
                condition_value: e.condition_value
            }))
        };
    }

    function snapshot() {
        return JSON.stringify(definition());
    }

    function editSnapshot() {
        return JSON.stringify({name:workflowName.value, description:description.value, nodes, edges});
    }
    function updateEditButtons() {
        if (!undoButton) return;
        undoButton.disabled = historyIndex <= 0;
        redoButton.disabled = historyIndex >= editHistory.length - 1;
        const hasSelection = nodes.some(n => multiSelected.has(n.id));
        copyButton.disabled = nodeDuplicateButton.disabled = bulkDeleteButton.disabled = !hasSelection;
        pasteButton.disabled = !nodeClipboard;
    }
    function resetEditHistory() {
        multiSelected.clear(); nodeClipboard = null; editGroup = null;
        editHistory = [editSnapshot()]; historyIndex = 0;
        updateEditButtons();
    }
    function recordEdit(event) {
        if (!historyReady || historyRestoring) return;
        const current = editSnapshot();
        const group = event?.type === 'input' ? event.target : null;
        if (current !== editHistory[historyIndex]) {
            editHistory.splice(historyIndex + 1);
            if (group && editGroup === group && historyIndex > 0) {
                editHistory[historyIndex] = current;
            } else {
                editHistory.push(current);
                if (editHistory.length > 51) editHistory.shift();
                historyIndex = editHistory.length - 1;
            }
        }
        editGroup = group;
        updateEditButtons();
    }
    function moveHistory(delta) {
        if (storageBusy || page.hidden || document.querySelector('.nexus-node-editor[open]')) return;
        recordEdit();
        const index = historyIndex + delta;
        if (index < 0 || index >= editHistory.length) return;
        historyRestoring = true;
        try {
            const state = JSON.parse(editHistory[index]);
            historyIndex = index;
            workflowName.value = state.name; description.value = state.description;
            nodes.splice(0,nodes.length,...state.nodes);
            edges.splice(0,edges.length,...state.edges);
            selected = null; multiSelected.clear(); pendingConnection = null;
            clearConnectionDrag();
            render(); renderProperties(); updateStorageStatus();
        } finally {historyRestoring = false; editGroup = null; updateEditButtons();}
    }
    function copyNodes() {
        const chosen = nodes.filter(n=>multiSelected.has(n.id));
        if (!chosen.length) return;
        nodeClipboard = structuredClone({nodes:chosen,edges:edges.filter(e=>multiSelected.has(e.source_node)&&multiSelected.has(e.target_node))});
        updateEditButtons(); toast('Copied '+chosen.length+' node(s).');
    }
    function pasteNodes() {
        if (!nodeClipboard || storageBusy) return;
        if (nodes.length+nodeClipboard.nodes.length>50 || edges.length+nodeClipboard.edges.length>100) return toast('Workflow node or connection limit reached.');
        const ids = new Map();
        const copies = structuredClone(nodeClipboard.nodes);
        for (const n of copies) {
            const id = crypto.randomUUID(); ids.set(n.id,id); n.id=id;
            const p=bounds(n.position_x+35,n.position_y+35); n.position_x=p.x;n.position_y=p.y;
        }
        const links=nodeClipboard.edges.map(e=>({id:crypto.randomUUID(),source_node:ids.get(e.source_node),target_node:ids.get(e.target_node),condition_value:e.condition_value||''}));
        nodes.push(...copies); edges.push(...links);
        multiSelected.clear(); copies.forEach(n=>multiSelected.add(n.id));
        selected=copies.at(-1).id; pendingConnection=null;clearConnectionDrag();
        render(); renderProperties(); updateStorageStatus();
        toast('Pasted '+copies.length+' node(s).');
    }
    function deleteSelectedNodes() {
        if (!multiSelected.size || storageBusy) return;
        if (!confirm('Delete '+multiSelected.size+' selected node(s) and their connections?')) return;
        for(let i=nodes.length-1;i>=0;i--) if(multiSelected.has(nodes[i].id)) nodes.splice(i,1);
        for(let i=edges.length-1;i>=0;i--) if(multiSelected.has(edges[i].source_node)||multiSelected.has(edges[i].target_node)) edges.splice(i,1);
        selected=null;multiSelected.clear();pendingConnection=null;clearConnectionDrag();
        render();renderProperties();updateStorageStatus();
    }

    function hasChanges() {
        return snapshot() !== savedSnapshot;
    }

    function updateStorageStatus(event) {
        recordEdit(event);
        syncDetailsHeader();
        draftBadge.textContent = hasChanges()
            ? 'Unsaved changes'
            : workflowId ? 'Saved' : 'Draft';

        draftBadge.classList.toggle(
            'wf-unsaved', hasChanges()
        );
        if (canvasExecution && hasChanges()) {canvasExecution=null;paintExecution();}
    }

    function confirmDiscard() {
        return !hasChanges() ||
            confirm('Discard unsaved workflow changes?');
    }

    async function storageAction(action) {
        if (storageBusy) return;

        storageBusy = true;
        const epoch = storageEpoch;
        page.inert = true;

        const active = () => epoch === storageEpoch;

        try {
            await action(active);
        } catch (error) {
            if (active()) toast(error.message);
        } finally {
            if (active()) {
                storageBusy = false;
                page.inert = false;
                updateStorageStatus();
            }
        }
    }

    async function refreshWorkflows(active = () => true) {
        const data = await api(workflowBase);

        if (!active()) return;

        workflowSelect.replaceChildren();

        const first = element('option', 'My Workflows');
        first.value = '';
        workflowSelect.append(first);

        for (const workflow of data.workflows) {
            const option = element('option', workflow.name);
            option.value = workflow.id;
            workflowSelect.append(option);
        }

        workflowSelect.value = workflowId || '';
    }


    // WORKFLOW_RESTORE_V1
    function rememberWorkflow(id) {
        const url = new URL(window.location.href);

        if (id) {
            url.searchParams.set('workflow', id);
        } else {
            url.searchParams.delete('workflow');
        }

        window.history.replaceState(null, '', url);
    }

    function clearWorkflow() {
        editingDetails = false;
        clearRunResult();
        rememberWorkflow(null);

        workflowId = null;
        workflowName.value = 'Untitled Workflow';
        description.value = '';

        nodes.length = 0;
        edges.length = 0;

        selected = null;
        multiSelected.clear();
        pendingConnection = null;

        workflowSelect.value = '';

        render();
        renderProperties();

        savedSnapshot = snapshot();
        resetEditHistory();
        updateStorageStatus();
    }

    function applyWorkflow(data) {
        editingDetails = false;
        clearRunResult();
        workflowId = data.id;
        rememberWorkflow(workflowId);
        workflowName.value = data.name;
        description.value = data.description || '';

        resetView();
        nodes.splice(0, nodes.length, ...data.nodes);
        edges.splice(0, edges.length, ...data.edges);

        selected = null;
        multiSelected.clear();
        pendingConnection = null;

        render();
        renderProperties();

        savedSnapshot = snapshot();
        workflowSelect.value = workflowId;
        fitView();
        resetEditHistory();

        updateStorageStatus();
    }

    const newButton = makeButton('New', () => {
        if (!storageBusy && confirmDiscard()) {
            clearWorkflow();
        }
    });

    const saveButton = makeButton('Save Workflow', () => {
        storageAction(async active => {
            const data = definition();

            if (!data.name) {
                throw Error('Enter a workflow name.');
            }

            if (page.querySelector('.wf-config-panel :invalid')) {
                throw Error('Fix invalid node configuration first.');
            }

            if (!workflowId) {
                const result = await api(
                    workflowBase,
                    json('POST', data)
                );

                if (!active()) return;

                workflowId = result.id;
                rememberWorkflow(workflowId);
            } else {
                await api(
                    workflowBase + '/' + workflowId,
                    json('PUT', data)
                );

                if (!active()) return;
            }

            savedSnapshot = snapshot();
            editingDetails = false;
            updateStorageStatus();

            toast('Workflow saved successfully.');

            await refreshWorkflows(active);
        });
    }, 'primary');

    const openButton = makeButton('Open', () => {
        const id = workflowSelect.value;

        if (!id) {
            toast('Select a saved workflow.');
            return;
        }

        if (!confirmDiscard()) return;

        storageAction(async active => {
            const data = await api(workflowBase + '/' + id);
            if (active()) applyWorkflow(data);
        });
    });

    const duplicateButton = makeButton('Duplicate', () => {
        const id = workflowSelect.value || workflowId;

        if (!id) {
            toast('Select a saved workflow first.');
            return;
        }

        if (!confirmDiscard()) return;

        storageAction(async active => {
            const result = await api(
                workflowBase + '/' + id + '/duplicate',
                json('POST', {})
            );

            if (!active()) return;

            const data = await api(
                workflowBase + '/' + result.id
            );

            if (!active()) return;

            applyWorkflow(data);
            await refreshWorkflows(active);

            if (active()) toast('Workflow duplicated.');
        });
    });

    const deleteButton = makeButton('Delete', () => {
        const id = workflowSelect.value || workflowId;

        if (!id) {
            toast('Select a saved workflow first.');
            return;
        }

        if (!confirm(
            'Permanently delete the selected saved workflow and its execution history?'
        )) return;

        if (id === workflowId && !confirmDiscard()) return;

        storageAction(async active => {
            await api(
                workflowBase + '/' + id,
                {method: 'DELETE'}
            );

            if (!active()) return;

            if (id === workflowId) clearWorkflow();

            await refreshWorkflows(active);

            if (active()) toast('Workflow deleted.');
        });
    }, 'wf-danger');


    // WORKFLOW_AUTO_ARRANGE_V1

    function autoArrangeNodes(horizontal = false) {
        if (!nodes.length) {
            toast('Add nodes before arranging.');
            return;
        }

        const incoming = new Map();
        const outgoing = new Map();
        const levels = new Map();

        for (const node of nodes) {
            incoming.set(node.id, 0);
            outgoing.set(node.id, []);
            levels.set(node.id, 0);
        }

        for (const edge of edges) {
            if (!incoming.has(edge.source_node) ||
                !incoming.has(edge.target_node)) continue;

            incoming.set(
                edge.target_node,
                incoming.get(edge.target_node) + 1
            );

            outgoing.get(edge.source_node).push(edge);
        }

        const queue = nodes.filter(
            node => incoming.get(node.id) === 0
        );

        queue.sort((a, b) =>
            Number(b.node_type === 'trigger') -
            Number(a.node_type === 'trigger')
        );

        let processed = 0;

        while (queue.length) {
            const node = queue.shift();
            processed++;

            const links = outgoing.get(node.id);

            links.sort((a, b) =>
                Number(b.condition_value === 'true') -
                Number(a.condition_value === 'true')
            );

            for (const edge of links) {
                const target = edge.target_node;

                levels.set(
                    target,
                    Math.max(
                        levels.get(target),
                        levels.get(node.id) + 1
                    )
                );

                incoming.set(
                    target,
                    incoming.get(target) - 1
                );

                if (incoming.get(target) === 0) {
                    queue.push(nodes.find(n => n.id === target));
                }
            }
        }

        if (processed !== nodes.length) {
            toast('Circular workflow cannot be arranged.');
            return;
        }

        const groups = new Map();
        const disconnected = [];

        const linked = new Set(
            edges.flatMap(e => [
                e.source_node, e.target_node
            ])
        );

        for (const node of nodes) {
            if (!linked.has(node.id) &&
                node.node_type !== 'trigger') {
                disconnected.push(node);
                continue;
            }

            const level = levels.get(node.id);

            if (!groups.has(level)) groups.set(level, []);

            groups.get(level).push(node);
        }

        const nodeWidth = 180;
        const nodeHeight = 72;
        const gapX = 65;
        const gapY = 65;
        const padding = 35;

        const maxColumns = Math.max(
            1,
            ...Array.from(groups.values(), g => g.length)
        );

        const requiredWidth =
            maxColumns * nodeWidth +
            (maxColumns - 1) * gapX +
            padding * 2;

        const layoutWidth = Math.max(
            canvas.clientWidth,
            requiredWidth
        );

        let lastY = padding;

        for (const [level, group] of groups) {
            group.sort((a, b) => {
                const branch = node => {
                    const edge = edges.find(
                        e => e.target_node === node.id
                    );

                    return edge?.condition_value === 'true' ? -1 :
                           edge?.condition_value === 'false' ? 1 : 0;
                };

                return branch(a) - branch(b);
            });

            const rowWidth =
                group.length * nodeWidth +
                (group.length - 1) * gapX;

            const startX = (layoutWidth - rowWidth) / 2;

            group.forEach((node, index) => {
                node.position_x =
                    startX + index * (nodeWidth + gapX);

                node.position_y =
                    padding + level * (nodeHeight + gapY);

                lastY = Math.max(lastY, node.position_y);
            });
        }

        const columns = Math.max(
            1,
            Math.floor(
                (layoutWidth - padding) / (nodeWidth + gapX)
            )
        );

        disconnected.forEach((node, index) => {
            node.position_x =
                padding + (index % columns) * (nodeWidth + gapX);

            node.position_y =
                lastY + nodeHeight + gapY +
                Math.floor(index / columns) * (nodeHeight + gapY);
        });

        const requiredHeight = Math.max(
            480,
            ...nodes.map(n =>
                n.position_y + nodeHeight + padding
            )
        );

        if (horizontal === true) {
            for (const n of nodes) {
                const x = n.position_x, y = n.position_y;
                n.position_x = y * 1.8;
                n.position_y = x * 0.65;
            }
        }

        pendingConnection = null;

        if (typeof clearConnectionDrag === 'function') {
            clearConnectionDrag();
        }

        render();
        renderProperties();
        updateStorageStatus();

        fitView();
        toast('Workflow nodes arranged successfully.');
    }

    const arrangeButton = makeButton(
        '\u2637 Auto Arrange',
        () => autoArrangeNodes(false),
        'wf-arrange-button'
    );


    // VISUAL_WORKFLOW_RUN_UI_V1

    const runResult = element('div', '', 'wf-run-result');
    runResult.hidden = true;

    page.querySelector('.wf-editor').append(runResult);

    // NEXUS_LIVE_MONITOR_V1
    const monitorPanel = element('div', '', 'wf-run-result wf-monitor-panel');
    monitorPanel.hidden = true;
    page.querySelector('.wf-editor').append(monitorPanel);
    // Outside inert editor so Stop remains accessible during a manual run.
    const stopControl = element('div','','wf-stop-control');
    stopControl.hidden = true;
    document.body.append(stopControl);
    let stopBusy = false;
    new MutationObserver(() => { if (page.hidden) stopMonitor(true); }).observe(page,{attributes:true,attributeFilter:['hidden']});
    let monitorEpoch = 0;
    let monitorTimer = null;
    const monitorClasses = ['wf-monitor-running','wf-monitor-completed','wf-monitor-failed','wf-monitor-skipped','wf-monitor-waiting_approval','wf-monitor-cancelled'];
    function stopMonitor(hide = false) {
        monitorEpoch++;
        clearTimeout(monitorTimer);
        monitorTimer = null;
        if (hide) {
            canvasExecution=null;
            paintExecution();
            stopControl.hidden = true;
            stopControl.replaceChildren();
            monitorPanel.hidden = true;
            canvas.querySelectorAll('.wf-flow-node').forEach(el => el.classList.remove(...monitorClasses));
        }
    }
    // NEXUS_MONITOR_CLOSE_V2
    function renderMonitorPanel(...children) {
        const heading = children[0]?.tagName === 'H3'
            ? children.shift() : element('h3', 'Execution monitor');
        const close = makeButton('\u00D7', () => {
            stopMonitor(true);
            revealWorkflowSection(canvas);
        }, 'wf-monitor-close');
        close.title = 'Close execution monitor';
        close.setAttribute('aria-label', close.title);
        Object.assign(heading.style, {
            display: 'flex', alignItems: 'center', justifyContent: 'space-between', gap: '12px'
        });
        Object.assign(close.style, {
            background: 'transparent', color: 'inherit', border: '1px solid #64748b',
            borderRadius: '7px', width: '32px', height: '32px', flexShrink: '0',
            fontSize: '22px', cursor: 'pointer', padding: '0'
        });
        heading.append(close);
        monitorPanel.replaceChildren(heading, ...children);
    }
    function showMonitor(data) {
        monitorPanel.hidden = false;
        stopControl.hidden = true;
        stopControl.replaceChildren();
        if (!data.run) { canvasExecution=null;paintExecution();renderMonitorPanel(element('p','No execution yet.')); return; }
        canvasExecution=data;
        const run = data.run;
        const wid = workflowId;
        if (['running','waiting_approval','queued'].includes(run.status)) {
            const stop = makeButton(run.stop_requested ? 'Stop requested' : 'Stop Workflow', async () => {
                if (stopBusy || workflowId !== wid || !confirm('Stop this run? A started node may finish first.')) return;
                stopBusy = true;
                try {
                    const result = await api(workflowBase+'/'+wid+'/runs/'+run.id+'/stop',json('POST',{}));
                    toast('Workflow '+result.status);
                } catch (error) { toast(error.message); }
                finally { stopBusy = false; }
            });
            stop.disabled = run.stop_requested || stopBusy;
            stopControl.append(stop);
            stopControl.hidden = false;
        }
        const seconds = Math.max(0, Math.floor(((run.finished_at ? Date.parse(run.finished_at) : Date.now()) - Date.parse(run.started_at))/1000));
        const timing = Number.isFinite(data.queue_seconds) && Number.isFinite(data.execution_seconds)
            ? `Queue / startup: ${data.queue_seconds.toFixed(1)}s | Since first node: ${data.execution_seconds.toFixed(1)}s`
            : `${seconds}s elapsed`;
        renderMonitorPanel(element('h3','Execution: ' + run.status),element('p',`${data.processed} / ${data.total} nodes processed | ${timing}`));
        if (run.status === 'queued' && data.worker_online === false) {
            const warning = element('p','Workflow worker offline. Execution is queued; check the application terminal.');
            warning.setAttribute('role','status');
            warning.style.color = '#f59e0b';
            monitorPanel.append(warning);
        }
        const progress = document.createElement('progress');
        progress.max = Math.max(1,data.total); progress.value = data.processed;
        monitorPanel.append(progress);
        if (run.retry_allowed) {
            monitorPanel.append(makeButton('Retry From Start', () => {
                if (workflowId !== wid || !confirm('Retry the saved run snapshot from the beginning? AI and search requests may consume credits.')) return;
                storageAction(async active => {
                    const result = await api(workflowBase+'/'+wid+'/runs/'+run.id+'/retry',json('POST',{}));
                    if (active()) { clearRunResult(); showRunResult(result); startMonitor(wid,null,result.run_id); toast('Workflow '+result.status); }
                });
            }));
        }
        for (const step of data.steps) {
            const row = element('div','','wf-run-step');
            row.append(element('strong',step.label),element('span',step.status),element('small',step.started_at ? new Date(step.started_at).toLocaleTimeString() : 'Not started'));
            monitorPanel.append(row);
        }
        paintExecution();
    }
    // NEXUS_WORKFLOW_SECTION_NAV_V1
    let sectionNavEpoch = 0;
    function revealWorkflowSection(target) {
        const epoch = ++sectionNavEpoch;
        requestAnimationFrame(() => {
            if (epoch !== sectionNavEpoch || page.hidden || !target?.isConnected || !target.getClientRects().length) return;
            target.style.scrollMarginTop = '90px';
            const reduceMotion = window.matchMedia('(prefers-reduced-motion: reduce)').matches;
            target.scrollIntoView({behavior: reduceMotion ? 'instant' : 'smooth', block:'start', inline:'nearest'});
        });
    }
    function monitorInView() {
        const r = monitorPanel.getBoundingClientRect();
        return !monitorPanel.hidden && r.bottom > 0 && r.top < window.innerHeight;
    }
    function startMonitor(wid, exclude = null, runId = null) {
        stopMonitor(true);
        const epoch = monitorEpoch;
        let pinned = runId;
        let presented = null;
        monitorPanel.hidden = false;
        renderMonitorPanel(element('p','Loading execution monitor...'));
        revealWorkflowSection(monitorPanel);
        async function poll() {
            if (epoch !== monitorEpoch || workflowId !== wid || page.hidden) { if (epoch === monitorEpoch) stopMonitor(true); return; }
            try {
                const data = await api(workflowBase + '/' + encodeURIComponent(wid) + '/monitor' + (pinned ? '?run_id='+encodeURIComponent(pinned) : ''));
                if (epoch !== monitorEpoch || workflowId !== wid) return;
                if (!data.run || data.run.id === exclude) {
                    monitorPanel.hidden = false;
                    renderMonitorPanel(element('p','Waiting for execution...'));
                } else {
                    pinned = data.run.id;
                    showMonitor(data);
                    if (!['running','queued'].includes(data.run.status)) {
                        const key = data.run.id + ':' + data.run.status + ':' + data.steps.filter(s => s.status === 'waiting_approval').map(s => s.node_id).join(',');
                        if (presented !== key) {
                            const reply = await api(workflowBase + '/' + encodeURIComponent(wid) + '/runs/' + encodeURIComponent(pinned) + '/result');
                            if (epoch !== monitorEpoch || workflowId !== wid || page.hidden) return;
                            if (!['running','queued'].includes(reply.status)) {
                                const followResult = monitorInView();
                                showRunResult(reply);
                                if (followResult) revealWorkflowSection(runResult.querySelector('.wf-approval-panel') || runResult);
                                presented = reply.run_id + ':' + reply.status + ':' + reply.steps.filter(s => s.status === 'waiting_approval').map(s => s.node_id).join(',');
                            }
                        }
                        if (data.run.status !== 'waiting_approval') return;
                    }
                }
            } catch (error) {
                if (epoch !== monitorEpoch || workflowId !== wid) return;
                monitorPanel.hidden = false;
                renderMonitorPanel(element('p','Monitoring disconnected. Retrying...'));
            }
            if (epoch === monitorEpoch) monitorTimer = setTimeout(poll,4000);
        }
        poll();
    }
    function clearRunResult() {
        stopMonitor(true);
        lastRun = null;
        lastRunDefinition = null;
        runResult.hidden = true;
        runResult.replaceChildren();

        canvas.querySelectorAll('.wf-flow-node').forEach(el => {
            el.classList.remove('wf-run-completed', 'wf-run-failed', 'wf-run-skipped', 'wf-run-waiting');
        });
    }

    function documentLink(value) {
        const doc = value?.document;
        if (!workflowId || !doc || typeof doc.id !== 'string' || !/^[a-f0-9]{32}$/.test(doc.id)) return null;
        const link = element('a', 'Download ' + String(doc.filename || 'document'));
        link.href = workflowBase + '/' + encodeURIComponent(workflowId) + '/documents/' + doc.id;
        link.className = 'wf-document-download';
        return link;
    }

    function showRunResult(data) {
        lastRun = data;
        lastRunDefinition = data.definition_matches === false || hasChanges() ? null : snapshot();
        if(data.status==='queued' && data.run_id && lastRunDefinition){
            canvasExecution={run:{id:data.run_id,status:'queued'},steps:[],definition_matches:true,processed:0,total:nodes.length};
        }
        runResult.hidden = false;

        runResult.replaceChildren(
            element(
                'h3',
                data.status === 'completed'
                    ? 'Workflow Completed'
                    : data.status === 'waiting_approval' ? 'Waiting for approval' : 'Workflow ' + data.status
            )
        );

        for (const step of data.steps) {

            const row = element('div', '', 'wf-run-step');

            row.dataset.stepStatus=step.status;
            const details=element('details','','wf-step-details');
            const summary=element('summary');
            summary.append(element('strong',step.label),element('span',executionLabels[step.status]||step.status));
            const text=step.error || (step.preview_omitted ? 'Preview omitted. Inspect Execution History.' : JSON.stringify(step.output,null,2));
            details.append(summary,element('pre',text));
            details.open=step.status==='failed';row.append(details);

            const download = documentLink(step.output);
            if (step.status === "completed" && download) row.append(download);
            runResult.append(row);

        }
        paintExecution();

        if (data.approval) {
            const a = data.approval;
            const panel = element('div', '', 'wf-approval-panel');
            const gate=a.channel==='human_approval';
            panel.append(element('h3', gate?'Human Approval - review before continuing':'Review before sending'), element('pre', JSON.stringify(a, null, 2)));
            const link = documentLink({document:a.document});
            if (link) panel.append(link);
            for (const decision of ['approve','reject']) {
                const button = makeButton(decision === 'approve' ? (gate?'Approve & Continue':'Approve & Send') : 'Reject', () => {
                    if (decision === 'approve' && !confirm(gate?'Approve this step and continue the workflow?':'Send exactly this message to the displayed destination?')) return;
                    storageAction(async active => {
                        const reply = await api(workflowBase + '/' + workflowId + '/approvals/' + a.id + '/decision', json('POST',{decision}));
                        if (active()) { clearRunResult(); showRunResult(reply); if (reply.status === "queued") startMonitor(workflowId,null,reply.run_id); else revealWorkflowSection(runResult); }
                    });
                });
                panel.append(button);
            }
            runResult.append(panel);
        }
        if (data.error) runResult.append(element('p',data.error));
        if (data.result !== null) {

            runResult.append(
                element('h3', 'Final Output'),
                element(
                    'pre',
                    JSON.stringify(data.result.answer ?? data.result, null, 2)
                )
            );
        }
    }

    const runButton = makeButton(
        '\u25B6 Run Workflow',
        () => {
            if (canvasExecution?.run && ['queued','running','waiting_approval'].includes(canvasExecution.run.status)) {
                toast('Workflow is already active. Use Live Monitor.');
                return;
            }
            if (!workflowId || hasChanges()) {
                toast('Save your workflow before running.');
                return;
            }

            storageAction(async active => {

                clearRunResult();
                runResult.hidden = false;

                runResult.append(
                    element('h3', 'Workflow running...'),
                    element('p', 'Executing connected nodes.')
                );

                revealWorkflowSection(runResult);
                runButton.textContent = 'Running...';

                try {
                    const data = await api(
                        workflowBase + '/' + workflowId + '/run',
                        json('POST', {})
                    );

                    if (active()) {
                        showRunResult(data);
                        if (data.status === 'queued') startMonitor(workflowId,null,data.run_id);
                        toast('Workflow ' + data.status);
                    }

                } catch (error) {
                    if (active()) {
                        runResult.replaceChildren(
                            element('h3', 'Execution Error'),
                            element('p', error.message)
                        );
                        if (error.message === 'Workflow is already running.') startMonitor(workflowId);
                    }
                } finally {
                    runButton.textContent = '\u25B6 Run Workflow';
                }
            });
        },
        'wf-run-button'
    );

    document.getElementById('logout')
        .addEventListener('click', clearRunResult);

    const approvalButton = makeButton('Pending Approval', () => {
        if (!workflowId) return toast('Open a saved workflow first.');
        storageAction(async active => {
            const data = await api(workflowBase + '/' + workflowId + '/approval');
            if (!active()) return;
            if (!data.approval) return toast('No pending approval.');
            clearRunResult(); showRunResult(data);
            revealWorkflowSection(runResult.querySelector('.wf-approval-panel') || runResult);
        });
    });
    const actions = element('div', '', 'wf-storage-actions');

    actions.append(
        newButton,
        saveButton,
        arrangeButton,
        runButton,
        approvalButton,
        makeButton('Live Monitor', () => {
            if (!workflowId || hasChanges()) return toast('Open a saved workflow first.');
            startMonitor(workflowId);
        }),
        makeButton('Close Monitor', () => { stopMonitor(true); revealWorkflowSection(canvas); }),
        workflowSelect,
        openButton,
        duplicateButton,
        deleteButton
    );

    toolbar.replaceChildren(
        nameGroup,
        description,
        actions
    );


    // NEXUS_WORKFLOW_CREDENTIALS_V1
    let savedCredentials = [];
    const credentialDialog = element('dialog','','wf-history-dialog');
    page.append(credentialDialog);
    function closeCredentials() {
        if (credentialDialog.open) credentialDialog.close();
        credentialDialog.replaceChildren();
        savedCredentials = [];
    }
    credentialDialog.addEventListener('cancel', e => { e.preventDefault(); closeCredentials(); });
    document.getElementById('logout').addEventListener('click', closeCredentials);
    async function loadCredentials() {
        const data = await api('/api/workflow-credentials');
        savedCredentials = data.credentials || [];
    }
    async function openCredentials() {
        closeCredentials();
        credentialDialog.append(element('h3','Credential Manager'),makeButton('Close',closeCredentials));
        const body=element('div'); credentialDialog.append(body); credentialDialog.showModal();
        try { await loadCredentials(); } catch(e) { if(credentialDialog.open) body.textContent='Unable to load credentials.'; return; }
        if (!credentialDialog.open) return;
        for (const c of savedCredentials) {
            const row=element('p',c.name+' ('+c.provider+') ');
            row.append(makeButton('Delete',async()=>{
                if(!confirm('Delete this credential? Workflows referencing it will fail until reconfigured.')) return;
                try { await api('/api/workflow-credentials/'+encodeURIComponent(c.id),json('DELETE',{})); if(credentialDialog.open) openCredentials(); } catch(e) { toast('Credential deletion failed.'); }
            })); body.append(row);
        }
        const provider=element('select');
        for(const p of ['gemini','tavily']) {const opt=element('option',p);opt.value=p;provider.append(opt);}
        const name=element('input');name.placeholder='Credential name';name.maxLength=80;
        const secret=element('input');secret.type='password';secret.placeholder='API key';secret.autocomplete='off';secret.maxLength=512;
        const add=makeButton('Save Credential',async()=>{
            add.disabled=true;
            try { await api('/api/workflow-credentials',json('POST',{provider:provider.value,name:name.value,secret:secret.value})); secret.value=''; if(credentialDialog.open) openCredentials(); }
            catch(e) { secret.value=''; toast('Could not save credential. Check configuration.'); add.disabled=false; }
        });
        body.append(provider,name,secret,add,element('p','Gmail and Telegram retain their existing account linking.'));
    }
    actions.append(makeButton('Credentials',openCredentials));
    // NEXUS_WORKFLOW_TRANSFER_V1
    actions.append(makeButton('Export Workflow',()=>{
        if(!workflowId){toast('Save a workflow first.');return;}
        if(!confirm('Export the last saved workflow? Review the JSON before sharing: prompts and other free text may contain private information. Credentials, trigger input and email recipient are removed.'))return;
        storageAction(async active=>{
            const data=await api(workflowBase+'/'+encodeURIComponent(workflowId)+'/export');
            if(!active())return;
            const url=URL.createObjectURL(new Blob([JSON.stringify(data)],{type:'application/json'}));
            const a=document.createElement('a');a.href=url;a.download='agentic-nexus-workflow.json';document.body.append(a);a.click();a.remove();setTimeout(()=>URL.revokeObjectURL(url),1000);
            toast('Template exported. Review before sharing.');
        });
    }));
    const transferInput=element('input');transferInput.type='file';transferInput.accept='.json,application/json';transferInput.hidden=true;actions.append(transferInput);
    actions.append(makeButton('Import Workflow',()=>{
        if(storageBusy || !confirmDiscard())return;
        transferInput.value='';transferInput.click();
    }));
    transferInput.addEventListener('change',()=>{
        const file=transferInput.files?.[0];transferInput.value='';
        if(!file || storageBusy)return;
        if(file.size>256*1024){toast('Maximum template size: 256 KiB.');return;}
        if(!confirm('Import as a new draft? Review all nodes and configure credentials and recipients before running.'))return;
        storageAction(async active=>{
            let data;try{data=JSON.parse(await file.text());}catch(e){throw Error('Invalid JSON file.');}
            if(!active())return;
            const result=await api(workflowBase+'/import',json('POST',data));
            if(!active())return;
            const imported=await api(workflowBase+'/'+encodeURIComponent(result.id));
            if(!active())return;
            applyWorkflow(imported);await refreshWorkflows(active);
            if(active())toast('Imported as draft. Review configuration before execution.');
        });
    });

    document.getElementById('workflow-builder-tab').addEventListener('click',()=>loadCredentials().then(()=>renderProperties()).catch(()=>{}));

    // NEXUS_EXECUTION_HISTORY_V1
    const historyDialog = element('dialog','','wf-history-dialog');
    historyDialog.setAttribute('aria-label','Execution History');
    page.append(historyDialog);
    let historyEpoch = 0;
    function closeHistory() {
        historyEpoch++;
        if (historyDialog.open) historyDialog.close();
        historyDialog.replaceChildren();
    }
    historyDialog.addEventListener('cancel', event => { event.preventDefault(); closeHistory(); });
    document.getElementById('logout').addEventListener('click',closeHistory);
    new MutationObserver(() => { if (page.hidden) closeHistory(); }).observe(page,{attributes:true,attributeFilter:['hidden']});
    function openHistory() {
        if (!workflowId || storageBusy) return toast('Open a saved workflow first.');
        closeHistory();
        const wid=workflowId, epoch=historyEpoch;
        const base=workflowBase+'/'+encodeURIComponent(wid)+'/runs';
        const valid=()=>historyEpoch===epoch && workflowId===wid && historyDialog.open && !page.hidden;
        const header=element('div','','wf-history-header');
        header.append(element('h3','Execution History'),makeButton('Close',closeHistory));
        const filter=element('select'); filter.setAttribute('aria-label','Execution status');
        for (const status of ['', 'completed','failed','cancelled','interrupted','running','waiting_approval','queued']) {
            const option=element('option',status||'All statuses'); option.value=status; filter.append(option);
        }
        const content=element('div','','wf-history-content');
        historyDialog.append(header,filter,content);
        historyDialog.showModal();
        let currentPage=1, requestNumber=0;
        function loading() { content.replaceChildren(element('p','Loading execution history...')); return ++requestNumber; }
        function errorMessage(error,req) { if (valid() && req===requestNumber) content.replaceChildren(element('p',error.message)); }
        async function loadList(pageNumber=1) {
            const req=loading();
            try {
                const data=await api(base+'?page='+pageNumber+'&status='+encodeURIComponent(filter.value));
                if (!valid() || req!==requestNumber) return;
                currentPage=pageNumber;
                content.replaceChildren();
                if (!data.runs.length) content.append(element('p','No executions on this page.'));
                for (const run of data.runs) {
                    const line=element('div','','wf-history-row');
                    line.append(element('strong',run.status+' | '+run.origin),element('small',new Date(run.started_at).toLocaleString()+' | '+(run.duration_seconds==null?'In progress / unknown':run.duration_seconds+'s')),element('small',run.id),makeButton('View Details',()=>loadDetail(run.id)));
                    content.append(line);
                }
                const nav=element('div','','wf-history-header');
                const prev=makeButton('Previous',()=>loadList(currentPage-1)); prev.disabled=currentPage===1;
                const next=makeButton('Next',()=>loadList(currentPage+1)); next.disabled=!data.has_more || currentPage>=10000;
                nav.append(prev,element('span','Page '+currentPage),next); content.append(nav);
            } catch(error) { errorMessage(error,req); }
        }
        async function loadDetail(rid) {
            const req=loading(), url=base+'/'+encodeURIComponent(rid);
            try {
                const data=await api(url);
                if (!valid() || req!==requestNumber) return;
                const run=data.run;
                content.replaceChildren(makeButton('Back to History',()=>loadList(currentPage)),element('h4',run.status+' | '+run.origin),element('small',run.id),element('p','Started: '+new Date(run.started_at).toLocaleString()+' | Duration: '+(run.duration_seconds==null?'Unknown':run.duration_seconds+'s')));
                if (run.error) content.append(element('p',run.error));
                for (const step of data.steps) {
                    const row=element('div','','wf-history-row');
                    row.append(element('strong',step.label+' | '+step.status),element('small',step.duration_seconds==null?'Duration unavailable':step.duration_seconds+'s'));
                    if (step.error) row.append(element('p',step.error));
                    if (step.id) {
                        const btn=makeButton('Inspect Input / Output',async()=>{
                            btn.disabled=true;
                            try {
                                const values=await api(url+'/steps/'+encodeURIComponent(step.id));
                                if (!valid() || req!==requestNumber) return;
                                for (const key of ['input_data','output_data']) {
                                    const v=values[key];
                                    row.append(element('strong',key==='input_data'?'Input':'Output'),element('pre',v.text+(v.truncated?'\n[Preview truncated]':'')));
                                }
                                btn.remove();
                            } catch(error) { if(valid() && req===requestNumber) toast(error.message); btn.disabled=false; }
                        }); row.append(btn);
                    }
                    content.append(row);
                }
                for(const doc of data.documents) {
                    const link=documentLink({document:doc}); if(link) content.append(link);
                }
                if(run.retry_allowed) content.append(makeButton('Retry From Start',()=>{
                    if(!valid() || !confirm('Retry historical snapshot from the beginning? API quota may be used.')) return;
                    closeHistory();
                    storageAction(async active=>{
                        const reply=await api(url+'/retry',json('POST',{}));
                        if(active()) { clearRunResult(); showRunResult(reply); startMonitor(workflowId,null,reply.run_id); toast('Retry '+reply.status); }
                    });
                }));
                if(run.delete_allowed) content.append(makeButton('Delete Execution',async()=>{
                    if(!valid() || !confirm('Delete this execution, its node data and generated documents?')) return;
                    const n=loading();
                    try { await api(url,json('DELETE',{})); if(valid() && n===requestNumber) loadList(currentPage); }
                    catch(error) { errorMessage(error,n); }
                }));
            } catch(error) { errorMessage(error,req); }
        }
        filter.onchange=()=>loadList(1);
        loadList();
    }
    actions.append(makeButton('Execution History',openHistory));
    actions.append(draftBadge);
    // NEXUS_FIXED_WATERMARK_SCHEDULE_V2
    function scheduleSummary(data) {
        const schedule = data.schedule;
        if (!schedule) return 'Schedule: Not configured. Save a trigger and click Schedule Workflow.';
        let config = schedule.config;
        if (typeof config === 'string') {
            try { config = JSON.parse(config); } catch (_) { config = {}; }
        }
        const kind = config?.kind || 'unknown';
        const enabled = schedule.enabled === true || schedule.enabled === 1 || schedule.enabled === '1';
        const mode = {schedule:'One-time',daily:'Daily',interval:'Interval'}[kind] || kind;
        if (!enabled) return 'Schedule: Inactive\nType: ' + mode + (kind === 'schedule' ? '\nA one-time schedule becomes inactive after it is queued. Check Execution History to see whether it ran.' : '\nActivate it with Schedule Workflow.');
        const next = new Date(schedule.next_at);
        const time = Number.isNaN(next.getTime()) ? 'Unavailable' : next.toLocaleString('en-GB',{timeZone:'Asia/Kolkata',hour12:false}) + ' IST';
        return 'Schedule: Active\nType: ' + mode + '\nNext execution: ' + time;
    }
    async function readSchedule(wid) {
        return api(workflowBase + '/' + wid + '/schedule', {method:'GET',cache:'no-store'});
    }
    function scheduleAction(operation) {
        if (!workflowId) return window.alert('Open a saved workflow first.');
        if (storageBusy) return window.alert('Another workflow operation is in progress. Try again after it finishes.');
        if (operation === 'activate' && hasChanges()) return window.alert('Save workflow before activating. Saving edits disables the previous schedule.');
        if (operation === 'activate' && !confirm('Activate automatic workflow execution? AI nodes may use API quota. Delivery follows the configured mode of each node.')) return;
        if (operation === 'deactivate' && !confirm('Deactivate future scheduled executions? Existing queued or running jobs are not stopped.')) return;
        const wid = workflowId;
        storageAction(async active => {
            let message;
            try {
                if (operation !== 'status') {
                    const response = await api(workflowBase + '/' + wid + '/schedule',json('POST',{enabled:operation === 'activate'}));
                    if (response.enabled !== (operation === 'activate')) throw new Error('Unexpected schedule update response.');
                }
                const data = await readSchedule(wid);
                message = scheduleSummary(data);
                if (operation === 'deactivate' && (data.schedule?.enabled === 1 || data.schedule?.enabled === true || data.schedule?.enabled === '1')) message = 'Schedule is still active. Check whether another session activated it.\n' + message;
                else if (operation === 'deactivate') message = 'Future schedule is disabled. Existing runs are not stopped.\n\n' + message;
            } catch (error) {
                message = 'Schedule request could not be confirmed: ' + error.message;
            }
            if (active() && workflowId === wid) window.alert(message);
        });
    }
    // NEXUS_SCHEDULE_DASHBOARD_V1
    function openScheduleDashboard() {
        const existing = document.querySelector('.wf-schedule-dashboard');
        if (existing) return;
        const dialog = element('dialog', '', 'wf-history-dialog wf-schedule-dashboard');
        const header = element('div', '', 'wf-schedule-head');
        const title = element('h2', 'Scheduled Workflows');
        const close = makeButton('Close', () => dialog.close());
        const refresh = makeButton('Refresh', load);
        header.append(title, refresh, close);
        const select = element('select');
        select.setAttribute('aria-label','Schedule status filter');
        for (const [value,label] of [['all','All schedules'],['active','Active'],['inactive','Inactive']]) {
            const opt = element('option',label); opt.value=value; select.append(opt);
        }
        const summary = element('p');
        const body = element('div');
        dialog.append(header,select,summary,body);
        document.body.append(dialog);
        let rows = [], busy=false;
        const date = value => {
            if (!value) return 'Not scheduled';
            const d = new Date(value);
            if (Number.isNaN(d.getTime())) return 'Unavailable';
            return d.toLocaleString('en-GB',{timeZone:'Asia/Kolkata',hour12:false}) + ' IST';
        };
        const label = x => String(x || 'unknown').replaceAll('_',' ');
        function render() {
            const active=rows.filter(s=>s.enabled).length;
            summary.textContent=`Total schedules: ${rows.length} | Active: ${active} | Inactive: ${rows.length-active}`;
            body.replaceChildren();
            const selected=rows.filter(s=>select.value==='all'||s.enabled===(select.value==='active'));
            if (!selected.length) body.append(element('p','No matching schedules.'));
            for (const s of selected) {
                const card=element('section','','wf-schedule-card');
                const heading=element('div','','wf-schedule-head');
                heading.append(element('h3',s.name),element('strong',s.enabled?'Active':'Inactive',s.enabled?'wf-schedule-active':'wf-schedule-inactive'));
                const mode=s.kind==='daily'?'Daily at '+s.daily_time+' ('+s.timezone+')':s.kind==='interval'?'Every '+s.minutes+' minutes':s.kind==='schedule'?'One-time':label(s.kind);
                const c=s.counts;
                card.append(heading,element('p',mode),element('p',`Total scheduled runs: ${s.total_runs} | Completed: ${c.completed||0} | Failed: ${c.failed||0} | Cancelled: ${c.cancelled||0} | Interrupted: ${c.interrupted||0} | Queued/running/approval: ${(c.queued||0)+(c.running||0)+(c.waiting_approval||0)}`),element('p','Last queued execution: '+(s.last_run?date(s.last_run.started_at)+' ('+label(s.last_run.status)+')':'No recorded runs')),element('p','Next scheduled execution: '+(s.enabled?date(s.next_at):'Inactive - no future run')));
                const details=element('details');
                details.append(element('summary','Recent scheduled executions (up to 10)'));
                if (!s.recent.length) details.append(element('p','No recorded scheduled executions.'));
                for (const run of s.recent) {
                    const line=element('div','','wf-schedule-run');
                    line.append(element('span',date(run.started_at)),element('span',label(run.status)),element('small',run.id));
                    details.append(line);
                }
                card.append(details);body.append(card);
            }
        }
        async function load() {
            if (busy) return;
            busy=true;refresh.disabled=true;summary.textContent='Loading schedules...';
            try {
                const data=await api(workflowBase+'/schedules',{method:'GET',cache:'no-store'});
                rows=data.schedules;render();
            } catch(error) {summary.textContent='Could not load schedules: '+error.message;}
            finally {busy=false;refresh.disabled=false;}
        }
        select.addEventListener('change',render);
        dialog.addEventListener('close',()=>dialog.remove(),{once:true});
        dialog.showModal();load();
    }
    // NEXUS_SCHEDULE_CONFIGURATION_V1
    function openScheduleConfiguration() {
        if (!workflowId) return toast('Save the workflow first.');
        if (storageBusy || document.querySelector('.wf-schedule-config-dialog')) return;
        const wid = workflowId;
        storageAction(async active => {
            const data = await readSchedule(wid);
            if (!active() || workflowId !== wid) return;
            const enabled = row => [true,1,'1'].includes(row?.enabled);
            const dialog = element('dialog','','wf-history-dialog wf-schedule-config-dialog');
            dialog.style.width = 'min(520px, 94vw)';
            const close = makeButton('Close',()=>dialog.close());
            dialog.append(element('h2',enabled(data.schedule)?'Existing Schedule':'Schedule Workflow'));
            const message = element('p');
            message.setAttribute('role','status');
            dialog.append(message);
            if (enabled(data.schedule)) {
                message.textContent = scheduleSummary(data);
                message.style.whiteSpace = 'pre-line';
                dialog.append(close);
            } else if (hasChanges()) {
                message.textContent = 'Save your workflow changes first, then reopen Schedule Workflow.';
                dialog.append(close);
            } else {
                const triggers = nodes.filter(n=>n.node_type==='trigger');
                if (triggers.length!==1) {
                    message.textContent = 'Add and save exactly one Trigger node first.';
                    dialog.append(close);
                } else {
                    const trigger = triggers[0];
                    const cfg = trigger.config || {};
                    const form = element('form');
                    form.style.display='grid'; form.style.gap='12px';
                    const field = (label,type,value) => {
                        const wrap=element('label',label); wrap.style.display='grid';wrap.style.gap='5px';
                        const input=element('input'); input.type=type;input.value=value;
                        input.style.width='100%';input.style.boxSizing='border-box';
                        wrap.append(input);form.append(wrap);return {wrap,input};
                    };
                    const modeWrap=element('label','Trigger type');modeWrap.style.display='grid';
                    const mode=element('select');
                    for (const [value,label] of [['schedule','One-time Schedule'],['daily','Daily Trigger'],['interval','Interval Trigger']]) {
                        const opt=element('option',label);opt.value=value;mode.append(opt);
                    }
                    mode.value=['schedule','daily','interval'].includes(cfg.trigger_mode)?cfg.trigger_mode:'daily';
                    modeWrap.append(mode);form.append(modeWrap);
                    const m=/^(\d{4})-(\d{2})-(\d{2})T(\d{2}:\d{2})/.exec(cfg.run_at||'');
                    const date=field('Date and time (DD/MM/YYYY HH:mm)','text',m?`${m[3]}/${m[2]}/${m[1]} ${m[4]}`:'');
                    date.input.placeholder='09/12/2026 09:00';
                    const daily=field('Daily time (24-hour)','time',cfg.daily_time||'09:00');
                    const zone=field('Timezone','text',cfg.timezone||'Asia/Kolkata');
                    const interval=field('Interval minutes','number',cfg.minutes||1440);
                    interval.input.min=15;interval.input.max=10080;interval.input.step=1;
                    const sync=()=>{
                        for(const [f,visible] of [[date,mode.value==='schedule'],[daily,mode.value==='daily'],[zone,mode.value!=='interval'],[interval,mode.value==='interval']]) {
                            f.wrap.style.display=visible?'grid':'none';f.input.disabled=!visible;f.input.required=visible;
                        }
                    };
                    mode.addEventListener('change',sync);sync();
                    const submit=element('button','Save and Activate Schedule');submit.type='submit';
                    form.append(element('p','Automatic runs may use API credits. Delivery follows the configured mode of each node. Activating a schedule disables the webhook for this workflow.'),submit,close);
                    dialog.append(form);
                    let busy=false;
                    dialog.addEventListener('cancel',e=>{if(busy)e.preventDefault();});
                    form.addEventListener('submit',async e=>{
                        e.preventDefault();if(busy)return;
                        if(workflowId!==wid||hasChanges()) {message.textContent='Workflow changed. Close and save before scheduling.';return;}
                        const next={...cfg,trigger_mode:mode.value,timezone:zone.input.value.trim()};
                        if(mode.value==='schedule') {
                            const d=/^(\d{2})\/(\d{2})\/(\d{4}) (\d{2}:\d{2})$/.exec(date.input.value.trim());
                            const iso=d?`${d[3]}-${d[2]}-${d[1]}T${d[4]}`:'';
                            const parsed=new Date(iso+'Z');
                            if(!d||Number.isNaN(parsed.getTime())||parsed.toISOString().slice(0,16)!==iso){message.textContent='Enter a valid DD/MM/YYYY HH:mm date.';return;}
                            next.run_at=iso;
                        } else if(mode.value==='daily') next.daily_time=daily.input.value;
                        else next.minutes=String(interval.input.value);
                        if(mode.value!=='interval') {
                            try {new Intl.DateTimeFormat('en-GB',{timeZone:next.timezone}).format();}
                            catch(_){message.textContent='Enter a valid timezone, for example Asia/Kolkata.';return;}
                        }
                        if(!confirm('Save these settings and activate automatic execution?'))return;
                        busy=true;submit.disabled=true;close.disabled=true;
                        let saved=false;
                        try {
                            const latest=await readSchedule(wid);
                            if(enabled(latest.schedule))throw Error('Schedule is already active. Close and reopen to view it.');
                            const payload=definition();
                            payload.nodes=payload.nodes.map(n=>n.id===trigger.id?{...n,config:next}:n);
                            await api(workflowBase+'/'+wid,json('PUT',payload));
                            saved=true;trigger.config=next;savedSnapshot=snapshot();render();renderProperties();updateStorageStatus();
                            await api(workflowBase+'/'+wid+'/schedule',json('POST',{enabled:true}));
                            const result=await readSchedule(wid);
                            message.textContent=scheduleSummary(result);message.style.whiteSpace='pre-line';
                            form.remove();dialog.append(close);
                        } catch(error){message.textContent=(saved?'Settings saved; activation not confirmed. ':'')+error.message;}
                        finally {busy=false;submit.disabled=false;close.disabled=false;}
                    });
                }
            }
            dialog.addEventListener('close',()=>dialog.remove(),{once:true});
            document.body.append(dialog);dialog.showModal();
        });
    }
    actions.append(makeButton('Schedule Status', openScheduleDashboard),
        makeButton('Schedule Workflow', openScheduleConfiguration),
        makeButton('Deactivate Schedule', () => scheduleAction('deactivate')));

    actions.append(makeButton('Webhook Status', () => {
        if (!workflowId) return toast('Open a saved workflow first.');
        storageAction(async active => {
            const data = await api(workflowBase + '/' + workflowId + '/webhook');
            if (active()) window.prompt(data.enabled ? 'Active webhook URL' : 'Inactive webhook URL', location.origin + data.path);
        });
    }), makeButton('Activate Webhook', () => {
        if (!workflowId || hasChanges()) return toast('Save workflow before activating.');
        if (!confirm('Enable external requests? This generates a new secret and revokes the previous one. Keep it private. AI nodes may use API quota. Delivery follows the configured mode of each node.')) return;
        storageAction(async active => {
            const data = await api(workflowBase + '/' + workflowId + '/webhook',json('POST',{enabled:true}));
            if (active()) {
                window.prompt('Copy this webhook URL', location.origin + data.path);
                window.prompt('Copy secret now. It will not be shown again. Store securely.',data.token);
            }
        });
    }), makeButton('Deactivate Webhook', () => {
        if (!workflowId) return toast('Open a saved workflow first.');
        storageAction(async active => {
            await api(workflowBase + '/' + workflowId + '/webhook',json('POST',{enabled:false}));
            if (active()) toast('Webhook deactivated. Existing runs are not stopped.');
        });
    }));

    // Keep the everyday actions prominent; put infrequent actions in an accessible More section.
    const moreActions=element('details','','wf-more-actions');
    const moreSummary=element('summary','More actions');
    const moreBody=element('div','','wf-more-body');
    moreActions.append(moreSummary,moreBody);
    const keep=new Set(['New','Save Workflow','Auto Arrange','Run Workflow','Pending Approval','Live Monitor','Schedule Workflow','Activate Schedule','Schedule Status','Open']);
    for(const child of Array.from(actions.children)){
        if(child.tagName!=='BUTTON')continue;
        const label=child.textContent.replace(/^[^a-zA-Z]+/,'').trim();
        if(!keep.has(label)){
            moreBody.append(child);
            child.addEventListener('click',()=>{moreActions.open=false;});
        }
    }
    executionChip=element('button','','wf-execution-chip');
    executionChip.type='button';executionChip.hidden=true;
    executionChip.title='Open live execution status';
    executionChip.setAttribute('aria-label','Open live execution status');
    executionChip.addEventListener('click',()=>{if(workflowId&&!hasChanges())startMonitor(workflowId,null,canvasExecution?.run?.id||null);});
    actions.append(executionChip,moreActions);
    // Compact labels retain the original button actions and accessible names.
    const compactLabels={'Save Workflow':'Save','Run Workflow':'Run','Auto Arrange':'Arrange','Schedule Workflow':'Schedule','Schedule Status':'Schedules','Pending Approval':'Approvals','Live Monitor':'Live status'};
    for(const b of actions.querySelectorAll('button')){
        const label=b.textContent.replace(/^[^a-zA-Z]+/,'').trim();
        if(compactLabels[label]){b.title=label;b.setAttribute('aria-label',label);}
    }
    // Keep original text: navigation extensions identify actions by their labels.

    savedSnapshot = snapshot();
    updateStorageStatus();

    page.addEventListener('input', updateStorageStatus);
    page.addEventListener('change', updateStorageStatus);
    page.addEventListener('click', updateStorageStatus);
    page.addEventListener('pointerup', updateStorageStatus);
    page.addEventListener('drop', updateStorageStatus);

    window.addEventListener('beforeunload', event => {
        if (hasChanges()) {
            event.preventDefault();
            event.returnValue = '';
        }
    });

    document.getElementById('workflow-builder-tab')
        .addEventListener('click', () => {

            storageAction(async active => {
                await refreshWorkflows(active);

                if (!active() || workflowId || hasChanges()) return;

                const id = new URL(
                    window.location.href
                ).searchParams.get('workflow');

                if (!id || !/^[a-f0-9]{32}$/.test(id)) return;

                const available = Array.from(
                    workflowSelect.options
                ).some(option => option.value === id);

                if (!available) {
                    rememberWorkflow(null);
                    return;
                }

                const data = await api(
                    workflowBase + '/' + id
                );

                if (active()) applyWorkflow(data);
            });
        });

    document.getElementById('logout')
        .addEventListener('click', () => {
            storageEpoch++;
            storageBusy = false;
            page.inert = false;
            workflowSelect.replaceChildren();
            clearWorkflow();
        });


    // ADVANCED_NODE_EDITOR_V1
    const nodeEditor = window.NexusNodeEditor.create({
        getNode: id => nodes.find(n => n.id === id),
        getInputs: id => edges.filter(e => e.target_node === id).map(e => {
            const source = nodes.find(n => n.id === e.source_node);
            const step = lastRun?.steps.find(s => s.node_id === e.source_node && !s.preview_omitted);
            let preview;
            if (source?.node_type === 'trigger') {
                preview = source.config.input ?? '';
                try { preview = JSON.parse(preview); } catch {}
            }
            return {label: source?.label || e.source_node,
                output: step?.output, status: step?.status,
                preview};
        }),
        getOutput: id => lastRun?.steps.find(s => s.node_id === id && !s.preview_omitted),
        documentLink,
        testNode: (node, previous) => {
            if (!workflowId) throw Error('Save the workflow before testing a node.');
            return api(workflowBase + '/' + workflowId + '/nodes/' + node.id + '/test',
                json('POST', {config: node.config, previous}));
        },
        isStale: () => !!lastRun && lastRunDefinition !== snapshot(),
        renderConfig: (node, target) => renderNodeConfig(node, target),
        onClose: () => { render(); renderProperties(); updateStorageStatus(); }
    });

    function renderProperties() {
        properties.replaceChildren(
            element('h3', 'Properties')
        );

        const node = nodes.find(n => n.id === selected);

        if (!node) {
            properties.append(
                element('p', 'Select a node to view its properties.', 'hint')
            );
            return;
        }

        const label = element('label', 'Node name');
        const input = element('input');

        input.type = 'text';
        input.maxLength = 120;
        input.value = node.label;

        input.addEventListener('input', () => {
            node.label = input.value.trim() ||
                types.find(t => t[0] === node.node_type)[1];

            const title = canvas.querySelector(
                `[data-node-id="${node.id}"] .wf-node-title`
            );

            if (title) title.textContent = node.label;
        });

        label.append(input);

        const remove = element(
            'button', 'Delete Node', 'wf-delete-node'
        );

        remove.type = 'button';
        remove.onclick = () => {
            const index = nodes.findIndex(n => n.id === node.id);

    if (index !== -1) nodes.splice(index, 1);

    for (let i = edges.length - 1; i >= 0; i--) {
        if (
            edges[i].source_node === node.id ||
            edges[i].target_node === node.id
        ) {
            edges.splice(i, 1);
        }
    }

    if (pendingConnection?.source_node === node.id) {
        pendingConnection = null;
    }


            selected = null;
            multiSelected.clear();
            render();
            renderProperties();
            updateStorageStatus();
        };

        const metadata=element('details','','wf-node-metadata');
        metadata.append(element('summary','Technical details'),element('p','Type: '+node.node_type,'hint'),element('p','ID: '+node.id.slice(0,8),'hint'));
        properties.append(label,metadata);

        const detailButton = makeButton('Open Node Editor', () => nodeEditor.open(node.id), 'wf-reference-node-editor');
        properties.append(detailButton);
        properties.append(element('p', multiSelected.size + ' node(s) selected. Ctrl/Shift-click to select more.', 'hint'));
        renderNodeConfig(node);
        properties.append(remove);

        const linked = edges.filter(e =>
            e.source_node === node.id ||
            e.target_node === node.id
        );

        properties.append(element('h4', 'Connections'));

        for (const edge of linked) {
            const otherId = edge.source_node === node.id
                ? edge.target_node : edge.source_node;

            const other = nodes.find(n => n.id === otherId);

            const row = element('div', '', 'wf-connection-row');

            const direction = edge.source_node === node.id
                ? 'To: ' : 'From: ';

            row.append(element(
                'small',
                direction + (other?.label || otherId) +
                (edge.condition_value
                    ? ' (' + edge.condition_value + ')' : '')
            ));

            const removeEdge = element('button', 'Remove');

            removeEdge.type = 'button';

            removeEdge.onclick = () => {
                const i = edges.indexOf(edge);
                if (i !== -1) edges.splice(i, 1);

                render();
                renderProperties();
            };

            row.append(removeEdge);
            properties.append(row);
        }

    }

    function render() {
        canvas.querySelectorAll('.wf-flow-node')
            .forEach(el => el.remove());

        for (const node of nodes) {
            const definition = types.find(t => t[0] === node.node_type);

            const el = element('div', '', 'wf-flow-node');

            el.dataset.nodeId = node.id;
            el.addEventListener('dblclick', event => {
                if (event.target.closest('.wf-port')) return;
                event.stopPropagation();
                if (!storageBusy) {
                    nodeEditor.open(node.id);
                }
            });
            el.style.left = node.position_x + 'px';
            el.style.top = node.position_y + 'px';
            el.style.setProperty('--node-color', definition[2]);

            const icon = element('span', definition[3], 'wf-node-icon');
            const content = element('div', '', 'wf-node-content');

            content.append(
                element('strong', node.label, 'wf-node-title'),
                element('small', definition[1], 'wf-node-subtitle')
            );


    el.append(icon, content);

    if (node.node_type !== 'trigger') {
        el.append(makePort(
            'Connect input',
            'wf-port-input',
            () => connectNode(node.id)
        ));
    }

    if (node.node_type === 'condition') {
        el.append(
            makePort(
                'True output',
                'wf-port-output wf-port-true',
                () => startConnection(node.id, 'true')
            ),
            makePort(
                'False output',
                'wf-port-output wf-port-false',
                () => startConnection(node.id, 'false')
            )
        );
    } else if (node.node_type === 'switch') {
        for (const branch of switchBranches(node)) {
            const label = branch === 'default' ? 'Default' : 'Rule ' + (Number(branch.slice(5)) + 1);
            const port = makePort(label, 'wf-port-output wf-port-switch', () => startConnection(node.id, branch));
            port.dataset.branch = branch;
            port.style.left = outputX(node, branch) + 'px';
            el.append(port);
        }
    } else if (node.node_type !== 'end') {
        el.append(makePort(
            'Connect output',
            'wf-port-output',
            () => startConnection(node.id)
        ));
    }

    if (pendingConnection?.source_node === node.id) {
        el.classList.add('wf-connecting');
    }

            world.append(el);

            el.classList.toggle('wf-selected', multiSelected.has(node.id) || selected === node.id);

            el.addEventListener('pointerdown', event => {
                if (event.button !== 0) return;

                event.preventDefault();
                if (event.ctrlKey || event.metaKey || event.shiftKey) {
                    selectNode(node.id, true);
                    return;
                }
                selectNode(node.id);

                const startX = event.clientX;
                const startY = event.clientY;
                const originalX = node.position_x;
                const originalY = node.position_y;

                el.setPointerCapture(event.pointerId);

                function move(e) {
                    const pos = bounds(
                        originalX + (e.clientX - startX)/view.scale,
                        originalY + (e.clientY - startY)/view.scale
                    );

                    node.position_x = pos.x;
                    node.position_y = pos.y;

                    el.style.left = pos.x + 'px';
                    el.style.top = pos.y + 'px';
                    renderEdges();
                }

                function finish() {
                    el.removeEventListener('pointermove', move);
                    el.removeEventListener('lostpointercapture', finish);
                    updateStorageStatus();
                }

                el.addEventListener('pointermove', move);
                el.addEventListener('lostpointercapture', finish);
            });
        }

        paintExecution();
        updateCounter();
    }

    const libraryItems = page.querySelectorAll('.wf-library-node');
    if (libraryItems.length === types.length - 1) {
        const approvalItem=element('button','Human Approval','wf-library-node');
        approvalItem.type='button';
        libraryItems[libraryItems.length-1].parentElement.append(approvalItem);
    }
    page.querySelectorAll('.wf-library-node').forEach((el, index) => {
        const type = types[index];
        if (!type) return;

        el.dataset.libraryType = type[0];
        el.draggable = true;
        el.tabIndex = 0;
        el.setAttribute('role', 'button');
        el.textContent = type[2] ? type[3] + '  ' + type[1] : type[1];

        function add() {
            addNode(
                type[0],
                (30-view.x)/view.scale + (nodes.length % 3)*195,
                (70-view.y)/view.scale + Math.floor(nodes.length / 3)*95
            );
        }

        el.addEventListener('click', add);

        el.addEventListener('keydown', event => {
            if (event.key === 'Enter' || event.key === ' ') {
                event.preventDefault();
                add();
            }
        });

        el.addEventListener('dragstart', event => {
            event.dataTransfer.setData(
                'application/x-nexus-node', type[0]
            );
            event.dataTransfer.effectAllowed = 'copy';
        });
    });

    // NEXUS_UI_POLISH_V1: regroup existing buttons without replacing their handlers.
    const library=page.querySelector('.wf-library');
    const libraryButtons=Array.from(library.querySelectorAll('.wf-library-node[data-library-type]'));
    if(libraryButtons.length===types.length && libraryButtons.every(b=>b.parentElement===libraryButtons[0].parentElement)){
        const host=libraryButtons[0].parentElement;
        const search=element('input','','wf-library-search');
        search.type='search'; search.placeholder='Search nodes'; search.setAttribute('aria-label','Search workflow nodes');
        const groups=element('div','','wf-library-groups');
        host.insertBefore(search,libraryButtons[0]); host.insertBefore(groups,libraryButtons[0]);
        const sections=[['Triggers',['trigger']],['AI & Tools',['agent','search','mcp']],['Logic & Data',['condition','merge','switch','filter','edit_fields','json_parser','sort']],['Actions',['pdf','email','telegram','human_approval']],['Output',['end']]];
        for(const [title,ids] of sections){
            const section=element('section','','wf-library-group');section.append(element('h4',title));
            for(const id of ids){const b=libraryButtons.find(el=>el.dataset.libraryType===id);if(b)section.append(b);}
            groups.append(section);
        }
        const emptyMessage=element('p','No matching nodes.','hint');emptyMessage.hidden=true;groups.append(emptyMessage);
        search.addEventListener('input',()=>{
            const q=search.value.trim().toLowerCase();let count=0;
            for(const section of groups.querySelectorAll('.wf-library-group')){
                let visible=0;for(const b of section.querySelectorAll('.wf-library-node')){
                    b.hidden=!(b.textContent.toLowerCase().includes(q)||b.dataset.libraryType.includes(q));if(!b.hidden)visible++;
                }section.hidden=!visible;count+=visible;
            }emptyMessage.hidden=!!count;
        });
    }

    canvas.addEventListener('dragover', event => {
        if (event.dataTransfer.types.includes('application/x-nexus-node')) {
            event.preventDefault();
            event.dataTransfer.dropEffect = 'copy';
        }
    });

    canvas.addEventListener('drop', event => {
        event.preventDefault();

        const type = event.dataTransfer.getData(
            'application/x-nexus-node'
        );

        const p = worldPoint(event.clientX,event.clientY);
        addNode(type,p.x-90,p.y-36);
    });

    canvas.addEventListener('click', event => {
        if (event.target === canvas || event.target === world) selectNode(null);
    });

    document.getElementById('logout').addEventListener('click', () => {
        nodeEditor.reset();
        capabilityRequest++;
        capabilities = null;
        nodes.length = 0;
        edges.length = 0;
        pendingConnection = null;
        selected = null;
        render();
        renderProperties();
    });

    const tools = element('div','','wf-view-tools');
    const percent = element('span','100%','wf-view-percent');
    const mini = document.createElementNS(svgNS,'svg');
    mini.classList.add('wf-minimap');
    mini.setAttribute('viewBox','0 0 180 110');
    mini.setAttribute('aria-label','Workflow minimap: click to center');
    let miniBounds = null;
    function updateView() {
        world.style.transform = `translate(${view.x}px,${view.y}px) scale(${view.scale})`;
        world.style.setProperty('--wf-cut-scale',String(1/Math.max(.1,view.scale)));
        world.style.setProperty('--wf-state-scale',String(Math.min(2.5,1/Math.max(.1,view.scale))));
        percent.textContent = Math.round(view.scale*100)+'%';
        redrawMap();
    }
    // NEXUS_MOVING_WATERMARK_V1
    function centerWatermark(x,y) {
        world.style.setProperty('--wf-logo-x', x+'px');
        world.style.setProperty('--wf-logo-y', y+'px');
        world.style.setProperty('--wf-logo-size', Math.max(240,Math.min(560,canvas.clientWidth*.65,canvas.clientHeight*.85))+'px');
    }
    function resetView() {
        const g=graphBounds(), x=(g.l+g.r)/2, y=(g.t+g.b)/2;
        view={x:canvas.clientWidth/2-x,y:canvas.clientHeight/2-y,scale:1};
        centerWatermark(x,y);
        updateView();
    }
    function zoomTo(scale,x=canvas.clientWidth/2,y=canvas.clientHeight/2) {
        const next=Math.max(0.1,Math.min(2.5,scale));
        const ratio=next/view.scale;
        view.x=x-(x-view.x)*ratio; view.y=y-(y-view.y)*ratio; view.scale=next;
        updateView();
    }
    function graphBounds() {
        if (!nodes.length) return {l:0,t:0,r:canvas.clientWidth||1,b:canvas.clientHeight||1};
        return {l:Math.min(...nodes.map(n=>n.position_x)),t:Math.min(...nodes.map(n=>n.position_y)),
            r:Math.max(...nodes.map(n=>n.position_x+180)),b:Math.max(...nodes.map(n=>n.position_y+72))};
    }
    function fitView() {
        if (!nodes.length || !canvas.clientWidth || !canvas.clientHeight) return resetView();
        const {l,t,r,b}=graphBounds();
        const w=canvas.clientWidth,h=canvas.clientHeight;
        view.scale=Math.max(.1,Math.min(1.5,(w-72)/(r-l),(h-110)/(b-t)));
        view.x=(w-(r-l)*view.scale)/2-l*view.scale;
        view.y=28+(h-28-(b-t)*view.scale)/2-t*view.scale;
        centerWatermark((l+r)/2,(t+b)/2);
        updateView();
    }
    function miniRect(x,y,w,h,fill,stroke) {
        const rect=document.createElementNS(svgNS,'rect');
        for (const [key,value] of Object.entries({x,y,width:w,height:h,fill,stroke})) rect.setAttribute(key,value);
        mini.append(rect);
    }
    redrawMap=()=>{
        if (!canvas.clientWidth || !canvas.clientHeight) return;
        const g=graphBounds(), vx=-view.x/view.scale, vy=-view.y/view.scale;
        const vw=canvas.clientWidth/view.scale,vh=canvas.clientHeight/view.scale;
        const l=Math.min(g.l,vx)-20,t=Math.min(g.t,vy)-20;
        const r=Math.max(g.r,vx+vw)+20,b=Math.max(g.b,vy+vh)+20;
        const k=Math.min(172/(r-l),102/(b-t));
        const ox=(180-(r-l)*k)/2,oy=(110-(b-t)*k)/2;
        miniBounds={l,t,k,ox,oy}; mini.replaceChildren();
        for (const n of nodes) miniRect(ox+(n.position_x-l)*k,oy+(n.position_y-t)*k,180*k,72*k,types.find(a=>a[0]===n.node_type)?.[2]||'#64748b','none');
        miniRect(ox+(vx-l)*k,oy+(vy-t)*k,vw*k,vh*k,'none','#a78bfa');
    };
    mini.addEventListener('click',e=>{
        if (!miniBounds) return;
        const rect=mini.getBoundingClientRect(),{l,t,k,ox,oy}=miniBounds;
        const x=l+((e.clientX-rect.left)*180/rect.width-ox)/k;
        const y=t+((e.clientY-rect.top)*110/rect.height-oy)/k;
        view.x=canvas.clientWidth/2-x*view.scale;view.y=canvas.clientHeight/2-y*view.scale;updateView();
    });
    function tool(text,description,action) {
        const button=makeButton(text,action);button.title=description;button.setAttribute('aria-label',description);tools.append(button);return button;
    }
    tool('-', 'Zoom out',()=>zoomTo(view.scale/1.2));tools.append(percent);
    tool('+','Zoom in',()=>zoomTo(view.scale*1.2));
    tool('100%','Reset zoom and pan',resetView);tool('Fit','Fit all nodes',fitView);
    tool('Vertical','Arrange top to bottom',()=>autoArrangeNodes(false));
    tool('Horizontal','Arrange left to right',()=>autoArrangeNodes(true));
    // NEXUS_WORKFLOW_WORKSPACE_FULLSCREEN_V2
    // Fullscreen the document, not the canvas: body-level dialogs, toast and
    // the independent Stop control must remain available during execution.
    const fullscreenRoot = document.documentElement;
    const fullscreenWorkspace = document.getElementById('workspace');
    let fullscreenOwned = false;
    let fullscreenBusy = false;
    // NEXUS_WORKFLOW_FULLSCREEN_DESIGN_V3
    const fullscreenLayout = page.querySelector('.wf-layout');
    const toolbarHome = toolbar.parentElement;
    const toolbarNext = toolbar.nextSibling;
    const fullscreenHeading = element('div','Workflow Builder','wf-fullscreen-heading');
    toolbar.prepend(fullscreenHeading);
    // Existing search may not be present in older library layouts.
    const fullscreenLibrary = page.querySelector('.wf-library');
    let fullscreenSearch = null;
    if (!fullscreenLibrary.querySelector('.wf-library-search')) {
        fullscreenSearch = element('input','','wf-library-search wf-fullscreen-search');
        fullscreenSearch.type = 'search';
        fullscreenSearch.placeholder = 'Search nodes...';
        fullscreenSearch.setAttribute('aria-label','Search workflow nodes');
        const firstItem = fullscreenLibrary.querySelector('.wf-library-node');
        firstItem.parentElement.insertBefore(fullscreenSearch,firstItem);
        fullscreenSearch.addEventListener('input',()=>{
            const query = fullscreenSearch.value.trim().toLowerCase();
            for (const item of fullscreenLibrary.querySelectorAll('.wf-library-node')) {
                item.classList.toggle('wf-fullscreen-search-hidden',!item.textContent.toLowerCase().includes(query));
            }
        });
    }
    // NEXUS_WORKFLOW_FULLSCREEN_REFERENCE_V4
    const referenceMoves = new Map();
    function moveReferenceControl(control, target) {
        if (!control || !target || referenceMoves.has(control)) return;
        const anchor = document.createComment('workflow-control-home');
        control.before(anchor);
        referenceMoves.set(control, anchor);
        target.append(control);
    }
    function syncReferenceLayout(active) {
        if (active) {
            const panelControls = toolbar.querySelector('.wf-panel-controls');
            moveReferenceControl(toolbarFullscreen, panelControls);
            for (const control of Array.from(actions.children)) {
                if (control.tagName !== 'BUTTON') continue;
                const label = control.textContent.trim();
                if (['Pending Approval','Schedule Status'].includes(label)) {
                    moveReferenceControl(control, moreBody);
                }
            }
            const labels = new Map([[saveButton,'Save'],[arrangeButton,'Arrange'],[approvalButton,'Approvals']]);
            for (const [control,label] of labels) control.dataset.wfReferenceLabel=label;
            saveButton.classList.add('wf-reference-save');
            runButton.classList.add('wf-reference-run');
            for (const item of fullscreenLibrary.querySelectorAll('[data-library-type]')) {
                const definition=types.find(type=>type[0]===item.dataset.libraryType);
                if(definition) item.style.setProperty('--wf-library-accent',definition[2]);
            }
        } else {
            if (referenceMoves.size) moreActions.open=false;
            for (const [control,anchor] of referenceMoves) anchor.replaceWith(control);
            referenceMoves.clear();
            for (const control of [saveButton,arrangeButton,approvalButton]) delete control.dataset.wfReferenceLabel;
        }
    }
    function syncWorkspaceFullscreen() {
        const active = fullscreenOwned && document.fullscreenElement === fullscreenRoot;
        page.classList.toggle('wf-workspace-fullscreen', active);
        // Move the original toolbar, retaining all handlers and state.
        if (active && toolbar.parentElement !== page) page.insertBefore(toolbar,fullscreenLayout);
        else if (!active && toolbar.parentElement !== toolbarHome) {
            toolbarHome.insertBefore(toolbar,toolbarNext);
            if (fullscreenSearch) {
                fullscreenSearch.value = '';
                for (const item of fullscreenLibrary.querySelectorAll('.wf-fullscreen-search-hidden')) item.classList.remove('wf-fullscreen-search-hidden');
            }
        }
        fullscreenRoot.classList.toggle('wf-workspace-fullscreen-active', active);
        syncReferenceLayout(active);
        for (const button of [fullscreenButton, toolbarFullscreen]) {
            button.textContent = active ? 'Exit full screen' : 'Full screen';
            button.title = active ? 'Exit workflow full screen (Esc)' : 'Expand entire workflow workspace';
            button.setAttribute('aria-label', button.title);
            button.setAttribute('aria-pressed', String(active));
        }
    }
    async function leaveWorkspaceFullscreen() {
        if (!fullscreenOwned || document.fullscreenElement !== fullscreenRoot) return;
        try { await document.exitFullscreen(); }
        catch { toast('Press Esc to exit full screen.'); }
    }
    async function toggleWorkspaceFullscreen() {
        if (fullscreenBusy || page.hidden || fullscreenWorkspace.hidden) return;
        fullscreenBusy = true;
        try {
            if (fullscreenOwned && document.fullscreenElement === fullscreenRoot) {
                await leaveWorkspaceFullscreen();
            } else if (document.fullscreenElement) {
                toast('Exit the other full screen view first.');
            } else if (!document.fullscreenEnabled || !fullscreenRoot.requestFullscreen) {
                toast('Full screen is unavailable in this browser.');
            } else {
                fullscreenOwned = true;
                try { await fullscreenRoot.requestFullscreen(); }
                catch (error) { fullscreenOwned = false; throw error; }
                if (page.hidden || fullscreenWorkspace.hidden) await leaveWorkspaceFullscreen();
            }
        } catch { toast('Full screen is unavailable.'); }
        finally { fullscreenBusy = false; syncWorkspaceFullscreen(); }
    }
    const fullscreenButton = tool('Full screen','Expand entire workflow workspace',toggleWorkspaceFullscreen);
    fullscreenButton.classList.add('wf-canvas-fullscreen-toggle');
    const toolbarFullscreen = makeButton('Full screen',toggleWorkspaceFullscreen,'wf-workspace-fullscreen-toggle');
    actions.insertBefore(toolbarFullscreen, moreActions);
    syncWorkspaceFullscreen();
    const fullscreenVisibility = new MutationObserver(() => {
        if (page.hidden || fullscreenWorkspace.hidden) void leaveWorkspaceFullscreen();
    });
    for (const target of [page, fullscreenWorkspace]) {
        fullscreenVisibility.observe(target,{attributes:true,attributeFilter:['hidden']});
    }
    undoButton=tool('Undo','Undo (Ctrl+Z)',()=>moveHistory(-1));
    redoButton=tool('Redo','Redo (Ctrl+Shift+Z)',()=>moveHistory(1));
    copyButton=tool('Copy','Copy selected nodes (Ctrl+C)',copyNodes);
    pasteButton=tool('Paste','Paste nodes (Ctrl+V)',pasteNodes);
    nodeDuplicateButton=tool('Duplicate','Duplicate selected nodes (Ctrl+D)',()=>{copyNodes();pasteNodes();});
    bulkDeleteButton=tool('Delete','Delete selected nodes',deleteSelectedNodes);
    document.addEventListener('keydown',event=>{
        if (storageBusy || !page.getClientRects().length || document.querySelector('.nexus-node-editor[open]')) return;
        if (event.target.closest?.('input,textarea,select,[contenteditable],dialog')) return;
        const ctrl=event.ctrlKey||event.metaKey, key=event.key.toLowerCase();
        let action;
        if(ctrl&&key==='z')action=()=>moveHistory(event.shiftKey?1:-1);
        else if(ctrl&&key==='y')action=()=>moveHistory(1);
        else if(ctrl&&key==='c'&&multiSelected.size)action=copyNodes;
        else if(ctrl&&key==='v'&&nodeClipboard)action=pasteNodes;
        else if(ctrl&&key==='d'&&multiSelected.size)action=()=>{copyNodes();pasteNodes();};
        else if(ctrl&&key==='a')action=()=>{multiSelected.clear();nodes.forEach(n=>multiSelected.add(n.id));selected=nodes.at(-1)?.id||null;render();renderProperties();updateStorageStatus();};
        else if(key==='delete'&&multiSelected.size)action=deleteSelectedNodes;
        if(action){event.preventDefault();action();}
    });
    // NEXUS_RESPONSIVE_WORKFLOW_V1
    canvas.append(tools,mini);
    // Preserve the world point at the viewport center when panels or screen resize.
    let oldViewport = null;
    new ResizeObserver(() => {
        const w=canvas.clientWidth,h=canvas.clientHeight;
        if(!w || !h){oldViewport=null;return;}
        if(oldViewport){
            view.x+=(w-oldViewport.w)/2;
            view.y+=(h-oldViewport.h)/2;
        }
        oldViewport={w,h};
        updateView();
    }).observe(canvas);
    historyReady=true; resetEditHistory();
    canvas.addEventListener('wheel',e=>{
        if(e.target.closest('.wf-view-tools,.wf-minimap'))return;
        if(e.target.closest('input,textarea,select,[contenteditable="true"]'))return;
        e.preventDefault();
        const unit=e.deltaMode===1?16:e.deltaMode===2?canvas.clientWidth:1;
        if(e.shiftKey){
            view.x-=(e.deltaX || e.deltaY)*unit;
            updateView(); return;
        }
        const r=canvas.getBoundingClientRect();
        zoomTo(view.scale*Math.exp(-Math.max(-100,Math.min(100,e.deltaY*unit))*.004),e.clientX-r.left,e.clientY-r.top);
    },{passive:false});
    let panDrag=null;
    canvas.addEventListener('pointerdown',e=>{
        if(e.button!==0 && e.button!==1)return;
        if(e.target.closest('.wf-flow-node,.wf-view-tools,.wf-minimap'))return;
        e.preventDefault();panDrag={id:e.pointerId,x:e.clientX,y:e.clientY,vx:view.x,vy:view.y};
        canvas.setPointerCapture(e.pointerId);canvas.classList.add('wf-panning');
    });
    canvas.addEventListener('pointermove',e=>{
        if(panDrag?.id!==e.pointerId)return;
        view.x=panDrag.vx+e.clientX-panDrag.x;view.y=panDrag.vy+e.clientY-panDrag.y;updateView();
    });
    canvas.addEventListener('lostpointercapture',()=>{panDrag=null;canvas.classList.remove('wf-panning');});
    canvas.addEventListener('pointercancel',()=>{panDrag=null;canvas.classList.remove('wf-panning');});
    document.addEventListener('fullscreenchange',()=>{
        if (document.fullscreenElement !== fullscreenRoot) fullscreenOwned = false;
        syncWorkspaceFullscreen();
        // The existing canvas ResizeObserver preserves the world center.
        requestAnimationFrame(redrawMap);
    });
    document.getElementById('logout').addEventListener('click',()=>{
        void leaveWorkspaceFullscreen();
        resetView();
    });
    resetView();
    updateCounter();
})();


// NEXUS_COLLAPSIBLE_PANELS_V1
(() => {
    function initPanelControls() {
        const page = document.getElementById('workflow-builder-page');
        if (!page) return;

        const layout = page.querySelector('.wf-layout');
        const editor = page.querySelector('.wf-editor');

        if (!layout || !editor) return;
        if (page.querySelector('.wf-panel-controls')) return;

        const controls = document.createElement('div');
        controls.className = 'wf-panel-controls';

        function createToggle(side, name) {
            const button = document.createElement('button');
            button.type = 'button';
            button.className = 'wf-panel-toggle';
            button.textContent = '\u2630';
            button.title = 'Minimize ' + name;
            button.setAttribute('aria-label', button.title);
            button.setAttribute('aria-expanded', 'true');

            button.addEventListener('click', () => {
                const hidden = layout.classList.toggle(
                    'wf-hide-' + side
                );

                button.title = (hidden ? 'Restore ' : 'Minimize ') + name;
                button.setAttribute('aria-label', button.title);
                button.setAttribute('aria-expanded', String(!hidden));

                requestAnimationFrame(() => {
                    window.dispatchEvent(new Event('resize'));
                });
            });

            return button;
        }

        controls.append(
            createToggle('left', 'Node Library'),
            createToggle('right', 'Properties')
        );

        const name = editor.querySelector('.wf-name-group');
        if (name) {
            name.before(controls);
            controls.insertBefore(name, controls.lastElementChild);
        } else {
            editor.prepend(controls);
        }
    }

    if (document.readyState === 'loading') {
        document.addEventListener(
            'DOMContentLoaded', initPanelControls
        );
    } else {
        initPanelControls();
    }
})();

// NEXUS_RESPONSIVE_WORKFLOW_V1
(() => {
    function initResponsiveWorkflow(){
        const page=document.getElementById('workflow-builder-page');
        const layout=page?.querySelector('.wf-layout');
        const library=layout?.querySelector('.wf-library');
        const properties=layout?.querySelector('.wf-properties');
        const buttons=page?.querySelectorAll('.wf-panel-controls .wf-panel-toggle');
        if(!layout || !library || !properties || buttons.length!==2)return;
        let compact=null;
        function sync(){
            ['left','right'].forEach((side,i)=>{
                const hidden=layout.classList.contains('wf-hide-'+side);
                const label=i===0?'Node Library':'Properties';
                buttons[i].setAttribute('aria-expanded',String(!hidden));
                buttons[i].title=(hidden?'Open ':'Close ')+label;
                buttons[i].setAttribute('aria-label',buttons[i].title);
            });
        }
        function setPanel(side,open){
            layout.classList.toggle('wf-hide-'+side,!open);
            if(open && compact)layout.classList.add('wf-hide-'+(side==='left'?'right':'left'));
            sync();
        }
        // Existing menu handlers toggle classes first; synchronize afterward.
        buttons.forEach((button,i)=>button.addEventListener('click',()=>{
            const side=i===0?'left':'right';
            setPanel(side,!layout.classList.contains('wf-hide-'+side));
        }));
        page.addEventListener('nexus-open-properties',()=>setPanel('right',true));
        // Drawer close controls sit outside panels, which are re-rendered by the editor.
        ['left','right'].forEach((side,i)=>{
            const close=document.createElement('button');
            close.type='button'; close.className='wf-mobile-close wf-mobile-close-'+side;
            close.textContent='\u00d7'; close.setAttribute('aria-label','Close '+(i===0?'Node Library':'Properties'));
            close.addEventListener('click',()=>{setPanel(side,false);buttons[i].focus();});
            layout.append(close);
        });
        const mq=window.matchMedia('(max-width: 1100px)');
        function resize(){
            if(!layout.clientWidth)return;
            const next=mq.matches || layout.clientWidth<900;
            if(next===compact)return;
            compact=next;
            layout.classList.toggle('wf-responsive-compact',next);
            layout.classList.toggle('wf-hide-left',next);
            layout.classList.toggle('wf-hide-right',next);
            sync();
        }
        new ResizeObserver(resize).observe(layout);
        mq.addEventListener('change',resize);
        page.addEventListener('keydown',e=>{
            if(e.key==='Escape' && compact){setPanel('left',false);setPanel('right',false);}
        });
        resize();sync();
    }
    if(document.readyState==='loading')document.addEventListener('DOMContentLoaded',initResponsiveWorkflow);
    else initResponsiveWorkflow();
})();


// NEXUS_SMALL_EDGE_CROSS_V1
(() => {
    const page = document.getElementById('workflow-builder-page');
    if (!page) return;

    const percent = page.querySelector('.wf-view-percent');
    if (!percent) return;

    function updateCrossVisibility() {
        const zoom = parseFloat(percent.textContent);
        page.classList.toggle('wf-show-edge-cross', zoom >= 100);
    }

    new MutationObserver(updateCrossVisibility).observe(
        percent, {
            childList: true,
            characterData: true,
            subtree: true
        }
    );

    updateCrossVisibility();
})();


// NEXUS_CLOSE_RUN_RESULT_V1
(() => {
    const page = document.getElementById('workflow-builder-page');
    if (!page) return;

    function addCloseButton() {
        page.querySelectorAll('.wf-run-result').forEach(panel => {
            if (panel.classList.contains('wf-monitor-panel')) return;

            const heading = panel.querySelector('h3');
            if (!heading || panel.querySelector('.wf-result-close')) return;

            const button = document.createElement('button');
            button.type = 'button';
            button.className = 'wf-result-close';
            button.textContent = '\u00D7';
            button.title = 'Close execution result';
            button.setAttribute('aria-label', button.title);

            heading.style.display = 'flex';
            heading.style.alignItems = 'center';
            heading.style.justifyContent = 'space-between';

            Object.assign(button.style, {
                background: 'transparent',
                color: 'inherit',
                border: '1px solid #64748b',
                borderRadius: '7px',
                width: '32px',
                height: '32px',
                fontSize: '22px',
                cursor: 'pointer',
                padding: '0'
            });

            button.addEventListener('click', () => {
                panel.hidden = true;
                const monitor = page.querySelector('.wf-monitor-panel:not([hidden])');
                monitor?.querySelector('.wf-monitor-close')?.click();
                page.querySelector('#wf-canvas')?.scrollIntoView({
                    behavior: 'smooth',
                    block: 'start'
                });
            });

            heading.append(button);
        });
    }

    new MutationObserver(addCloseButton).observe(page, {
        childList: true,
        subtree: true
    });

    addCloseButton();
})();
