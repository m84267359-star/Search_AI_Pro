/* NEXUS_MAPPING_PANEL_V1 - Agentic Nexus */
(() => {
    'use strict';
    const el = (tag, text = '', cls = '') => {
        const x = document.createElement(tag); x.textContent = text;
        if (cls) x.className = cls; return x;
    };
    const fmt = v => typeof v === 'string' ? v : JSON.stringify(v, null, 2) ?? '';
    const normalize = v => {
        if (v && typeof v === 'object' && Object.hasOwn(v, 'answer')) v = v.answer;
        if (typeof v === 'string') { try { return JSON.parse(v); } catch {} }
        return v;
    };
    const dtype = v => v === null ? 'null' : Array.isArray(v) ? 'array' : typeof v;
    const lookup = (v, path) => {
        for (const key of path) {
            if (v === null || typeof v !== 'object' || !Object.hasOwn(v, key)) throw Error('Missing field: ' + key);
            v = v[key];
        }
        return v;
    };
    const preview = (v, data) => {
        if (typeof v !== 'string') return v;
        const pattern = /\{\{\s*input((?:\.[a-zA-Z0-9_]+)*)\s*\}\}/g;
        const matches = [...v.matchAll(pattern)];
        const resolve = m => lookup(data, m[1] ? m[1].slice(1).split('.') : []);
        if (matches.length === 1 && matches[0][0] === v) return resolve(matches[0]);
        return v.replace(pattern, (...args) => { const r = resolve(args); return typeof r === 'string' ? r : JSON.stringify(r); });
    };
    const btn = (label, fn) => {const b=el('button',label);b.type='button';b.onclick=fn;return b;};
    function viewer(parent, data, onField) {
        const tabs=el('div','','nexus-data-tabs'), content=el('div','','nexus-data-content');
        parent.append(tabs, content);
        function show(mode) {
            content.replaceChildren();
            [...tabs.children].forEach(b => b.setAttribute('aria-pressed', String(b.textContent===mode)));
            if (mode==='JSON') {content.append(el('pre',JSON.stringify(data,null,2) ?? 'No data'));return;}
            if (mode==='Table') {
                const rows=Array.isArray(data)?data:[data];
                const keys=[...new Set(rows.flatMap(r=>r && typeof r==='object'&&!Array.isArray(r)?Object.keys(r):['value']))].slice(0,50);
                const table=el('table'), head=el('tr'); keys.forEach(k=>head.append(el('th',k)));table.append(head);
                rows.slice(0,100).forEach(r=>{const tr=el('tr');keys.forEach(k=>tr.append(el('td',fmt(r && typeof r==='object'&&!Array.isArray(r)?r[k]:k==='value'?r:undefined))));table.append(tr);});content.append(table);return;
            }
            let count=0;
            function walk(value,path,depth) {
                if (++count>250 || depth>8) return;
                const row=el('div','','nexus-schema-row');row.style.paddingLeft=depth*12+'px';
                const expression='{{ input'+(path.length?'.'+path.join('.'):'')+' }}';
                row.append(el('strong',path.at(-1)??'input'),el('small',dtype(value)),el('span',fmt(value).slice(0,160)));
                if(onField && path.every(k=>/^[a-zA-Z0-9_]+$/.test(k))) {
                    row.draggable=true;row.tabIndex=0;row.title='Drag or click to select '+expression;
                    row.addEventListener('dragstart',e=>{e.dataTransfer.setData('application/x-nexus-expression',expression);e.dataTransfer.effectAllowed='copy';});
                    row.onclick=()=>onField(expression);row.onkeydown=e=>{if(e.key==='Enter'){e.preventDefault();onField(expression);}};
                }
                content.append(row);
                if(value!==null&&typeof value==='object') Object.entries(value).slice(0,100).forEach(([k,v])=>walk(v,[...path,k],depth+1));
            }
            walk(data,[],0);
        }
        ['Schema','Table','JSON'].forEach(m=>tabs.append(btn(m,()=>show(m))));show('Schema');
    }
    function create(hooks) {
        const dialog=el('dialog','','nexus-node-editor');dialog.setAttribute('aria-label','Node configuration');document.body.append(dialog);
        let current=null,draft=null,parameters=null,epoch=0,running=false;
        function close(save) {
            if(!dialog.open||running)return;
            if(save){const invalid=parameters.querySelector(':invalid');if(invalid){invalid.reportValidity();return;}current.config=structuredClone(draft.config);}
            reset();hooks.onClose();
        }
        function reset(){epoch++;running=false;if(dialog.open)dialog.close();current=draft=parameters=null;dialog.replaceChildren();}
        dialog.addEventListener('cancel',e=>{e.preventDefault();close(false);});
        function open(id) {
            if(dialog.open)return;current=hooks.getNode(id);if(!current)return;
            draft=structuredClone(current);const ticket=++epoch;
            const header=el('div','','nexus-node-editor-header');header.append(el('h2',current.label));
            const apply=btn('Apply',()=>close(true));apply.className='primary';const cancel=btn('Cancel',()=>close(false));
            const grid=el('div','','nexus-node-editor-grid');
            function col(title){const c=el('section','','nexus-node-editor-column');c.append(el('h3',title));grid.append(c);return c;}
            const input=col('Input');parameters=col('Parameters');const output=col('Output');
            const incoming=hooks.getInputs(id),stale=hooks.isStale();
            let previous={},data,selectedExpression='',activeField=null;
            const selectedHint=el('p','Select a field or drag it into a parameter.','hint');
            function selectExpression(expr){selectedExpression=expr;selectedHint.textContent='Selected: '+expr;if(activeField)activeField(expr);}
            if(!incoming.length)input.append(el('p','No connected input.'));
            if(incoming.length>1)input.append(el('p','Multiple inputs are combined during a full Merge workflow run. Individual testing is disabled.'));
            for(const source of incoming){
                input.append(el('h4',source.label));let value;
                if(source.status==='completed'&&!stale){value=normalize(source.output);if(incoming.length===1)previous=source.output;input.append(el('p','Last execution output'));}
                else if(source.preview!==undefined){value=source.preview;if(incoming.length===1)previous={answer:value};input.append(el('p','Configured trigger input (preview)'));}
                else{input.append(el('p','Run the preceding nodes to see data.'));continue;}
                if(incoming.length===1)data=value;
                viewer(input,value,incoming.length===1?selectExpression:null);
            }
            input.append(selectedHint);hooks.renderConfig(draft,parameters);
            const source=parameters.querySelector('[data-nexus-source]'),args=parameters.querySelector('[data-nexus-arguments]'),tool=parameters.querySelector('[data-nexus-tool]');
            if(source&&args&&tool){
                const fields=el('div','','nexus-mapped-fields');parameters.append(fields);
                function rebuild(){
                    fields.replaceChildren();activeField=null;
                    if(source.value!=='mapping'||tool.value!=='calculate')return;
                    fields.append(el('h4','Map calculator parameters'),el('p','Use a fixed JSON value or an expression.','hint'));
                    const raw=args.closest('label');
                    const sync=(key,value)=>{draft.config.arguments={...draft.config.arguments,[key]:value};args.value=JSON.stringify(draft.config.arguments,null,2);args.dispatchEvent(new Event('input',{bubbles:true}));};
                    for(const key of ['a','b','operation']){
                        const row=el('div','','nexus-map-field');row.append(el('label',key));
                        const value=draft.config.arguments?.[key]??(key==='operation'?'add':0);
                        const mode=el('select');for(const m of ['Fixed','Expression']){const o=el('option',m);o.value=m;mode.append(o);}
                        mode.value=typeof value==='string'&&value.includes('{{')?'Expression':'Fixed';
                        const field=el('input');field.type='text';field.value=mode.value==='Expression'?String(value):JSON.stringify(value);
                        const result=el('small','','nexus-map-preview');
                        function update(){try{const v=mode.value==='Expression'?field.value:JSON.parse(field.value);if(mode.value==='Expression'&&!/^\{\{\s*input(?:\.[a-zA-Z0-9_]+)*\s*\}\}$/.test(v))throw Error('Use an input field expression');sync(key,v);field.setCustomValidity('');try{result.textContent='Resolved: '+fmt(preview(v,data));}catch(e){result.textContent=e.message;}}catch(e){field.setCustomValidity('Invalid value or expression');result.textContent=e.message;}}
                        function assign(expr){mode.value='Expression';field.value=expr;update();}
                        field.onfocus=()=>{activeField=assign;};field.oninput=update;
                        mode.onchange=()=>{field.value=mode.value==='Expression'?'{{ input.'+key+' }}':JSON.stringify(key==='operation'?'add':0);update();};
                        field.ondragover=e=>{if(e.dataTransfer.types.includes('application/x-nexus-expression'))e.preventDefault();};
                        field.ondrop=e=>{const expr=e.dataTransfer.getData('application/x-nexus-expression');if(expr){e.preventDefault();assign(expr);}};
                        row.append(mode,field,btn('Use selected field',()=>{if(selectedExpression)assign(selectedExpression);}),result);fields.append(row);update();
                    }
                    if(raw)raw.open=false;
                }
                source.addEventListener('change',rebuild);tool.addEventListener('change',rebuild);args.addEventListener('change',rebuild);rebuild();
            }
            function display(step,label){output.replaceChildren(el('h3','Output'),el('p',label));if(step?.error)output.append(el('p',step.error));else if(step){viewer(output,normalize(step.output));const link=hooks.documentLink(step.output);if(link)output.append(link);}else output.append(el('p','No execution output yet.'));}
            const step=hooks.getOutput(id);display(step,step?(stale?'Previous run (stale)':'Last execution: '+step.status):'Run or test the node.');
            const supported=['trigger','mcp','end','condition','switch','filter','edit_fields','json_parser','sort','agent','search'].includes(current.node_type);
            const test=btn('Execute Node',async()=>{
                if(running)return;
                const invalid=parameters.querySelector(':invalid');if(invalid){invalid.reportValidity();return;}
                if(incoming.length>1)return;
                if(current.node_type!=='trigger'&&data===undefined&&current.node_type!=='search'&&!(current.node_type==='agent'&&['none','trigger'].includes(draft.config.input_source))&&(current.node_type==='end'||draft.config.input_source!=='manual')){display({error:'Run preceding nodes or configure trigger input.'},'Test blocked');return;}
                running=true;test.disabled=apply.disabled=cancel.disabled=true;parameters.inert=true;display(null,'Executing selected node...');
                try{const result=await hooks.testNode(draft,previous);if(epoch===ticket)display(result,'Node test: '+result.status);}
                catch(e){if(epoch===ticket)display({error:e.message},'Node test failed');}
                finally{if(epoch===ticket){running=false;test.disabled=apply.disabled=cancel.disabled=false;parameters.inert=false;}}
            });
            test.disabled=!supported||incoming.length>1;test.title=supported?'Test only this node; does not save or run the workflow':'Execution not enabled for this node';
            header.append(test,apply,cancel);dialog.replaceChildren(header,grid);dialog.showModal();
        }
        return {open,reset};
    }
    window.NexusNodeEditor=Object.freeze({create});
})();
