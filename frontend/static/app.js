const $=id=>document.getElementById(id);const csrf=document.querySelector('meta[name="csrf-token"]').content;
let chatId=null,registerMode=false,busy=false,settings=null,docs=[];
// NEXUS_FRONTEND_PERFORMANCE_V1
let toastTimer;
function toast(msg){clearTimeout(toastTimer);$('toast').textContent=msg;$('toast').style.display='block';toastTimer=setTimeout(()=>$('toast').style.display='none',3500)}
async function api(url,opts={}){const r=await fetch(url,{credentials:'same-origin',...opts,headers:{'X-CSRF-Token':csrf,...(opts.body instanceof FormData?{}:{'Content-Type':'application/json'}),...(opts.headers||{})}});let d=await r.json().catch(()=>({error:'Unexpected response'}));if(!r.ok)throw Error(d.error||'Request failed');return d}
const json=(method,body)=>({method,body:JSON.stringify(body)});

// PERSISTENT_PAGE_NAVIGATION_V1

const workspacePages = [
    'chat', 'documents', 'usage', 'settings',
    'admin', 'github', 'agents', 'mcp', 'scheduler', 'website-testing', 'workflow-builder', 'jobs', 'code-studio'
];

function saveWorkspacePage(name) {

    const url = new URL(window.location.href);

    url.searchParams.set('page', name);

    if (name === 'chat' && chatId) {
        url.searchParams.set('chat', String(chatId));
    } else {
        url.searchParams.delete('chat');
    }

    window.history.replaceState(null, '', url);
}

async function restoreWorkspacePage() {

    const params = new URLSearchParams(
        window.location.search
    );

    let page = params.get('page') || 'chat';

    if (!workspacePages.includes(page)) {
        page = 'chat';
    }

    if (page === 'admin' && $('admin-tab').hidden) {
        page = 'chat';
    }

    const savedChat = params.get('chat');

    if (page === 'chat' && savedChat &&
        /^[0-9]+$/.test(savedChat)) {

        try {
            await openChat(savedChat);
            return;
        } catch (error) {
            chatId = null;
        }
    }

    if (page === 'chat') {
        showPage('chat');
        return;
    }

    const tab = $(page + '-tab');

    if (tab && !tab.hidden) {
        tab.click();
    } else {
        showPage('chat');
    }
}

function showPage(name){saveWorkspacePage(name);for(const p of ['chat','documents','usage','settings','admin','github','agents','mcp','scheduler','website-testing','workflow-builder','jobs','code-studio'])$(p+'-page').hidden=p!==name;$('page-title').textContent=({chat:'AI Workspace',documents:'Document intelligence',usage:'Usage dashboard',settings:'Settings',admin:'Admin dashboard',github:'GitHub Repository',agents:'AI Agents',mcp:'MCP Tools',scheduler:'Workflow Scheduler','workflow-builder':'Workflow Builder','website-testing':'Website Testing',jobs:'Job Agent','code-studio':'Code Studio'})[name];document.querySelector('.sidebar').classList.remove('open');document.querySelectorAll('.side-bottom button').forEach(b=>b.classList.toggle('workspace-active',b.id===name+'-tab'))}
// NEXUS_WELCOME_V1
$('nx-continue').addEventListener('click',()=>{ $('auth').dataset.nxStage='login'; $('email').focus(); });
// NEXUS_STARTUP_PARALLEL_V24
async function init(){const me=await api('/api/me');if(me.owner_auth_required){window.location.replace('/auth/owner');return false;}const ownerLink=$('nexus-owner-settings');if(ownerLink)ownerLink.hidden=!me.owner_settings;$('auth').hidden=me.authenticated;$('auth').dataset.nxStage="welcome";$('workspace').hidden=!me.authenticated;if(!me.authenticated)return;$('user-email').textContent=me.email;$('admin-tab').hidden=!me.admin;await Promise.all([(async()=>{settings=await api('/api/settings');$('model').innerHTML=settings.models.map(m=>`<option value="${m}">${m}</option>`).join('');$('model').value=settings.model;initChatModelSelector(settings);$('theme').value=settings.theme;$('instructions').value=settings.instructions;applyTheme(settings.theme)})(),refreshChats(),refreshDocs()]);await restoreWorkspacePage()}
$('toggle-auth').onclick=()=>{registerMode=!registerMode;$('auth-title').textContent=registerMode?'Create your account':'Welcome back';$('auth-submit').textContent=registerMode?'Register':'Sign in';$('toggle-auth').textContent=registerMode?'Already registered? Sign in':'Create an account';$('auth-error').textContent=''};
$('auth-form').onsubmit=async e=>{e.preventDefault();try{await api(registerMode?'/api/register':'/api/login',json('POST',{email:$('email').value,password:$('password').value}));$('password').value='';chatId=null;window.history.replaceState(null,'',window.location.pathname);if(await init()===false)return;await newChat()}catch(err){$('auth-error').textContent=err.message}};
$('logout').onclick=async()=>{await api('/api/logout',json('POST',{}));chatId=null;window.history.replaceState(null,'',window.location.pathname);$('messages').replaceChildren();$('auth').dataset.nxStage='welcome';await init()};
let chatSearchTimer, chatListVersion=0, chatListController;
async function refreshChats(){clearTimeout(chatSearchTimer);const version=++chatListVersion;chatListController?.abort();const controller=new AbortController();chatListController=controller;const query=$('chat-filter').value;let chats;try{chats=await api('/api/chats?q='+encodeURIComponent(query),{signal:controller.signal});}catch(e){if(controller.signal.aborted||version!==chatListVersion)return;throw e;}finally{if(chatListController===controller)chatListController=null;}if(version!==chatListVersion||query!==$('chat-filter').value||$('workspace').hidden)return;const list=$('chat-list');const fragment=document.createDocumentFragment();let previousGroup=null;for(const c of chats){const group=historyDateGroup(c.updated_at||c.created_at);if(group!==previousGroup){const heading=document.createElement('div');heading.className='history-date';heading.textContent=group;fragment.append(heading);previousGroup=group;}const row=document.createElement('div');row.className='chat-item'+(chatId===c.id?' active':'');const open=document.createElement('button');open.className='chat-open';open.textContent='▤ '+c.title;open.onclick=()=>openChat(c.id);const rename=document.createElement('button');rename.className='chat-action';rename.textContent='✎';rename.title='Rename';rename.onclick=async()=>{const title=prompt('Rename conversation:',c.title);if(title===null)return;try{await api('/api/chats/'+c.id,json('PATCH',{title}));refreshChats()}catch(e){toast(e.message)}};const del=document.createElement('button');del.className='chat-action';del.textContent='×';del.title='Delete';del.onclick=async()=>{if(!confirm('Delete this chat?'))return;await api('/api/chats/'+c.id,{method:'DELETE'});if(chatId===c.id){chatId=null;$('messages').replaceChildren()}refreshChats()};row.append(open,rename,del);fragment.append(row)}list.replaceChildren(fragment);}
$('chat-filter').oninput=()=>{clearTimeout(chatSearchTimer);++chatListVersion;chatListController?.abort();chatSearchTimer=setTimeout(()=>refreshChats().catch(e=>toast(e.message)),300);};
$('logout').addEventListener('click',()=>{clearTimeout(chatSearchTimer);++chatListVersion;chatListController?.abort();});
function emptyChat(){const e=document.createElement('div');e.className='empty';e.innerHTML='<div class="sparkle">✦</div><h1>What can I help you discover?</h1><p>Ask anything, search the web, or analyze a document.</p>';return e}
async function newChat(){if(busy)return;chatId=null;$('messages').replaceChildren(emptyChat());showPage('chat');refreshChats()}
$('new-chat').onclick=()=>newChat().catch(e=>toast(e.message));

// NEXUS_CHAT_RENDERING_V12

let nxChatScrollFrame = null;

function nxQueueChatScroll() {
    if (nxChatScrollFrame !== null) return;

    nxChatScrollFrame = requestAnimationFrame(() => {
        nxChatScrollFrame = null;

        const messages = $('messages');

        if (messages && messages.isConnected) {
            messages.scrollTop = messages.scrollHeight;
        }
    });
}

function addMessage(role,text,sources=[]){const div=document.createElement('div');div.className='message '+role;const label=document.createElement('div');label.className='role';label.textContent=role==='user'?'YOU':'✦ SEARCH AI';const content=document.createElement('div');content.className='message-content';if(role==='assistant'){renderMarkdown(content,text)}else{content.textContent=text;}div.append(label,content);if(role==='assistant'){const links=document.createElement('div');links.className='sources';for(const s of sources){if(!/^https?:\/\//.test(s.url))continue;const a=document.createElement('a');a.href=s.url;a.target='_blank';a.rel='noopener noreferrer';a.textContent=s.title||s.url;links.append(a)}div.append(links);const copy=document.createElement('button');copy.className='copy';copy.textContent='Copy';copy.onclick=()=>navigator.clipboard.writeText(content.dataset.raw||content.textContent).then(()=>toast('Copied'));div.append(copy)}$('messages').append(div);nxQueueChatScroll();return {content,div}}
async function openChat(id){chatId=id;const d=await api('/api/chats/'+id);$('messages').replaceChildren();if(!d.messages.length)$('messages').append(emptyChat());else for(const m of d.messages)addMessage(m.role,m.content,m.sources);showPage('chat');refreshChats()}
function parseSSE(raw,onEvent){const blocks=raw.replace(/\r/g,'').split('\n\n');for(const block of blocks){if(!block.trim())continue;let event='message',data='';for(const line of block.split('\n')){if(line.startsWith('event:'))event=line.slice(6).trim();if(line.startsWith('data:'))data+=line.slice(5).trim()}if(data){try{onEvent(event,JSON.parse(data))}catch(e){console.warn('Invalid SSE payload',e)}}}}
// STOP_GENERATION_V1
let generationController = null;


// STREAM_RENDER_OPTIMIZATION_V1
const streamRenderQueue = new Map();

function flushStreamRender(element) {
    const state = streamRenderQueue.get(element);
    if (!state) return;
    clearTimeout(state.timer);
    streamRenderQueue.delete(element);
    if (!element.isConnected) return;
    renderMarkdown(element, state.text);
    const messages = $('messages');
    nxQueueChatScroll();
}

function queueStreamRender(element, delta) {
    let state = streamRenderQueue.get(element);

    if (state) {
        state.text += delta;
        return;
    }

    state = {
        text: (element.dataset.raw || '') + delta,
        timer: null
    };

    streamRenderQueue.set(element, state);
    state.timer = setTimeout(
        () => flushStreamRender(element), 50
    );
}

async function send(){if(busy)return;const text=$('prompt').value.trim()||(pendingImageData?'Describe this image.':'');if(!text)return;busy=true;$('chat-model').disabled=true;
generationController = new AbortController();
setGenerating(true);let retryInfo=null,retryOut=null,retryFailed=false;try{if(!chatId){const d=await api('/api/chats',json('POST',{}));chatId=d.id;}if($('messages').querySelector('.empty'))$('messages').replaceChildren();addMessage('user',text);$('prompt').value='';const out=addMessage('assistant','');retryOut=out;retryInfo={chat:chatId,text,model:$('chat-model').value,search:$('web-search').value,document:$('document-select').value};let raw='',done=false;const r=await fetch('/api/chats/'+chatId+'/stream',{signal:generationController.signal,method:'POST',headers:{'Content-Type':'application/json','X-CSRF-Token':csrf},body:JSON.stringify({message:text,image_data:pendingImageData,model:$('chat-model').value,search_mode:$('web-search').value,document_id:$('document-select').value||null})});if(!r.ok){const d=await r.json();throw Error(d.error||'Request failed')}clearPendingImage();const reader=r.body.getReader();const decoder=new TextDecoder();while(true){const {value,done:ended}=await reader.read();raw+=decoder.decode(value||new Uint8Array(),{stream:!ended});const cut=raw.lastIndexOf('\n\n');if(cut>=0){const completed=raw.slice(0,cut+2);raw=raw.slice(cut+2);parseSSE(completed,(event,d)=>{if(event==='delta'){queueStreamRender(out.content,d.text);}if(event==='error'){flushStreamRender(out.content);renderMarkdown(out.content,(out.content.dataset.raw||'')+'\n\nError: '+d.error);toast(d.error)}if(event==='done'){flushStreamRender(out.content);done=true;const links=document.createElement('div');links.className='sources';for(const s of d.sources||[]){if(!/^https?:\/\//.test(s.url))continue;const a=document.createElement('a');a.href=s.url;a.target='_blank';a.rel='noopener noreferrer';a.textContent=s.title||s.url;links.append(a)}out.div.append(links)}})}if(ended)break}flushStreamRender(out.content);if(!done){retryFailed=true;toast('Stream ended before completion');}await refreshChats()}catch(e){
    if(e.name === 'AbortError'){
        toast('Generation stopped');
    }else{
        retryFailed=true;toast(e.message);
    }
}finally{
    if(retryOut)flushStreamRender(retryOut.content);busy=false;$('chat-model').disabled=false;
    generationController=null;
    setGenerating(false);if(retryFailed&&retryInfo&&retryOut)attachRetry(retryOut.div,retryInfo);
}}
$('send').onclick=()=>{
    if(busy){
        stopGeneration();
    }else{
        send();
    }
};$('prompt').onkeydown=e=>{if(e.key==='Enter'&&!e.shiftKey){e.preventDefault();send()}};
document.querySelectorAll('[data-prompt]').forEach(b=>b.onclick=()=>{$('prompt').value=b.dataset.prompt;send()});
async function refreshDocs(){docs=await api('/api/documents');const sel=$('document-select');const selected=sel.value;sel.replaceChildren(new Option('General AI Chat',''),new Option('All my documents','all'));const list=$('document-list');list.replaceChildren();for(const d of docs){sel.add(new Option(d.name,d.id));const row=document.createElement('div');row.className='doc-row';const title=document.createElement('span');title.textContent='📄 '+d.name+' ('+d.chars+' characters)';const del=document.createElement('button');del.textContent='Delete';del.onclick=async()=>{if(!confirm('Delete document?'))return;await api('/api/documents/'+d.id,{method:'DELETE'});refreshDocs()};row.append(title,del);list.append(row)}sel.value=selected;if(!sel.value)sel.value=''}
$('upload-btn').onclick=async()=>{const f=$('upload').files[0];if(!f)return toast('Select a file');const body=new FormData();body.append('file',f);try{await api('/api/documents',{method:'POST',body});$('upload').value='';await refreshDocs();toast('Document uploaded')}catch(e){toast(e.message)}};
function statCard(label,value){const d=document.createElement('div');d.className='stat';const b=document.createElement('b');b.textContent=value;const s=document.createElement('span');s.textContent=label;d.append(b,s);return d}
$('usage-tab').onclick=async()=>{showPage('usage');try{const u=await api('/api/usage');const root=$('usage-stats');root.replaceChildren(statCard('AI requests',u.requests),statCard('Agent requests',u.agent_requests),statCard('Chat requests',u.requests-u.agent_requests),statCard('Your chats',u.chats),statCard('Input tokens',u.input_tokens),statCard('Output tokens (incl. reported thinking)',u.output_tokens),statCard('Estimated token cost','$'+Number(u.cost).toFixed(5)));for(const a of u.agent_usage||[]){root.append(statCard(a.agent_id+' agent requests',a.requests),statCard(a.agent_id+' agent tokens',a.input_tokens+a.output_tokens),statCard(a.agent_id+' thinking tokens',a.thinking_tokens??'Not reported'),statCard(a.agent_id+' estimated cost','$'+Number(a.cost).toFixed(5)));}}catch(e){toast(e.message)}};
$('admin-tab').onclick=async()=>{showPage('admin');try{const u=await api('/api/admin/stats');$('admin-stats').replaceChildren(statCard('Users',u.users),statCard('Chats',u.chats),statCard('Requests',u.requests),statCard('Estimated token cost','$'+Number(u.estimated_cost).toFixed(5)))}catch(e){toast(e.message)}};
$('documents-tab').onclick=()=>showPage('documents');$('settings-tab').onclick=()=>showPage('settings');

function applyTheme(theme) {
    theme = theme === 'light' ? 'light' : 'dark';

    document.body.classList.remove('light', 'dark');
    document.body.classList.add(theme);
    document.documentElement.style.colorScheme = theme;
}

$('theme').addEventListener('change', function () {
    applyTheme(this.value);
});

$('save-settings').onclick=async()=>{try{await api('/api/settings',json('PUT',{model:$('model').value,theme:$('theme').value,instructions:$('instructions').value}));applyTheme($('theme').value);toast('Settings saved')}catch(e){toast(e.message)}};
$('delete-all').onclick=async()=>{if(!confirm('Permanently delete all your conversations?'))return;await api('/api/chats',{method:'DELETE'});chatId=null;$('messages').replaceChildren(emptyChat());refreshChats();toast('Chats deleted')};
$('menu').onclick=()=>document.querySelector('.sidebar').classList.toggle('open');
$('voice').onclick=()=>{const Speech=window.SpeechRecognition||window.webkitSpeechRecognition;if(!Speech)return toast('Speech recognition is not available in this browser');const rec=new Speech();rec.lang=navigator.language||'en-US';rec.interimResults=false;rec.onresult=e=>{$('prompt').value=(($('prompt').value||'')+' '+e.results[0][0].transcript).trim()};rec.onerror=e=>toast('Microphone: '+e.error);rec.start()};
// Export link is exposed as a chat action in the header's title menu.
const exportBtn=document.createElement('button');exportBtn.textContent='↓ PDF';exportBtn.title='Export current conversation as PDF';exportBtn.onclick=()=>{if(!chatId)return toast('Open a conversation first');window.location.href='/api/chats/'+chatId+'/export.pdf'};document.querySelector('header').insertBefore(exportBtn,$('user-email'));
// NEXUS_SESSION_CHECK_V26
async function nxInitialSessionCheck(){
    const status = $('nx-session-status');
    const retry = $('nx-session-retry');
    retry.hidden = true;
    retry.disabled = true;
    status.textContent = 'Checking your session...';
    try {
        await init();
    } catch (error) {
        if ($('auth').dataset.nxStage === 'checking') {
            status.textContent = 'Unable to check your session. Please retry.';
            retry.hidden = false;
        } else {
            toast(error.message);
        }
    } finally {
        retry.disabled = false;
    }
}
$('nx-session-retry').addEventListener('click', nxInitialSessionCheck);
nxInitialSessionCheck();


// UI_UPGRADE_V2
(function () {
    function setupUI() {
        const sun = `<svg viewBox="0 0 24 24" fill="none"
        stroke="currentColor" stroke-width="1.8">
        <circle cx="12" cy="12" r="4"/>
        <path d="M12 2v3M12 19v3M2 12h3M19 12h3
        M5 5l2 2M17 17l2 2M5 19l2-2M17 7l-2 2"/>
        </svg>`;

        const moon = `<svg viewBox="0 0 24 24" fill="none"
        stroke="currentColor" stroke-width="1.8">
        <path d="M21 12.8A9 9 0 1 1 11.2 3
        A7 7 0 0 0 21 12.8Z"/>
        </svg>`;

        const eye = `<svg viewBox="0 0 24 24" fill="none"
        stroke="currentColor" stroke-width="1.8">
        <path d="M2 12s4-7 10-7 10 7 10 7
        -4 7-10 7-10-7-10-7Z"/>
        <circle cx="12" cy="12" r="3"/>
        </svg>`;

        const eyeOff = `<svg viewBox="0 0 24 24" fill="none"
        stroke="currentColor" stroke-width="1.8">
        <path d="M3 3l18 18M10 5h2c6 0 10 7 10 7
        a15 15 0 0 1-3 4M6 6C3 9 2 12 2 12
        s4 7 10 7a10 10 0 0 0 5-1"/>
        </svg>`;

        const email = document.getElementById("user-email");
        const themeSelect = document.getElementById("theme");

        if (email && !document.getElementById("quick-theme-toggle")) {
            const button = document.createElement("button");

            button.id = "quick-theme-toggle";
            button.type = "button";
            button.className = "ui-icon-button";
            button.style.verticalAlign = "middle";
            button.style.marginLeft = "12px";

            function updateIcon() {
                const light = document.body.classList.contains("light");

                button.innerHTML = light ? moon : sun;
                button.title = light ? "Dark mode" : "Light mode";
                button.setAttribute("aria-label", button.title);
            }

            email.insertAdjacentElement("afterend", button);
            updateIcon();

            button.onclick = async function () {
                const next = document.body.classList.contains("light")
                    ? "dark" : "light";

                applyTheme(next);

                if (themeSelect) {
                    themeSelect.value = next;
                }

                updateIcon();
                button.disabled = true;

                try {
                    const current = await api("/api/settings");

                    await api("/api/settings", json("PUT", {
                        model: current.model,
                        theme: next,
                        instructions: current.instructions
                    }));

                    settings.theme = next;

                } catch (error) {
                    console.error("Theme saving failed:", error);
                    button.title = "Theme applied but not saved";
                } finally {
                    button.disabled = false;
                }
            };

            new MutationObserver(updateIcon).observe(
                document.body,
                {
                    attributes: true,
                    attributeFilter: ["class"]
                }
            );

            if (themeSelect) {
                const label = themeSelect.closest("label");

                if (label) {
                    label.style.display = "none";
                } else {
                    themeSelect.style.display = "none";

                    document.querySelectorAll('label[for="theme"]')
                        .forEach(el => el.style.display = "none");
                }
            }
        }

        document.querySelectorAll('input[type="password"]')
            .forEach(function (password) {

                if (password.closest(".password-wrapper") ||
                    password.closest(".auth-password-wrap") ||
                    (password.id === "password" &&
                     document.getElementById("auth-password-toggle"))) return;

                const wrapper = document.createElement("div");
                wrapper.className = "password-wrapper";
                wrapper.style.position = "relative";
                wrapper.style.width = "100%";

                password.parentNode.insertBefore(wrapper, password);
                wrapper.appendChild(password);

                const toggle = document.createElement("button");

                toggle.type = "button";
                toggle.className = "password-toggle";
                toggle.innerHTML = eye;
                toggle.title = "Show password";
                toggle.setAttribute("aria-label", "Show password");

                Object.assign(toggle.style, {
                    position: "absolute",
                    right: "8px",
                    top: "50%",
                    transform: "translateY(-50%)",
                    width: "34px",
                    height: "34px",
                    padding: "6px",
                    border: "none",
                    background: "transparent",
                    color: "inherit",
                    cursor: "pointer"
                });

                password.style.paddingRight = "48px";

                toggle.onclick = function () {
                    const show = password.type === "password";

                    password.type = show ? "text" : "password";
                    toggle.innerHTML = show ? eyeOff : eye;
                    toggle.title = show ? "Hide password" : "Show password";
                    toggle.setAttribute("aria-label", toggle.title);
                };

                wrapper.appendChild(toggle);
            });
    }

    if (document.readyState === "loading") {
        document.addEventListener("DOMContentLoaded", setupUI);
    } else {
        setupUI();
    }
})();


// MARKDOWN_UPGRADE_V1

function renderMarkdown(element, text) {
    element.dataset.raw = text;
    element.classList.add('markdown-body');

    if (!window.marked || !window.DOMPurify) {
        element.textContent = text;
        return;
    }

    const html = marked.parse(text, {
        gfm: true,
        breaks: false
    });

    element.innerHTML = DOMPurify.sanitize(html, {
        ALLOWED_TAGS: [
            'p', 'h1', 'h2', 'h3', 'h4', 'h5', 'h6',
            'strong', 'em', 'del', 'ul', 'ol', 'li',
            'blockquote', 'pre', 'code', 'a', 'hr',
            'br', 'table', 'thead', 'tbody', 'tr',
            'th', 'td'
        , 'span', 'div'],
        ALLOWED_ATTR: ['href', 'title', 'class', 'start'],
        ALLOW_DATA_ATTR: false
    });

    element.querySelectorAll('a').forEach(link => {
        if (!/^https?:\/\//i.test(link.getAttribute('href') || '')) {
            link.removeAttribute('href');
        }
        link.target = '_blank';
        link.rel = 'noopener noreferrer';
    });

    element.querySelectorAll('table').forEach(table => {
        const wrapper = document.createElement('div');
        wrapper.className = 'markdown-table';

        table.replaceWith(wrapper);
        wrapper.appendChild(table);
    });

    element.querySelectorAll('pre').forEach(pre => {
        const code = pre.querySelector('code');

        if (!code) return;

        const originalCode = code.textContent;

        const languageClass = [...code.classList].find(
            name => name.startsWith('language-')
        );

        const language = languageClass
            ? languageClass.replace('language-', '')
            : 'code';

        code.textContent = originalCode;

        nxHighlightCode(code, originalCode, element);

        const wrapper = document.createElement('div');
        wrapper.className = 'code-wrapper';

        const header = document.createElement('div');
        header.className = 'code-header';

        const label = document.createElement('span');
        label.textContent = language;

        const copy = document.createElement('button');
        copy.type = 'button';
        copy.className = 'copy-code';
        copy.textContent = 'Copy code';

        copy.onclick = async () => {
            try {
                await navigator.clipboard.writeText(originalCode);
                copy.textContent = 'Copied!';

                setTimeout(() => {
                    copy.textContent = 'Copy code';
                }, 2000);

            } catch (error) {
                toast('Unable to copy code');
            }
        };

        header.append(label, copy);

        pre.replaceWith(wrapper);
        wrapper.append(header, pre);
    });
}


let originalSendHTML = null;

function setGenerating(active){
    const button = $('send');

    if(originalSendHTML === null){
        originalSendHTML = button.innerHTML;
    }

    button.disabled = false;
    button.type = 'button';

    if(active){
        button.innerHTML = `
            <svg width="20" height="20"
                 viewBox="0 0 24 24">
                <rect x="5" y="5"
                      width="14" height="14"
                      rx="2" fill="currentColor"/>
            </svg>
        `;

        button.title = 'Stop generating';
        button.setAttribute(
            'aria-label', 'Stop generating'
        );

        button.classList.add('generating');
    }else{
        button.innerHTML = originalSendHTML;
        button.title = 'Send message';

        button.setAttribute(
            'aria-label', 'Send message'
        );

        button.classList.remove('generating');
    }
}

function stopGeneration(){
    if(generationController){
        generationController.abort();
    }
}


// TEXT_TO_SPEECH_V1

(function () {

    if (!('speechSynthesis' in window)) return;

    let activeButton = null;

    function resetSpeech() {
        if (activeButton) {
            activeButton.textContent = '\uD83D\uDD0A Read aloud';
            activeButton = null;
        }
    }

    function addSpeechButtons() {

        document.querySelectorAll(
            '.message.assistant'
        ).forEach(message => {

            if (message.querySelector('.speech-btn')) return;

            const content = message.querySelector(
                '.message-content'
            );

            if (!content) return;

            const button = document.createElement('button');

            button.type = 'button';
            button.className = 'speech-btn';
            button.textContent = '\uD83D\uDD0A Read aloud';
            button.title = 'Listen to AI response';

            button.onclick = function () {

                if (activeButton === button) {
                    speechSynthesis.cancel();
                    resetSpeech();
                    return;
                }

                if (busy) {
                    toast('Please wait for the response');
                    return;
                }

                speechSynthesis.cancel();
                resetSpeech();

                const text = content.innerText.trim();

                if (!text) return;

                const speech = new SpeechSynthesisUtterance(text);

                speech.lang = 'en-IN';
                speech.rate = 1;
                speech.pitch = 1;
                speech.volume = 1;

                activeButton = button;
                button.textContent = '\u23F9 Stop reading';

                speech.onend = speech.onerror = () => {
                    if (activeButton === button) {
                        resetSpeech();
                    }
                };

                speechSynthesis.speak(speech);
            };

            message.appendChild(button);
        });
    }

    const observer = new MutationObserver(addSpeechButtons);

    observer.observe(
        document.getElementById('messages'),
        {
            childList: true
        }
    );

    addSpeechButtons();

    window.addEventListener('beforeunload', () => {
        speechSynthesis.cancel();
    });

})();


// KATEX_UPGRADE_V1

(function () {

    if (!window.marked) return;

    function escapeMath(text) {
        return text.replace(/&/g, '&amp;')
                   .replace(/</g, '&lt;')
                   .replace(/>/g, '&gt;');
    }

    marked.use({
        extensions: [
            {
                name: 'displayMath',
                level: 'block',

                tokenizer(src) {
                    const match = src.match(
                        /^(?:\$\$([\s\S]+?)\$\$|\\\[([\s\S]+?)\\\])/
                    );

                    if (match) {
                        return {
                            type: 'displayMath',
                            raw: match[0],
                            text: match[1] ?? match[2]
                        };
                    }
                },

                renderer(token) {
                    return '<div class="math-display-source">' +
                        escapeMath(token.text) +
                        '</div>';
                }
            },

            {
                name: 'inlineMath',
                level: 'inline',

                start(src) {
                    return src.search(/\$|\\\(/);
                },

                tokenizer(src) {
                    const match = src.match(
                        /^(?:\$\$([\s\S]+?)\$\$|\\\[([\s\S]+?)\\\]|\\\(([\s\S]+?)\\\)|\$(?!\$|\s)([^$\n]+?)\$)/
                    );

                    if (match) {
                        return {
                            type: 'inlineMath',
                            raw: match[0],
                            text: match[1] ?? match[2] ??
                                  match[3] ?? match[4],
                            display: match[1] !== undefined ||
                                     match[2] !== undefined
                        };
                    }
                },

                renderer(token) {
                    const cls = token.display
                        ? 'math-display-source'
                        : 'math-inline-source';

                    return '<span class="' + cls + '">' +
                        escapeMath(token.text) +
                        '</span>';
                }
            }
        ]
    });

    // NEXUS_KATEX_LAZY_V25_2
    let mathReady = null;
    let mathStyles = null;

    function loadMathStyles() {
        if (mathStyles) return mathStyles;
        mathStyles = new Promise((resolve, reject) => {
            const link = document.createElement('link');
            link.rel = 'stylesheet';
            link.href = '/static/vendor/katex/katex.min.css';
            link.onload = resolve;
            link.onerror = () => {
                link.remove();
                reject(new Error('KaTeX stylesheet unavailable'));
            };
            document.head.append(link);
        }).catch(error => { mathStyles = null; throw error; });
        return mathStyles;
    }

    function loadMathLibrary() {
        if (!mathReady) {
            mathReady = Promise.all([
                loadMathStyles(),
                nxLoadLibrary('katex', '/static/vendor/katex/katex.min.js',
                    () => typeof window.katex?.render === 'function')
            ]).catch(error => { mathReady = null; throw error; });
        }
        return mathReady;
    }

    const originalRenderMarkdown = renderMarkdown;

    renderMarkdown = function(element, text) {

        originalRenderMarkdown(element, text);

        const formulas = Array.from(element.querySelectorAll(
            '.math-display-source, .math-inline-source'
        ), node => ({node, formula: node.textContent}));
        if (!formulas.length) return;

        loadMathLibrary().then(() => {
        formulas.forEach(({node, formula}) => {
            if (!element.contains(node) || node.textContent !== formula ||
                node.dataset.nxMathRendered === 'true') return;

            try {
                katex.render(formula, node, {
                    displayMode: node.classList.contains(
                        'math-display-source'
                    ),
                    throwOnError: false,
                    trust: false,
                    maxExpand: 1000,
                    maxSize: 20
                });

                node.dataset.nxMathRendered = 'true';
            } catch (error) {
                console.warn('Math rendering failed:', error);
            }
        });
        }).catch(error => console.warn('KaTeX loading failed:', error));
    };

})();



// NEXUS_HIGHLIGHT_LAZY_V25_3
let nxHighlightReady = null;
let nxHighlightStyles = null;
function nxLoadHighlightStyles() {
    if (!nxHighlightStyles) {
        nxHighlightStyles = new Promise((resolve, reject) => {
            const link = document.createElement('link');
            link.rel = 'stylesheet';
            link.href = '/static/vendor/github-dark.min.css';
            link.onload = resolve;
            link.onerror = () => {
                link.remove();
                reject(new Error('Highlight stylesheet unavailable'));
            };
            document.head.append(link);
        }).catch(error => { nxHighlightStyles = null; throw error; });
    }
    return nxHighlightStyles;
}
function nxHighlightCode(code, originalCode, element) {
    if (!nxHighlightReady) {
        nxHighlightReady = Promise.all([
            nxLoadHighlightStyles(),
            nxLoadLibrary('highlight', '/static/vendor/highlight.min.js',
                () => typeof window.hljs?.highlightElement === 'function')
        ]).catch(error => { nxHighlightReady = null; throw error; });
    }
    nxHighlightReady.then(() => {
        if (!element.contains(code) || code.textContent !== originalCode ||
            code.dataset.highlighted) return;
        try { window.hljs.highlightElement(code); }
        catch (error) { console.warn('Code highlighting failed:', error); }
    }).catch(error => console.warn('Highlight loading failed:', error));
}

// NEXUS_LAZY_LIBRARIES_V9

const nxLibraryRequests = new Map();

function nxLoadLibrary(name, url, ready) {
    if (ready()) return Promise.resolve();

    if (nxLibraryRequests.has(name)) {
        return nxLibraryRequests.get(name);
    }

    const request = new Promise((resolve, reject) => {
        const script = document.createElement('script');

        script.src = url;
        script.async = true;

        script.onload = () => {
            if (ready()) {
                resolve();
            } else {
                script.remove();
                reject(new Error(name + ' initialization failed'));
            }
        };

        script.onerror = () => {
            script.remove();
            reject(new Error(name + ' could not load'));
        };

        document.head.append(script);
    }).catch(error => {
        nxLibraryRequests.delete(name);
        throw error;
    });

    nxLibraryRequests.set(name, request);

    return request;
}

let nxMermaidReady = null;

function nxLoadMermaid() {
    if (!nxMermaidReady) {
        nxMermaidReady = nxLoadLibrary(
            'Mermaid',
            '/static/vendor/mermaid/mermaid.min.js',
            () => !!window.mermaid?.render
        ).then(() => {
            nxConfigureMermaid();
        }).catch(error => {
            nxMermaidReady = null;
            throw error;
        });
    }

    return nxMermaidReady;
}

function nxLoadPlotly() {
    return nxLoadLibrary(
        'Plotly',
        '/static/vendor/plotly.min.js',
        () => !!window.Plotly?.react
    );
}

// MERMAID_UPGRADE_V1

(function () {

    if (!window.DOMPurify) {
        console.warn('DOMPurify unavailable');
        return;
    }

    window.nxConfigureMermaid = function () {
    mermaid.initialize({
        startOnLoad: false,
        securityLevel: 'strict',
        
// MERMAID_COLOR_V2
theme: 'base',

themeVariables: {
    primaryColor: '#dcfce7',
    primaryTextColor: '#14532d',
    primaryBorderColor: '#16a34a',

    secondaryColor: '#dbeafe',
    secondaryTextColor: '#1e40af',
    secondaryBorderColor: '#2563eb',

    tertiaryColor: '#ede9fe',
    tertiaryTextColor: '#5b21b6',
    tertiaryBorderColor: '#8b5cf6',

    lineColor: '#64748b',
    background: '#f8fafc',
    mainBkg: '#dcfce7',
    nodeBorder: '#16a34a',
    clusterBkg: '#f0fdf4',
    clusterBorder: '#86efac',

    fontFamily: 'Arial, sans-serif',
    fontSize: '15px'
},

        maxTextSize: 10000,
        maxEdges: 100,
        flowchart: {
            htmlLabels: false,
            curve: 'basis',
            nodeSpacing: 45,
            rankSpacing: 55,
            useMaxWidth: true
        }
    });
    };

    let diagramCounter = 0;
    const timers = new WeakMap();

    async function renderDiagrams(element) {

        if (!element.isConnected) return;

        const blocks = element.querySelectorAll(
            'pre code.language-mermaid'
        );

        for (const code of blocks) {

            if (!code.isConnected) continue;

            
const source = code.textContent.trim()
    .replace(/<\/?(?:b|strong|i|em|u)>/gi, '');


            if (!source || source.length > 10000) continue;

            // Block diagram configuration overrides.
            if (/%%\{|^\s*---/m.test(source)) continue;

            const wrapper = code.closest('.code-wrapper')
                || code.closest('pre');

            if (!wrapper) continue;

            try {

                const id = 'diagram-' + (++diagramCounter);

                await nxLoadMermaid();
                if (!wrapper.isConnected) continue;
                const result = await mermaid.render(
                    id,
                    source
                );

                if (!wrapper.isConnected) continue;

                const diagram = document.createElement('div');

                diagram.className = 'mermaid-diagram';

                diagram.innerHTML = DOMPurify.sanitize(
                    result.svg,
                    {
                        USE_PROFILES: {
                            svg: true,
                            svgFilters: true
                        },
                        FORBID_TAGS: [
                            'script',
                            'foreignObject',
                            'a',
                            'image'
                        ],
                        FORBID_ATTR: [
                            'href',
                            'xlink:href'
                        ]
                    }
                );

                const button = document.createElement('button');

                button.type = 'button';
                button.className = 'diagram-copy';
                button.textContent = 'Copy diagram code';

                button.onclick = () => {
                    navigator.clipboard.writeText(source)
                        .then(() => toast('Diagram code copied'))
                        .catch(() => toast('Copy failed'));
                };

                diagram.appendChild(button);

                wrapper.replaceWith(diagram);

            } catch (error) {

                // Preserve original code if rendering fails.
                console.warn('Diagram rendering failed', error);
            }
        }
    }

    const previousRender = renderMarkdown;

    renderMarkdown = function(element, text) {

        previousRender(element, text);

        clearTimeout(timers.get(element));

        timers.set(element, setTimeout(() => {

            renderDiagrams(element);

        }, 800));
    };

})();


// SEARCH_AI_LOGO_V1

(function () {

    const header = document.querySelector('header');

    if (!header) return;

    const logo = document.createElement('img');

    logo.src = '/static/images/search-ai-logo.webp';
    logo.alt = 'Agentic Nexus';
    logo.title = 'Agentic Nexus';
    logo.className = 'search-ai-brand-logo';

    header.prepend(logo);

})();


// COPY_PROMPT_V1

(function () {

    function addCopyPromptButtons() {

        document.querySelectorAll(
            '.message.user'
        ).forEach(message => {

            if (message.querySelector('.copy-prompt-btn')) {
                return;
            }

            const content = message.querySelector(
                '.message-content'
            ) || message.children[1];

            if (!content) return;

            const button = document.createElement('button');

            button.type = 'button';
            button.className = 'copy-prompt-btn';
            button.title = 'Copy prompt';
            button.setAttribute('aria-label', 'Copy prompt');

            const copyIcon = `
                <svg width="15" height="15"
                     viewBox="0 0 24 24"
                     fill="none"
                     stroke="currentColor"
                     stroke-width="1.8">
                    <rect x="8" y="8" width="12"
                          height="12" rx="2"/>
                    <path d="M16 8V5a2 2 0 0 0-2-2H5
                             a2 2 0 0 0-2 2v9
                             a2 2 0 0 0 2 2h3"/>
                </svg>
                <span>Copy prompt</span>
            `;

            button.innerHTML = copyIcon;

            button.onclick = async function () {

                try {

                    const text = content.dataset.raw
                        ?? content.textContent;

                    await navigator.clipboard.writeText(text);

                    button.textContent = '\u2713 Copied';
                    button.classList.add('copied');

                    toast('Prompt copied successfully');

                    setTimeout(() => {
                        button.innerHTML = copyIcon;
                        button.classList.remove('copied');
                    }, 1500);

                } catch (error) {

                    toast('Unable to copy prompt');

                }
            };

            message.appendChild(button);

        });
    }

    const messages = document.getElementById('messages');

    if (!messages) return;

    const observer = new MutationObserver(
        addCopyPromptButtons
    );

    observer.observe(messages, {
        childList: true
    });

    addCopyPromptButtons();

})();

// CHAT_MODEL_SELECTOR_V1
function initChatModelSelector(config){
    let select = document.getElementById('chat-model');
    if(!select){
        select=document.createElement('select');
        select.id='chat-model';
        select.setAttribute('aria-label','AI model for this message');
        select.title='AI model for this message';
        document.querySelector('.composer-tools').append(select);
    }
    const labels={auto:'Auto - Token Efficient'};
    select.replaceChildren();
    for(const model of config.models){
        const option=document.createElement('option');
        option.value=model;
        option.textContent=labels[model]||model;
        select.append(option);
    }
    select.value=config.model;
    select.disabled=busy;
}

// EDIT_PROMPT_V1
(function(){
  function attach(){
    document.querySelectorAll('#messages .message.user').forEach(message=>{
      if(message.querySelector('.edit-prompt-btn'))return;
      const content=message.querySelector('.message-content');
      if(!content)return;
      const button=document.createElement('button');
      button.type='button';button.className='edit-prompt-btn';button.textContent='✎ Edit prompt';
      button.onclick=async()=>{
        if(busy||!chatId||message.querySelector('.edit-prompt-form'))return;
        const originalChat=chatId;
        const form=document.createElement('div');form.className='edit-prompt-form';
        const field=document.createElement('textarea');field.value=content.textContent;field.maxLength=8000;
        const cancel=document.createElement('button');cancel.type='button';cancel.textContent='Cancel';
        const save=document.createElement('button');save.type='button';save.textContent='Save & Submit';
        form.append(field,cancel,save);message.append(form);content.hidden=true;button.hidden=true;field.focus();
        cancel.onclick=()=>{form.remove();content.hidden=false;button.hidden=false;};
        save.onclick=async()=>{
          const text=field.value.trim();if(!text||busy||chatId!==originalChat)return;
          save.disabled=true;cancel.disabled=true;
          try{
            const data=await api('/api/chats/'+originalChat);
            if(busy||chatId!==originalChat)throw Error('Conversation changed. Please retry.');
            const visible=[...document.querySelectorAll('#messages .message.user')];
            const stored=data.messages.filter(m=>m.role==='user');
            const index=visible.indexOf(message);
            if(index<0||visible.length!==stored.length||!visible.every((m,i)=>m.querySelector('.message-content')?.textContent===stored[i].content))throw Error('Refresh the conversation before editing.');
            const response=await fetch('/api/chats/'+originalChat+'/branch',{method:'POST',headers:{'Content-Type':'application/json','X-CSRF-Token':csrf},body:JSON.stringify({message_id:stored[index].id})});
            if(!response.ok)throw Error('Could not create edited conversation');
            const branch=await response.json();
            if(busy||chatId!==originalChat)throw Error('Edited conversation created. Open it from the sidebar.');
            await openChat(branch.id);
            if(chatId!==branch.id||busy)throw Error('Open the edited conversation to continue.');
            $('prompt').value=text;await send();
          }catch(e){toast(e.message);save.disabled=false;cancel.disabled=false;}
        };
      };
      message.append(button);
    });
  }
  const root=$('messages');if(root){new MutationObserver(attach).observe(root,{childList:true});attach();}
})();

// REGENERATE_RESPONSE_V1
(function(){
  let pending=false;
  function attach(){
    document.querySelectorAll('#messages .message.assistant').forEach(message=>{
      if(message.querySelector('.regenerate-btn'))return;
      const button=document.createElement('button');
      button.type='button';button.className='regenerate-btn';button.textContent='↻ Regenerate';
      button.onclick=async()=>{
        if(busy||pending||!chatId){toast('Wait for the current response to finish');return;}
        if($('prompt').value.trim()){toast('Clear or save your draft before regenerating');return;}
        const original=chatId;pending=true;button.disabled=true;
        try{
          const data=await api('/api/chats/'+original);
          if(busy||chatId!==original)throw Error('Conversation changed. Please retry.');
          const visible=[...document.querySelectorAll('#messages .message')];
          const index=visible.indexOf(message);
          if(index<1||visible.length!==data.messages.length||!visible.every((m,i)=>m.classList.contains(data.messages[i].role)&&(m.querySelector('.message-content')?.dataset.raw||m.querySelector('.message-content')?.textContent)===data.messages[i].content))throw Error('Refresh this conversation before regenerating.');
          const target=data.messages[index-1];
          if(data.messages[index].role!=='assistant'||target.role!=='user')throw Error('Original prompt not found');
          const response=await fetch('/api/chats/'+original+'/branch',{method:'POST',headers:{'Content-Type':'application/json','X-CSRF-Token':csrf},body:JSON.stringify({message_id:target.id})});
          if(!response.ok)throw Error('Could not create conversation branch');
          const branch=await response.json();
          if(busy||chatId!==original||$('prompt').value.trim())throw Error('Branch created. Open it from the sidebar.');
          await openChat(branch.id);
          if(busy||chatId!==branch.id||$('prompt').value.trim())throw Error('Open the new conversation to continue.');
          $('prompt').value=target.content;await send();
        }catch(e){toast(e.message);}finally{pending=false;button.disabled=false;}
      };
      message.append(button);
    });
  }
  const root=$('messages');if(root){new MutationObserver(attach).observe(root,{childList:true});attach();}
})();

// RETRY_RESPONSE_V1
function attachRetry(message, info){
  const button=document.createElement('button');button.type='button';button.className='retry-response-btn';button.textContent='Retry response';
  button.onclick=async()=>{
    if(busy||chatId!==info.chat||$('prompt').value.trim()){toast('Open the failed conversation and clear your draft first');return;}
    button.disabled=true;
    try{
      const data=await api('/api/chats/'+info.chat);
      if(busy||chatId!==info.chat)throw Error('Conversation changed');
      const last=data.messages.at(-1);
      if(!last||last.role!=='user'||last.content!==info.text)throw Error('Failed prompt is not the last saved message. Refresh the conversation before retrying.');
      const r=await fetch('/api/chats/'+info.chat+'/branch',{method:'POST',headers:{'Content-Type':'application/json','X-CSRF-Token':csrf},body:JSON.stringify({message_id:last.id})});
      if(!r.ok)throw Error('Could not create retry conversation');
      const branch=await r.json();
      if(busy||chatId!==info.chat||$('prompt').value.trim())throw Error('Retry branch created. Open it from the sidebar.');
      await openChat(branch.id);
      if(busy||chatId!==branch.id||$('prompt').value.trim())throw Error('Open the retry conversation to continue');
      for(const [id,value] of [['chat-model',info.model],['web-search',info.search],['document-select',info.document]]){
        if(![...$(id).options].some(o=>o.value===value))throw Error('Original request option is no longer available');
        $(id).value=value;
      }
      $('prompt').value=info.text;await send();
    }catch(e){toast(e.message);}finally{button.disabled=false;}
  };message.append(button);
}

// IMAGE_UPLOAD_V1
let pendingImageData = null;
let imageReadVersion = 0;
let imagePreview = null;
function clearPendingImage(){
    imageReadVersion++;
    pendingImageData=null;
    if(imagePreview) imagePreview.replaceChildren();
    const picker=document.getElementById('image-picker');
    if(picker) picker.value='';
}
(function installImagePicker(){
    const tools=document.querySelector('.composer-tools');
    if(!tools)return;
    const picker=document.createElement('input');
    picker.type='file'; picker.id='image-picker'; picker.accept='image/png,image/jpeg,image/webp'; picker.hidden=true;
    const button=document.createElement('button'); button.type='button'; button.className='image-attach-btn'; button.textContent='Attach image';
    button.onclick=()=>{if(!busy)picker.click();};
    imagePreview=document.createElement('div'); imagePreview.className='image-upload-preview';
    tools.append(button,picker); tools.parentNode.insertBefore(imagePreview,tools);
    picker.onchange=()=>{
        if(busy)return;
        const file=picker.files[0]; clearPendingImage();
        if(!file)return;
        if(!['image/png','image/jpeg','image/webp'].includes(file.type)||file.size>5*1024*1024){toast('Choose PNG, JPEG or WEBP up to 5 MB');return;}
        const version=imageReadVersion;
        const reader=new FileReader();
        reader.onerror=()=>toast('Unable to read image');
        reader.onload=()=>{
            if(version!==imageReadVersion||busy)return;
            const url=String(reader.result);
            pendingImageData=url.split(',')[1];
            const img=document.createElement('img'); img.src=url; img.alt='Selected image';
            const name=document.createElement('span'); name.textContent=file.name;
            const remove=document.createElement('button'); remove.type='button'; remove.textContent='Remove'; remove.onclick=()=>{if(!busy)clearPendingImage();};
            imagePreview.replaceChildren(img,name,remove);
        };
        reader.readAsDataURL(file);
    };
})();

// AI_MEMORY_V1
(function(){
 const el=id=>document.getElementById(id);
 async function req(path,method='GET',data){
   const r=await fetch('/api/memory'+path,{method,headers:{'Content-Type':'application/json','X-CSRF-Token':csrf},...(data===undefined?{}:{body:JSON.stringify(data)})});
   const d=await r.json(); if(!r.ok)throw Error(d.error||'Memory request failed'); return d;
 }
 async function load(){
   const d=await req(''); el('memory-enabled').checked=d.enabled; el('memory-add').disabled=!d.enabled;
   const list=el('memory-list'); list.replaceChildren();
   for(const m of d.memories){const row=document.createElement('div'); const t=document.createElement('textarea');t.value=m.content;t.maxLength=500;t.rows=2;row.append(t);
     for(const [label,fn] of [['Save',()=>req('/'+m.id,'PATCH',{content:t.value})],['Delete',()=>req('/'+m.id,'DELETE')]]){const b=document.createElement('button');b.type='button';b.textContent=label;b.onclick=()=>run(fn);row.append(b);}list.append(row);}
 }
 async function run(fn){try{await fn();await load();}catch(e){toast(e.message);}}
 el('memory-enabled').onchange=()=>run(()=>req('','PUT',{enabled:el('memory-enabled').checked}));
 el('memory-add').onclick=()=>run(async()=>{await req('','POST',{content:el('memory-new').value});el('memory-new').value='';});
 el('memory-clear').onclick=()=>{if(confirm('Delete all saved memories?'))run(()=>req('','DELETE'));};
 const page=el('settings-page'); new MutationObserver(()=>{if(!page.hidden)load().catch(e=>toast(e.message));}).observe(page,{attributes:true,attributeFilter:['hidden']});
})();

// KNOWLEDGE_BASE_V1
async function refreshKnowledgeBase(){
 const panel=document.getElementById('kb-status');
 try{
  const rows=await api('/api/knowledge-base');
  panel.replaceChildren();
  const summary=document.createElement('p');
  summary.textContent=`Documents: ${rows.length} | Indexed: ${rows.filter(d=>d.indexed).length} | Chunks: ${rows.reduce((n,d)=>n+d.chunks,0)}`;
  panel.append(summary);
  for(const d of rows){
   const row=document.createElement('div');row.className='doc-row';
   const label=document.createElement('span');label.textContent=d.name+' — '+(d.indexed?'Indexed ('+d.chunks+' chunks)':'Pending');
   const btn=document.createElement('button');btn.textContent='Reindex';
   btn.onclick=async()=>{btn.disabled=true;try{await api('/api/knowledge-base/'+d.id+'/reindex',{method:'POST'});await refreshKnowledgeBase();toast('Document indexed')}catch(e){toast(e.message)}finally{btn.disabled=false}};
   row.append(label,btn);panel.append(row);
  }
 }catch(e){panel.textContent='Knowledge base status unavailable: '+e.message;}
}
document.getElementById('kb-refresh').onclick=refreshKnowledgeBase;

// GITHUB_UI_V1
(function(){
 const el=$; let activeRepo='', working=false, epoch=0, originalFiles=[];
 const status=t=>el('gh-status').textContent=t;
 function node(tag,text,cls){const n=document.createElement(tag);if(text!==undefined)n.textContent=text;if(cls)n.className=cls;return n;}
 function clear(){hideRepoChat();clearAI();activeRepo='';originalFiles=[];el('gh-summary').replaceChildren();el('gh-analysis').replaceChildren();el('gh-files').replaceChildren();el('gh-file-title').textContent='Source code';el('gh-code').textContent='Select a file to view its content.';}
 async function run(fn){if(working)return;working=true;const version=epoch;const controls=[...el('github-page').querySelectorAll('button,input,select')];controls.forEach(b=>b.disabled=true);status('Loading from GitHub…');try{await fn(version);}catch(e){if(version===epoch)status(e.message);}finally{working=false;controls.forEach(b=>b.disabled=false);}}
 const req=(route,params)=>api('/api/github/'+route+'?'+new URLSearchParams(params));
 function repo(){const r=el('gh-repo').value.trim();if(!r)throw Error('Enter a repository URL');return r;}
 function stats(d){const r=d.repository||{};const root=el('gh-summary');root.replaceChildren();for(const [label,value] of [['Repository',r.full_name],['Files',d.total_files],['Folders',d.total_folders],['Language',r.language||'Unknown'],['Stars',r.stars],['Size (KB)',Math.round((d.total_bytes||0)/1024)]]){const card=node('div',undefined,'gh-stat');card.append(node('small',label),node('strong',String(value??'—')));root.append(card);} }
 function files(rows){const root=el('gh-files');root.replaceChildren();if(!rows.length)root.append(node('p','No matching files.'));for(const f of rows){const b=node('button',f.path+(f.line?' : '+f.line:''),'gh-file');b.type='button';if(f.reason)b.title=f.reason;if(f.category)b.append(node('small',f.category,'gh-tag'));if(f.content)b.append(node('small',f.content,'gh-snippet'));b.onclick=()=>{if(f.type==='folder'){el('gh-query').value=f.path;el('gh-mode').value='filename';el('gh-search-form').requestSubmit();return;}run(async v=>{const d=await req('file',{repository:activeRepo,path:f.path});if(v!==epoch)return;el('gh-file-title').textContent=d.path;const code=node('code',d.content);el('gh-code').replaceChildren(code);status('File loaded · '+(d.lines??d.content.split('\n').length)+' lines');});};root.append(b);} }
 function analysis(d){const root=el('gh-analysis');root.replaceChildren();const cards=node('div',undefined,'gh-summary');const bar=node('div',undefined,'gh-bar');for(const [key,label] of [['useful','Useful'],['review','Needs review'],['unnecessary','Possibly unnecessary']]){const x=d.categories?.[key]||{};const pct=Math.max(0,Math.min(100,Number(x.file_percentage)||0));const card=node('div',undefined,'gh-stat gh-'+key);card.append(node('small',label),node('strong',pct+'%'),node('small',(x.files||0)+' files · '+(x.size_percentage||0)+'% of bytes'));cards.append(card);const seg=node('span',undefined,'gh-'+key);seg.style.width=pct+'%';bar.append(seg);}root.append(cards,bar,node('p','Duplicate groups: '+(d.duplicate_group_count||0)+' · Classification is heuristic; review before deleting.'));for(const g of (d.duplicate_groups||[]).slice(0,20)){const details=node('details');details.append(node('summary','Duplicate group · '+g.count+' files'));for(const p of g.files||[])details.append(node('div',typeof p==='string'?p:p.path));root.append(details);}const ext=node('details');ext.append(node('summary','File types'));for(const [k,v] of Object.entries(d.extensions||{}))ext.append(node('div',k+': '+(typeof v==='object'?JSON.stringify(v):v)));root.append(ext);}
 function load(analyze){run(async v=>{const r=repo();clear();const d=await req(analyze?'analyze':'repository',{repository:r});if(v!==epoch)return;activeRepo=r;originalFiles=d.files||[];stats(d);files(originalFiles);await remember(d,r,analyze);if(analyze)analysis(d);status((d.truncated?'Partial repository listing · ':'')+(d.total_files||0)+' files loaded');});}

 // GITHUB_HISTORY_V1

 // GITHUB_POSTGRES_HISTORY_FRONTEND_V3

 let historyVersion = 0;
 let historyBusy = false;

 function historyAccount() {
     return el('user-email').textContent.trim().toLowerCase();
 }

 function historyContext() {
     return {
         account: historyAccount(),
         version: historyVersion
     };
 }

 function historyValid(ctx) {
     return ctx.account &&
         ctx.account === historyAccount() &&
         ctx.version === historyVersion &&
         !el('workspace').hidden;
 }

 // Read history from PostgreSQL

 async function readHistory(ctx) {

     if (!historyValid(ctx)) {
         throw Error('Account changed');
     }

     return await api('/api/github/history');
 }

 // Save repository to PostgreSQL

 async function remember(d, r, analyzed) {

     const name = d.repository?.full_name;

     if (!name) return;

     const ctx = historyContext();

     try {

         

         if (!historyValid(ctx)) return;

         await api(
             '/api/github/history',
             json('POST', {
                 name: name,
                 analyzed: !!analyzed
             })
         );

         if (historyValid(ctx) &&
             !el('gh-history-panel').hidden) {

             await renderHistory();
         }

     } catch (e) {

         toast('History save failed: ' + e.message);
     }
 }

 // Display database history

 async function renderHistory() {

     if (historyBusy) return;

     const ctx = historyContext();
     const root = el('gh-history-list');

     historyBusy = true;

     root.replaceChildren(
         node('p', 'Loading repository history...')
     );

     try {

         

         if (!historyValid(ctx)) return;

         const rows = await readHistory(ctx);

         if (!historyValid(ctx)) return;

         root.replaceChildren();

         if (!rows.length) {

             root.append(
                 node('p', 'No repository history yet.')
             );
         }

         for (const x of rows) {

             const row = node(
                 'div', undefined, 'gh-history-row'
             );

             const info = node('div');

             info.append(
                 node('strong', x.name),
                 node(
                     'small',
                     new Date(x.date).toLocaleString() +
                     (x.analyzed ? ' - Analyzed' : '')
                 )
             );

             const open = node('button', 'Reopen');

             open.type = 'button';

             open.onclick = () => {

                 if (working || historyBusy ||
                     !historyValid(ctx)) return;

                 el('gh-repo').value = x.url;

                 load(!!x.analyzed);
             };

             const del = node('button', 'Delete');

             del.type = 'button';

             del.onclick = async () => {

                 if (working || historyBusy ||
                     !historyValid(ctx)) return;

                 if (!confirm('Delete this repository history?')) {
                     return;
                 }

                 historyBusy = true;

                 try {

                     await api(
                         '/api/github/history/item',
                         json('DELETE', {
                             name: x.name
                         })
                     );

                     if (historyValid(ctx)) {
                         toast('Repository history deleted');
                     }

                 } catch (e) {

                     toast(e.message);

                 } finally {

                     if (historyValid(ctx)) {
                         historyBusy = false;
                         await renderHistory();
                     }
                 }
             };

             row.append(info, open, del);
             root.append(row);
         }

     } catch (e) {

         if (historyValid(ctx)) {

             root.replaceChildren(
                 node('p', 'Unable to load history: ' + e.message)
             );
         }

     } finally {

         if (historyValid(ctx)) {
             historyBusy = false;
         }
     }
 }

 function resetRepo(){if(working)return;clear();el('gh-repo').value='';el('gh-query').value='';el('gh-mode').value='filename';status('Enter a repository URL to begin.');}
 el('gh-clear-repo').onclick=resetRepo;
 el('gh-clear-search').onclick=()=>{if(working)return;el('gh-query').value='';el('gh-mode').value='filename';if(activeRepo)files(originalFiles);else el('gh-files').replaceChildren();status(activeRepo?'Search cleared · Repository files restored':'Enter a repository URL to begin.');};
 el('gh-history-toggle').onclick=()=>{const p=el('gh-history-panel');p.hidden=!p.hidden;el('gh-history-toggle').setAttribute('aria-expanded',String(!p.hidden));if(!p.hidden)renderHistory();};

 el('gh-history-clear').onclick = async () => {

     if (working || historyBusy) return;

     if (!confirm('Delete all saved repository history for this account?')) {
         return;
     }

     const ctx = historyContext();

     historyBusy = true;

     try {

         

         if (!historyValid(ctx)) return;

         await api(
             '/api/github/history',
             {method: 'DELETE'}
         );

         if (historyValid(ctx)) {
             toast('Repository history cleared');
         }

     } catch (e) {

         toast(e.message);

     } finally {

         if (historyValid(ctx)) {
             historyBusy = false;
             await renderHistory();
         }
     }
 };


 el('logout').addEventListener('click', () => {

     historyVersion++;
     historyBusy = false;

     el('gh-history-list').replaceChildren();

     el('gh-history-panel').hidden = true;

     el('gh-history-toggle').setAttribute(
         'aria-expanded', 'false'
     );
 });

 // GITHUB_AI_UI_V1
 function clearAI(){el('gh-ai-panel').hidden=true;el('gh-ai-status').textContent='';el('gh-ai-meta').textContent='';el('gh-ai-files').replaceChildren();el('gh-ai-details').hidden=true;el('gh-ai-report').replaceChildren();delete el('gh-ai-report').dataset.raw;el('gh-ai-copy').disabled=true;}
 el('gh-ai-clear').onclick=()=>{if(!working)clearAI();};
 el('gh-ai-copy').onclick=async()=>{const raw=el('gh-ai-report').dataset.raw;if(!raw)return;try{await navigator.clipboard.writeText(raw);toast('Report copied');}catch(e){toast('Unable to copy report');}};
 el('gh-repo').addEventListener('input',()=>{if(!working)clearAI();});
 el('gh-ai-analyze').onclick=()=>{if(working)return;let r;try{r=repo();if(!r)throw Error('Enter a repository URL first');}catch(e){status(e.message);return;}if(!confirm('Send selected public repository source excerpts to Gemini for AI analysis? This uses API tokens.'))return;run(async v=>{clearAI();el('gh-ai-panel').hidden=false;el('gh-ai-status').textContent='Analyzing source code with Gemini…';el('gh-ai-analyze').classList.add('gh-ai-loading');status('AI analysis in progress…');try{const d=await api('/api/github/ai-analyze',json('POST',{repository:r}));if(v!==epoch)return;const reviewed=d.files_reviewed||[];el('gh-ai-meta').textContent=d.repository+' · '+d.model+' · '+reviewed.length+'/'+d.total_files+' listed files · Input: '+(d.input_tokens??'Unknown')+' · Output: '+(d.output_tokens??'Unknown')+' · Thinking: '+(d.thinking_tokens??'Not reported')+(d.truncated?' · Partial listing':'');for(const f of reviewed)el('gh-ai-files').append(node('li',f.path+' · '+f.characters+' characters'+(f.partial?' · Partial excerpt':'')));el('gh-ai-details').hidden=false;renderMarkdown(el('gh-ai-report'),d.report);el('gh-ai-copy').disabled=false;el('gh-ai-status').textContent='Analysis complete';status('AI analysis complete');}catch(e){if(v===epoch){el('gh-ai-status').textContent=e.message;status(e.message);}}finally{el('gh-ai-analyze').classList.remove('gh-ai-loading');}});};
 // GITHUB_CHAT_UI_V1
 const chatHistory=new Map();let chatRepo='';
 function hideRepoChat(){chatRepo='';el('gh-chat-panel').hidden=true;el('gh-chat-messages').replaceChildren();el('gh-chat-question').value='';el('gh-chat-status').textContent='';}
 function showRepoChat(){chatRepo=repo();el('gh-chat-panel').hidden=false;el('gh-chat-repo').textContent=chatRepo;drawRepoChat();}
 function drawRepoChat(){const list=el('gh-chat-messages');list.replaceChildren();for(const item of chatHistory.get(chatRepo)||[]){const q=node('div',item.question);q.className='gh-chat-user';const answer=document.createElement('div');answer.className='gh-chat-answer';renderMarkdown(answer,item.data.answer);const details=document.createElement('details');details.append(node('summary','Reviewed files · '+item.data.model+' · Input: '+(item.data.input_tokens??'Unknown')+' · Output: '+(item.data.output_tokens??'Unknown')));const ul=document.createElement('ul');for(const f of item.data.files_reviewed||[])ul.append(node('li',f.path+' · line '+f.start_line+(f.partial?' · Partial excerpt':'')));details.append(ul);const copy=node('button','Copy response');copy.type='button';copy.onclick=async()=>{try{await navigator.clipboard.writeText(item.data.answer);toast('Copied');}catch(e){toast('Unable to copy');}};const retry=node('button','Regenerate');retry.type='button';retry.onclick=()=>askRepoChat(item.question,item);answer.append(details,copy,retry);list.append(q,answer);}list.scrollTop=list.scrollHeight;}
 function askRepoChat(question,replaceItem=null){if(working)return;const r=chatRepo;if(!r||r!==el('gh-repo').value.trim()){status('Select Ask AI for this repository first');return;}question=question.trim();if(!question||question.length>2000)return;if(!confirm('Send question and selected public source excerpts to Gemini? This uses API tokens.'))return;run(async v=>{el('gh-chat-status').textContent='Generating answer…';el('gh-chat-question').disabled=true;try{const d=await api('/api/github/ask',json('POST',{repository:r,question}));if(v!==epoch||chatRepo!==r)return;const items=chatHistory.get(r)||[];const item={question,data:d};const i=items.indexOf(replaceItem);if(i>=0)items[i]=item;else items.push(item);chatHistory.set(r,items.slice(-20));if(chatHistory.size>20)chatHistory.delete(chatHistory.keys().next().value);el('gh-chat-question').value='';drawRepoChat();el('gh-chat-status').textContent='Answer complete';status('Repository answer complete');}catch(e){if(v===epoch&&chatRepo===r){el('gh-chat-status').textContent=e.message;status(e.message);}}finally{el('gh-chat-question').disabled=false;}});}
 el('gh-ask').onclick=()=>{if(!working)try{showRepoChat();}catch(e){status(e.message);}};
 el('gh-chat-form').onsubmit=e=>{e.preventDefault();askRepoChat(el('gh-chat-question').value);};
 el('gh-chat-clear').onclick=()=>{if(!working&&confirm('Clear this repository chat?')){chatHistory.delete(chatRepo);drawRepoChat();el('gh-chat-status').textContent='';}};
 for(const b of el('gh-chat-panel').querySelectorAll('[data-gh-question]'))b.onclick=()=>{el('gh-chat-question').value=b.dataset.ghQuestion;el('gh-chat-question').focus();};
 el('gh-repo').addEventListener('input',hideRepoChat);el('gh-clear-repo').addEventListener('click',hideRepoChat);el('logout').addEventListener('click',()=>{chatHistory.clear();hideRepoChat();});
 el('github-tab').onclick=()=>showPage('github');el('gh-open-form').onsubmit=e=>{e.preventDefault();load(false);};el('gh-analyze').onclick=()=>load(true);
 el('gh-search-form').onsubmit=e=>{e.preventDefault();run(async v=>{if(!activeRepo||repo()!==activeRepo)throw Error('Open the repository first');const d=await req('search',{repository:activeRepo,query:el('gh-query').value.trim(),mode:el('gh-mode').value});if(v!==epoch)return;files(d.results||[]);status(d.total_results+' matches'+(d.limited?' · Search limit reached':'')+(d.truncated?' · Partial repository':''));});};
 el('logout').addEventListener('click',()=>{epoch++;clear();el('gh-repo').value='';el('gh-query').value='';status('Enter a repository URL to begin.');});
 const go=()=>{if(busy){toast('Stop the current response first');return;}newChat().catch(e=>toast(e.message));};
 for(const n of document.querySelectorAll('.sidebar .brand, header .search-ai-brand-logo, header #page-title')){n.classList.add('gh-brand-link');n.tabIndex=0;n.setAttribute('role','button');n.title='Start a new chat';n.addEventListener('click',go);n.addEventListener('keydown',e=>{if(e.key==='Enter'||e.key===' '){e.preventDefault();go();}});}
})();

// ARCHITECTURE_UI_V1
(function(){
 const e=id=>document.getElementById(id);
 let epoch=0, pending=false, source='', svg='';
 const status=t=>e('gh-arch-status').textContent=t;
 function clear(){epoch++;source='';svg='';e('gh-architecture-panel').hidden=true;e('gh-arch-diagram').replaceChildren();e('gh-arch-report').replaceChildren();e('gh-arch-files').replaceChildren();e('gh-arch-meta').textContent='';status('');e('gh-arch-copy').disabled=true;e('gh-arch-export').disabled=true;}
 async function generate(){
  if(pending)return;
  const repository=e('gh-repo').value.trim();
  if(!repository){toast('Enter a repository URL first');return;}
  if(!confirm('Send sampled public source code to Gemini? This uses API tokens.'))return;
  clear();const v=epoch;pending=true;e('gh-architecture').disabled=true;e('gh-arch-retry').disabled=true;e('gh-architecture-panel').hidden=false;status('Generating architecture...');
  try{
   const d=await api('/api/github/architecture',json('POST',{repository}));
   if(v!==epoch)return;
   e('gh-arch-meta').textContent=d.repository+' · '+d.model+' · Input: '+(d.input_tokens??'Unknown')+' · Output: '+(d.output_tokens??'Unknown');
   for(const f of d.files_reviewed||[]){const li=document.createElement('li');li.textContent=f.path+' · line '+f.start_line;e('gh-arch-files').append(li);}
   renderMarkdown(e('gh-arch-report'),String(d.report||'').replace(/```mermaid\s*\n[\s\S]*?```/gi,''));
   source=String(d.diagram||'');e('gh-arch-diagram').dataset.pdfSource=source;
   if(!source){status('Report ready; no valid diagram returned.');return;}
   e('gh-arch-copy').disabled=false;
   try{
    await nxLoadMermaid();if(v!==epoch)return;if(!window.DOMPurify)throw Error('Diagram libraries unavailable');
    const result=await mermaid.render('architecture-'+Date.now(),source);
    if(v!==epoch)return;
    svg=DOMPurify.sanitize(result.svg,{USE_PROFILES:{svg:true,svgFilters:true},FORBID_TAGS:['script','foreignObject','a','image'],FORBID_ATTR:['href','xlink:href']});
    e('gh-arch-diagram').innerHTML=svg;e('gh-arch-export').disabled=false;status('Architecture complete');
   }catch(err){if(v===epoch){const pre=document.createElement('pre');pre.textContent=source;e('gh-arch-diagram').replaceChildren(pre);status('Diagram rendering failed; Mermaid source available.');}}
  }catch(err){if(v===epoch)status(err.message);}
  finally{pending=false;e('gh-architecture').disabled=false;e('gh-arch-retry').disabled=false;}
 }
 e('gh-architecture').onclick=generate;e('gh-arch-retry').onclick=generate;e('gh-arch-clear').onclick=clear;
 e('gh-arch-copy').onclick=()=>navigator.clipboard.writeText(source).then(()=>toast('Mermaid copied')).catch(()=>toast('Copy failed'));
 e('gh-arch-export').onclick=()=>{if(!svg)return;const url=URL.createObjectURL(new Blob([svg],{type:'image/svg+xml'}));const link=document.createElement('a');link.href=url;link.download='repository-architecture.svg';link.click();setTimeout(()=>URL.revokeObjectURL(url),1000);};
 for(const id of ['gh-clear-repo','logout'])e(id).addEventListener('click',clear);
 e('gh-repo').addEventListener('input',clear);
 e('gh-open-form').addEventListener('submit',clear);
})();

// REPOSITORY_PDF_V1
(function(){
 const e=id=>document.getElementById(id);
 const button=e('gh-report-pdf');
 const text=id=>e(id)?.textContent.trim()||'';
 const key=s=>String(s||'').trim().replace(/^https:\/\/github\.com\//i,'').replace(/\/$/,'').replace(/\.git$/i,'').toLowerCase();
 const safe=s=>String(s??'').replace(/[\r\n|]/g,' ').replace(/[<>]/g,'');
 button.onclick=async()=>{
  const repository=e('gh-repo').value.trim(), k=key(repository), sections=[];
  if(!k){toast('Enter repository URL first');return;}
  const cards=[...e('gh-summary').querySelectorAll('.gh-stat')];
  if(cards.length && key(cards[0].querySelector('strong')?.textContent)===k){
   let s='## Repository overview\n\n| Metric | Value |\n|---|---|\n';
   for(const c of cards)s+='| '+safe(c.querySelector('small')?.textContent)+' | '+safe(c.querySelector('strong')?.textContent)+' |\n';
   const a=e('gh-analysis');
   if(a.textContent.trim()){
    s+='\n## File classification\n\n| Category | Percentage | Details |\n|---|---|---|\n';
    for(const c of a.querySelectorAll('.gh-stat')){const sm=c.querySelectorAll('small');s+='| '+safe(sm[0]?.textContent)+' | '+safe(c.querySelector('strong')?.textContent)+' | '+safe(sm[1]?.textContent)+' |\n';}
    for(const p of a.querySelectorAll('p, details'))s+='\n'+p.innerText+'\n';
   }
   sections.push(s);
  }
  if(!e('gh-ai-panel').hidden && key(text('gh-ai-meta').split(' · ')[0])===k && e('gh-ai-report').dataset.raw){sections.push('## AI repository analysis\n\n'+text('gh-ai-meta')+'\n\n'+e('gh-ai-report').dataset.raw+'\n\nReviewed files:\n'+text('gh-ai-files'));}
  if(!e('gh-architecture-panel').hidden && key(text('gh-arch-meta').split(' · ')[0])===k && e('gh-arch-report').dataset.raw){
   let s='## Project architecture\n\n'+text('gh-arch-meta')+'\n\n'+e('gh-arch-report').dataset.raw+'\n\nReviewed files:\n'+text('gh-arch-files');
   const diagram=e('gh-arch-diagram').dataset.pdfSource;
   if(diagram && !e('gh-arch-copy').disabled)s+='\n\n```mermaid\n'+diagram+'\n```\n';
   sections.push(s);
  }
  if(!sections.length){toast('Analyze this repository first');return;}
  button.disabled=true;
  try{const r=await fetch('/api/github/report.pdf',{method:'POST',headers:{'Content-Type':'application/json','X-CSRF-Token':csrf},body:JSON.stringify({repository,sections})});if(!r.ok){const d=await r.json().catch(()=>({}));throw Error(d.error||'PDF export failed');}if(!r.headers.get('Content-Type')?.includes('application/pdf'))throw Error('PDF response expected');const url=URL.createObjectURL(await r.blob());const a=document.createElement('a');a.href=url;a.download='repository-report.pdf';a.click();setTimeout(()=>URL.revokeObjectURL(url),1000);}catch(err){toast(err.message);}finally{button.disabled=false;}
 };
})();


// SEARCH_AI_FRONTEND_V14
(function(){
 const side=document.querySelector('#workspace .sidebar');
 const nav=side.querySelector('.side-bottom');
 const label=side.querySelector(':scope > .side-label');
 const logout=document.getElementById('logout');
 side.insertBefore(nav,label); side.append(logout);
 // Keep original navigation elements and all registered handlers.
 const cards=[['◎','Search the web','Find relevant information','Search the web for recent developments in AI agents.'],['⌘','Write code','Build and debug projects','Help me build a Python Flask API step by step.'],['▤','Analyze documents','Explore your uploaded files',null],['◇','Explore repositories','Understand source code',null]];
 function decorate(){
  const empty=document.querySelector('#messages .empty');
  if(!empty||empty.dataset.frontendV14)return;
  empty.dataset.frontendV14='1';
  const old=empty.querySelector('.suggestions'); if(old)old.remove();
  const grid=document.createElement('div');grid.className='suggestions';
  cards.forEach(([icon,title,description,prompt],i)=>{
   const b=document.createElement('button');b.type='button';
   const a=document.createElement('span');a.className='suggestion-icon';a.textContent=icon;a.setAttribute('aria-hidden','true');
   const t=document.createElement('strong');t.textContent=title;
   const d=document.createElement('small');d.textContent=description;b.append(a,t,d);
   b.onclick=()=>{if(busy)return;if(i===2){document.getElementById('documents-tab').click();return;}if(i===3){document.getElementById('github-tab').click();return;}const field=document.getElementById('prompt');field.value=prompt;field.focus();};
   grid.append(b);
  });empty.append(grid);
 }
 decorate();new MutationObserver(decorate).observe(document.getElementById('messages'),{childList:true});
})();

// SEARCH_AI_HISTORY_V16
function historyDateGroup(value){
 const date=new Date(value);if(!value||!Number.isFinite(date.getTime()))return 'Conversations';
 const now=new Date();const day=d=>Date.UTC(d.getFullYear(),d.getMonth(),d.getDate());
 const diff=(day(now)-day(date))/86400000;
 return diff<=0?'Today':diff===1?'Yesterday':diff<=7?'Previous 7 days':'Older';
}
(function(){
 const side=document.querySelector('#workspace .sidebar'), filter=$('chat-filter'), list=$('chat-list');
 const label=side.querySelector(':scope > .side-label');
 const toggle=document.createElement('button');toggle.type='button';toggle.id='chat-history-toggle';toggle.setAttribute('aria-controls','chat-history-panel');
 const panel=document.createElement('section');panel.id='chat-history-panel';
 toggle.innerHTML='<span aria-hidden="true">&#8634;</span><span>Chat History</span><span class="history-chevron" aria-hidden="true">&#8250;</span>';
 side.insertBefore(toggle,side.querySelector('.side-bottom'));toggle.after(panel);
 panel.append(filter,label,list);label.textContent='SAVED CONVERSATIONS';filter.placeholder='Search chat history';filter.setAttribute('aria-label','Search chat history');
 function setOpen(open){panel.hidden=!open;side.classList.toggle("history-open",open);toggle.hidden=false;toggle.setAttribute('aria-expanded',String(open));if(open){refreshChats().catch(e=>toast(e.message));}}
 toggle.onclick=()=>setOpen(panel.hidden);setOpen(false);
 $('logout').addEventListener('click',()=>{setOpen(false);filter.value='';list.replaceChildren();});
})();

// SEARCH_AI_HISTORY_WORKSPACE_V18

// AI_AGENTS_UI_V1
(function(){
 let selected=null, running=false, epoch=0;
 const icons={research:'◎',coding:'⌘',document:'▤',data:'▥',email:'✉',automation:'↻',github:'◇',sql:'▦'};
 
// AUTOMATION_DASHBOARD_V1
function clearWorkflow(){document.getElementById('automation-summary')?.remove();}
function showWorkflow(d){
 clearWorkflow();
 if(!Array.isArray(d.steps))return;
 const panel=document.createElement('section');panel.id='automation-summary';panel.className='automation-summary';
 function el(tag,text,parent){const n=document.createElement(tag);n.textContent=text;parent.append(n);return n;}
 el('h3','Workflow execution summary',panel);
 el('p',`Completed · ${d.steps.length} tasks · ${d.elapsed_seconds??'Unknown'} seconds`,panel);
 el('p',`Input: ${d.input_tokens??'Unknown'} · Output: ${d.output_tokens??'Unknown'} · Thinking: ${d.thinking_tokens??'Not reported'} · Usage saved: ${d.usage_saved?'Yes':'No'}`,panel);
 const planner=el('details','',panel);el('summary','Task planner',planner);
 for(const p of d.plan||[])el('p',`${p.agent}: ${p.task}`,planner);
 if(d.planner_usage){const p=d.planner_usage;el('p',`${p.model} · Input: ${p.input_tokens??'Unknown'} · Output: ${p.output_tokens??'Unknown'}`,planner);}
 d.steps.forEach((step,i)=>{
 const detail=el('details','',panel);el('summary',`${i+1}. ${step.agent} — Completed · ${step.elapsed_seconds??'Unknown'}s`,detail);
 el('p',`${step.model} · Input: ${step.input_tokens??'Unknown'} · Output: ${step.output_tokens??'Unknown'} · Thinking: ${step.thinking_tokens??'Not reported'}`,detail);
 const answer=el('div','',detail);answer.className='message-content';renderMarkdown(answer,String(step.answer||''));
 for(const source of step.sources||[]){try{const u=new URL(source.url);if(!['https:','http:'].includes(u.protocol))continue;const a=el('a',source.title||u.href,detail);a.href=u.href;a.target='_blank';a.rel='noopener noreferrer';a.className='automation-source';}catch{}}
 });
 $('agent-answer').before(panel);
}
// EMAIL_AGENT_INTEGRATION_V1
let emailConversation = [];
mountEmailAgent(api, json, toast);
let agentConversationId = null;


// AGENT_HISTORY_BUTTON_FIX_V1
function restoreAgentHistoryButtons(){

    document.querySelectorAll(
        'button[data-agent-history]'
    ).forEach(button => {

        button.disabled =
            button.dataset.agentAvailable !== 'true';

    });
}

['agent-telegram-sent', 'email-agent-sent'].forEach(event => {

    document.addEventListener(event, () => {

        requestAnimationFrame(() => {
            restoreAgentHistoryButtons();
        });

        setTimeout(restoreAgentHistoryButtons, 300);
        setTimeout(restoreAgentHistoryButtons, 1000);

    });

});


document.addEventListener('agent-telegram-sent', () => {
    agentConversationId = null;


    if(selected !== 'automation') return;

    emailConversation = [];
    chatId = null;

    window.emailAgentUI?.close();

    clearWorkflow();

    $('agent-prompt').value = '';
    $('agent-answer').replaceChildren();

    delete $('agent-answer').dataset.raw;

    $('agent-meta').textContent = '';
    $('agent-copy').disabled = true;

    const historyButton = Array.from(
        document.querySelectorAll('.agent-card')
    ).filter(card =>
        card.textContent.includes('Automation Agent')
    ).flatMap(card =>
        Array.from(card.querySelectorAll('button'))
    ).find(button =>
        button.textContent.trim() === 'History'
    );

    if(historyButton && !running){
        historyButton.click();
    }

});


document.addEventListener('email-agent-sent', () => {
    agentConversationId = null;

    emailConversation = [];
    chatId = null;

    clearWorkflow();

    $('agent-prompt').value = '';
    $('agent-answer').replaceChildren();

    delete $('agent-answer').dataset.raw;

    $('agent-meta').textContent = '';
    $('agent-copy').disabled = true;
});


function reset(){
    agentConversationId = null;
    emailConversation = [];
    window.emailAgentUI?.close();
    if(selected === 'email'){
        window.emailAgentUI?.open();
    }
    chatId=null;
    clearWorkflow(); $('agent-prompt').value=''; $('agent-answer').replaceChildren(); delete $('agent-answer').dataset.raw; $('agent-meta').textContent=''; $('agent-copy').disabled=true; }
 function lock(on){running=on;$('agent-run').disabled=on;$('agent-clear').disabled=on;$('agent-prompt').disabled=on;for(const b of $('agents-grid').querySelectorAll('button'))b.disabled=on||b.dataset.enabled!=='true';}
 async function load(){const v=epoch; $('agents-status').textContent='Loading agents…';try{const d=await api('/api/agents');if(v!==epoch)return;const grid=$('agents-grid');grid.replaceChildren();for(const a of d.agents){const card=document.createElement('article');card.className='agent-card';const icon=document.createElement('span');icon.className='agent-icon';icon.textContent=icons[a.id]||'✦';const title=document.createElement('h3');title.textContent=a.name;const desc=document.createElement('p');desc.textContent=a.description;const status=document.createElement('small');status.textContent=a.enabled?'Available':'Coming soon';status.className=a.enabled?'agent-ready':'hint';const b=document.createElement('button');b.type='button';b.dataset.enabled=String(a.enabled);b.disabled=!a.enabled||running;b.textContent=a.enabled?'Open agent':'Coming soon';b.onclick=()=>{if(running)return;selected=a.id;reset();$('data-work').hidden=a.id!=='data';if(a.id==='data'){$('agent-work').hidden=true;$('data-file').focus();return;}$('agent-name').textContent=a.name;$('agent-work').hidden=false;$('agent-prompt').focus();};const historyBtn = document.createElement('button');

historyBtn.type = 'button';
historyBtn.textContent = 'History';
historyBtn.dataset.enabled = String(a.enabled);
historyBtn.disabled = !a.enabled || running;
historyBtn.dataset.agentHistory = a.id;
historyBtn.dataset.agentAvailable = a.enabled ? 'true' : 'false';

historyBtn.onclick = async () => {

    if(running) return;

    selected = a.id;
    reset();

    $('data-work').hidden = true;
    $('agent-work').hidden = false;
    $('agent-name').textContent = a.name + ' History';

    const root = $('agent-answer');
    root.replaceChildren();

    const search = document.createElement('input');
    search.placeholder = 'Search agent history...';
    search.style.width = '100%';

    const results = document.createElement('div');

    root.append(search, results);

    if(a.id === 'automation'){

        const deliveryBtn = document.createElement('button');
        deliveryBtn.type = 'button';
        deliveryBtn.textContent = 'Telegram Delivery History';

        const deliveryRoot = document.createElement('div');

        deliveryBtn.onclick = async () => {

            try{

                const d = await api('/api/agents/delivery/history');

                if(!deliveryRoot.isConnected) return;

                deliveryRoot.replaceChildren();

                for(const item of d.history || []){

                    const detail = document.createElement('details');

                    const summary = document.createElement('summary');

                    summary.textContent =
                        'Telegram - ' +
                        (item.delivery_format || 'text').toUpperCase() +
                        ' - ' + item.status +
                        ' - ' + new Date(item.created_at).toLocaleString();

                    const body = document.createElement('pre');

                    body.style.whiteSpace = 'pre-wrap';
                    body.textContent = item.content;

                    detail.append(summary, body);
                    deliveryRoot.append(detail);
                }

                if(!deliveryRoot.children.length){
                    deliveryRoot.textContent = 'No Telegram deliveries found';
                }

                deliveryRoot.scrollIntoView({
                    behavior:'smooth',
                    block:'start'
                });

            }catch(e){
                deliveryRoot.textContent = e.message;
            }
        };

        root.prepend(deliveryBtn);
        root.append(deliveryRoot);
    }

    requestAnimationFrame(() => {
        root.scrollIntoView({
            behavior: 'smooth',
            block: 'start'
        });
    });

    let version = 0;

    async function loadHistory(){

        const current = ++version;

        try{
            const d = await api(
                '/api/agents/history/' + a.id +
                '?q=' + encodeURIComponent(search.value)
            );

            if(current !== version || selected !== a.id ||
               !results.isConnected) return;

            results.replaceChildren();

            for(const item of d.history || []){

                const detail = document.createElement('details');
                detail.style.marginTop = '12px';

                const summary = document.createElement('summary');
                summary.textContent = item.title;

                const date = document.createElement('p');
                date.textContent = new Date(
                    item.created_at
                ).toLocaleString();

                const content = document.createElement('div');

                const pdf = document.createElement('button');
                pdf.type = 'button';
                pdf.textContent = 'Download PDF';

                pdf.onclick = () => {
                    window.location.href =
                        '/api/chats/' + item.id + '/export.pdf';
                };

                const actions = document.createElement('div');
actions.className = 'agent-history-actions';

function action(label, handler){

    const button = document.createElement('button');

    button.type = 'button';
    button.textContent = label;

    button.onclick = async () => {

        if(running) return;

        button.disabled = true;

        try{

            const record = await api(
                '/api/agents/history/' +
                a.id + '/' + item.id
            );

            if(running || selected !== a.id ||
               !actions.isConnected) return;

            await handler(record);

        }catch(e){

            toast(e.message);

        }finally{

            button.disabled = false;
        }
    };

    actions.append(button);

    return button;
}

function latest(record, role){

    return [...(record.messages || [])]
        .reverse()
        .find(message => message.role === role)
        ?.content || '';
}

function reopen(record, continueChat){

    if($('agent-prompt').value.trim() &&
       !confirm('Replace the current prompt?')) return false;

    selected = a.id;

    reset();

    $('agent-name').textContent = a.name;
    $('data-work').hidden = true;
    $('agent-work').hidden = false;

    if(continueChat){

        agentConversationId = Number(record.chat.id);
        chatId = agentConversationId;

        const root = $('agent-answer');

        for(const message of record.messages || []){

            const section = document.createElement('section');
            section.className = 'reopened-agent-message';

            const heading = document.createElement('h4');
            heading.textContent = message.role === 'user'
                ? 'You'
                : a.name;

            const body = document.createElement('div');

            if(message.role === 'user'){
                body.textContent = message.content;
            }else{
                renderMarkdown(body, message.content);
            }

            section.append(heading, body);
            root.append(section);
        }

        root.dataset.raw = latest(record, 'assistant');

        $('agent-copy').disabled = false;

        $('agent-meta').textContent =
            'Continuing saved conversation #' +
            agentConversationId;
    }

    $('agent-prompt').scrollIntoView({
        behavior: 'smooth',
        block: 'center'
    });

    $('agent-prompt').focus();

    return true;
}

if(a.id !== 'data'){

    action('Continue Chat', record => {

        reopen(record, true);
    });

    action('Reuse Prompt', record => {

        const prompt = latest(record, 'user');

        if(!prompt) return toast('No saved prompt found');

        if(reopen(record, false)){

            $('agent-prompt').value = prompt;

            toast('Prompt restored. Edit or run it again.');
        }
    });

    action('Resend Report', record => {

        const answer = latest(record, 'assistant');

        if(!answer) return toast('No saved response found');

        if(!reopen(record, true)) return;

        if(a.id === 'email'){

            window.emailAgentUI?.open();
            window.emailAgentUI?.draft(answer);

            const compose = $('email-compose-btn');

            if(compose && !compose.hidden){
                compose.click();
            }else{
                toast('Saved response is not a complete email draft');
            }

        }else{

            showAgentDelivery(
                api,
                json,
                toast,
                {answer: answer, steps: []},
                'Send saved report',
                a.id
            );
        }
    });
}

action('Copy Prompt', async record => {

    await navigator.clipboard.writeText(
        latest(record, 'user')
    );

    toast('Prompt copied');
});

action('Copy Response', async record => {

    await navigator.clipboard.writeText(
        latest(record, 'assistant')
    );

    toast('Response copied');
});

detail.append(summary, date, actions, pdf, content);

                detail.addEventListener('toggle', async () => {

                    if(!detail.open || content.dataset.loaded)
                        return;

                    try{
                        const record = await api(
                            '/api/agents/history/' +
                            a.id + '/' + item.id
                        );

                        for(const message of record.messages || []){

                            const heading =
                                document.createElement('h4');

                            heading.textContent =
                                message.role === 'user'
                                ? 'User Query'
                                : 'Agent Response';

                            const body =
                                document.createElement('div');

                            renderMarkdown(
                                body,
                                String(message.content || '')
                            );

                            content.append(heading, body);
                        }

                        content.dataset.loaded = 'true';

                    }catch(e){
                        content.textContent = e.message;
                    }
                });

                results.append(detail);
            }

            if(!results.children.length){
                results.textContent = 'No history found';
            }

        }catch(e){
            results.textContent = e.message;
        }
    }

    let timer;

    search.oninput = () => {
        clearTimeout(timer);
        timer = setTimeout(loadHistory, 300);
    };

    await loadHistory();
};

card.append(icon,title,desc,status,b,historyBtn);
grid.append(card);} $('agents-status').textContent='';}catch(e){if(v===epoch)$('agents-status').textContent=e.message;}}
 $('agents-tab').onclick=()=>{showPage('agents');if(!running)load();};
 $('agent-form').onsubmit=async e=>{e.preventDefault();if(running||!selected)return;const prompt=$('agent-prompt').value.trim();if(!prompt)return;const v=epoch;lock(true);clearWorkflow();$('agent-answer').replaceChildren();delete $('agent-answer').dataset.raw;$('agent-copy').disabled=true;$('agent-meta').textContent='Generating response…';try{window.emailAgentUI?.draft('');

const d = await api(
    '/api/agents/run',
    json('POST', {
        agent_id: selected,
        prompt: prompt,
        chat_id: agentConversationId
    })
);

if(v !== epoch) return;

if(d.chat_id){
    agentConversationId = d.chat_id;
    chatId=d.chat_id;
    refreshChats();
}else{
    chatId=null;
    toast('Agent response generated but history was not saved');
}
renderMarkdown($('agent-answer'),d.answer);

if(selected === 'email'){
    emailConversation.push({
        role:'User',
        content:prompt
    });

    emailConversation.push({
        role:'Email Agent',
        content:d.answer
    });

    window.emailAgentUI?.draft(d.answer);
    $('agent-prompt').value = '';
}if(selected === 'automation'){
    showWorkflow(d);

    showAgentDelivery(api, json, toast, d, prompt);

}$('agent-meta').textContent=d.model+' · Input: '+(d.input_tokens??'Unknown')+' · Output: '+(d.output_tokens??'Unknown')+' · Thinking: '+(d.thinking_tokens??'Not reported');$('agent-copy').disabled=false;}catch(err){if(v===epoch)$('agent-meta').textContent=err.message;}finally{if(v===epoch)lock(false);}};
 $('agent-clear').onclick=reset;
 $('agent-copy').onclick=()=>navigator.clipboard.writeText($('agent-answer').dataset.raw||$('agent-answer').textContent).then(()=>toast('Copied')).catch(()=>toast('Copy failed'));
 $('logout').addEventListener('click',()=>{epoch++;selected=null;reset();$('agent-work').hidden=true;$('agents-grid').replaceChildren();$('agents-status').textContent='';lock(false);});
})();

// DATA_ANALYST_UI_V1
(function(){
let epoch=0, controller=null, ready=false;
const ids=['data-file','data-preview','data-chart','data-analyze','data-x','data-y','data-kind','data-prompt'];
function lock(on){for(const id of ids)$(id).disabled=on;}
function clear(){epoch++;controller?.abort();controller=null;ready=false;lock(false);$('data-file').value='';$('data-controls').hidden=true;for(const id of ['data-stats','data-table','data-answer','data-meta','data-status'])$(id).replaceChildren();delete $('data-answer').dataset.raw;if(window.Plotly)Plotly.purge($('data-plot'));}
async function run(action,extra,render){const file=$('data-file').files[0];if(!file){$('data-status').textContent='Choose a dataset first.';return;}if(file.size>5*1024*1024){$('data-status').textContent='File exceeds 5 MB.';return;}if(controller)return;const v=epoch;controller=new AbortController();const form=new FormData();form.append('file',file);for(const [k,val] of Object.entries(extra))form.append(k,val);lock(true);$('data-status').textContent='Processing…';try{const d=await api('/api/agents/data/'+action,{method:'POST',body:form,signal:controller.signal});if(v!==epoch)return;await render(d);if(v===epoch)$('data-status').textContent='Completed.';}catch(e){if(v===epoch)$('data-status').textContent=e.message;}finally{if(v===epoch){controller=null;lock(false);}}}
$('data-clear').onclick=clear;
$('data-file').onchange=()=>{ready=false;$('data-controls').hidden=true;for(const id of ['data-stats','data-table','data-answer','data-meta','data-status'])$(id).replaceChildren();delete $('data-answer').dataset.raw;if(window.Plotly)Plotly.purge($('data-plot'));};
$('data-preview').onclick=()=>run('preview',{},d=>{const s=d.summary;const stats=$('data-stats');stats.replaceChildren();for(const [k,val] of [['Rows',s.rows],['Columns',s.columns],['Missing values',s.missing_values],['Duplicate rows',s.duplicate_rows]]){const b=document.createElement('div');b.className='stat';const n=document.createElement('b');n.textContent=val;const l=document.createElement('span');l.textContent=k;b.append(n,l);stats.append(b);}const table=document.createElement('table');const head=table.createTHead().insertRow();for(const k of s.column_names){const th=document.createElement('th');th.textContent=k;head.append(th);}const body=table.createTBody();for(const row of d.preview){const tr=body.insertRow();for(const k of s.column_names)tr.insertCell().textContent=row[k]??'';}$('data-table').replaceChildren(table);$('data-x').replaceChildren(...s.column_names.map(k=>new Option(k,k)));$('data-y').replaceChildren(...Object.keys(s.statistics).map(k=>new Option(k,k)));ready=true;$('data-controls').hidden=false;});
$('data-chart').onclick=()=>{if(!ready)return;run('chart',{x:$('data-x').value,y:$('data-y').value,kind:$('data-kind').value},async d=>{const nxChartEpoch=epoch;await nxLoadPlotly();if(nxChartEpoch!==epoch)return;await Plotly.react($('data-plot'),d.chart.data,{...d.chart.layout,autosize:true,height:380,template:undefined,paper_bgcolor:'transparent',plot_bgcolor:'transparent',font:{color:getComputedStyle($('data-work')).color}},{responsive:true,displaylogo:false});$('data-meta').textContent=d.sampled?'Chart uses first 500 rows.':'';});};
$('data-analyze').onclick=()=>{if(!ready)return;const prompt=$('data-prompt').value.trim();if(!prompt)return;run('analyze',{prompt},d=>{renderMarkdown($('data-answer'),d.answer);$('data-meta').textContent=d.model+' · Input: '+(d.input_tokens??'Unknown')+' · Output: '+(d.output_tokens??'Unknown')+' · Usage saved: '+(d.usage_saved?'Yes':'No');});};
$('logout').addEventListener('click',()=>{clear();$('data-work').hidden=true;});
})();

// MCP_DASHBOARD_V1
(()=>{let epoch=0,busy=false;const status=$('mcp-status'),result=$('mcp-result'),sel=$('mcp-select');function lock(v){busy=v;$('mcp-run').disabled=v;$('mcp-refresh').disabled=v;}async function load(){if(busy)return;const e=epoch;lock(true);status.textContent='Connecting…';try{const d=await api('/api/mcp/tools');if(e!==epoch)return;sel.replaceChildren();$('mcp-list').replaceChildren();for(const t of d.tools){const card=document.createElement('div');card.className='mcp-tool-card';const b=document.createElement('b');b.textContent=t.name;const p=document.createElement('p');p.textContent=t.permission;card.append(b,p);$('mcp-list').append(card);if(d.executable.includes(t.name))sel.add(new Option(t.name,t.name));}status.textContent='Connected | '+d.tools.length+' registered | '+sel.options.length+' available | '+(d.tools.length-sel.options.length)+' restricted';$('mcp-args').value='{}';}catch(err){if(e===epoch)status.textContent=err.message;}finally{if(e===epoch)lock(false);}}$('mcp-tab').onclick=()=>{showPage('mcp');load();};$('mcp-refresh').onclick=load;$('mcp-form').onsubmit=async e=>{e.preventDefault();if(busy)return;const v=epoch;lock(true);result.textContent='Running…';try{const args=JSON.parse($('mcp-args').value);const d=await api('/api/mcp/run',json('POST',{tool:sel.value,arguments:args}));if(v===epoch)result.textContent=JSON.stringify(d,null,2);}catch(err){if(v===epoch)result.textContent=err.message;}finally{if(v===epoch)lock(false);}};$('logout').addEventListener('click',()=>{epoch++;lock(false);result.textContent='';status.textContent='';sel.replaceChildren();$('mcp-list').replaceChildren();$('mcp-args').value='{}';});})();

;(()=>{
const el=id=>document.getElementById('sched-'+id), base='/api/scheduler/tasks';
let editing=null, busy=false, epoch=0;
const targets={agent:['research','coding','email','sql'],mcp:['calculate','get_current_datetime','get_project_info','github_repository_info','github_analyze_repository','github_languages','database_usage_stats','database_chat_stats','database_agent_stats']};
for(const [kind,names] of Object.entries(targets))for(const name of names)el('target').add(new Option(kind.toUpperCase()+' — '+name,kind+':'+name));
function fields(){const kind=el('target').value.split(':')[0],type=el('type').value;el('prompt-label').hidden=kind!=='agent';el('args-label').hidden=kind!=='mcp';el('min-label').hidden=type!=='interval';el('date-label').hidden=type!=='once';el('time-label').hidden=!['daily','weekly'].includes(type);el('days-label').hidden=type!=='weekly';}
function reset(){editing=null;el('form').reset();el('heading').textContent='Create scheduled task';fields();}
function node(tag,text){const n=document.createElement(tag);n.textContent=text;return n;}
function button(text,fn,disabled=false){const b=node('button',text);b.type='button';b.disabled=disabled;b.onclick=()=>act(fn);return b;}
async function act(fn){if(busy)return;busy=true;try{await fn();}catch(e){el('status').textContent=e.message;}finally{busy=false;}}
async function load(){const e=++epoch,d=await api(base);if(e!==epoch||$('scheduler-page').hidden)return;const ts=d.tasks;el('status').textContent=d.running?'Scheduler running':'Scheduler stopped';el('stats').replaceChildren(...[['Total',ts.length],['Active',ts.filter(t=>t.enabled).length],['Disabled',ts.filter(t=>!t.enabled).length],['Last run failed',ts.filter(t=>t.last_status==='failed').length]].map(([k,v])=>node('div',k+': '+v)));el('list').replaceChildren();for(const t of ts){const row=node('article','');row.className='sched-card';row.append(node('h4',t.name),node('p',t.target+' | '+t.schedule_type+' | '+(t.enabled?'Active':'Disabled')),node('p','Next run: '+(t.next_run?new Date(t.next_run).toLocaleString():'—')+' | Last status: '+(t.last_status||'—')));const actions=node('div','');actions.className='sched-actions';const change=async action=>{await api(base+'/'+t.id+'/'+action,{method:'POST',body:'{}'});await load();};actions.append(button(t.enabled?'Pause':'Resume',()=>change(t.enabled?'pause':'resume'),!d.running),button('Run Now',()=>change('run'),!d.running||!t.enabled||t.schedule_type==='once'),button('Edit',()=>edit(t)),button('History',()=>history(t)),button('Delete',async()=>{if(confirm('Delete task and its history?')){await api(base+'/'+t.id,{method:'DELETE'});el('history').replaceChildren();await load();}}));row.append(actions);el('list').append(row);}if(!ts.length)el('list').append(node('p','No scheduled tasks yet.'));}
function edit(t){editing=t.id;el('heading').textContent='Edit scheduled task';el('name').value=t.name;el('target').value=t.task_kind+':'+t.target;el('prompt').value=t.prompt;el('args').value=t.arguments;el('type').value=t.schedule_type;el('zone').value=t.timezone;const c=JSON.parse(t.schedule_config);el('min').value=c.minutes||30;el('date').value=(c.run_at||'').slice(0,16);el('time').value=String(c.hour??9).padStart(2,'0')+':'+String(c.minute??0).padStart(2,'0');el('days').value=c.days||'mon,fri';fields();el('form').scrollIntoView({behavior:'smooth'});}
async function history(t){const e=epoch,d=await api(base+'/'+t.id+'/history');if(e!==epoch||$('scheduler-page').hidden)return;el('history').replaceChildren(node('h4',t.name));for(const r of d.runs){let result=r.result||r.error||'';try{const parsed=JSON.parse(result);result=parsed.answer||JSON.stringify(parsed,null,2);}catch{}const details=node('details','');details.append(node('summary',r.status+' — '+r.started_at),node('pre',result));el('history').append(details);}if(!d.runs.length)el('history').append(node('p','No executions yet.'));}
el('form').onsubmit=e=>{e.preventDefault();act(async()=>{const [kind,target]=el('target').value.split(':'),type=el('type').value;let config={};if(type==='interval')config.minutes=Number(el('min').value);else if(type==='once')config.run_at=el('date').value;else{const [hour,minute]=el('time').value.split(':').map(Number);config={hour,minute};if(type==='weekly')config.days=el('days').value.trim();}const body={name:el('name').value,task_kind:kind,target,prompt:kind==='agent'?el('prompt').value:'',arguments:kind==='mcp'?JSON.parse(el('args').value):{},schedule_type:type,schedule_config:config,timezone:el('zone').value};await api(base+(editing===null?'':'/'+editing),{method:editing===null?'POST':'PATCH',body:JSON.stringify(body)});reset();await load();});};
el('target').onchange=fields;el('type').onchange=fields;el('cancel').onclick=reset;el('refresh').onclick=()=>act(load);$('scheduler-tab').onclick=()=>{showPage('scheduler');reset();el('history').replaceChildren();act(load);};$('logout').addEventListener('click',()=>{epoch++;reset();el('list').replaceChildren();el('history').replaceChildren();el('stats').replaceChildren();el('status').textContent='';});fields();
})();

// Notification center
(()=>{
 const bell=$('notification-bell'),panel=$('nt-panel'),list=$('nt-list'),status=$('nt-status');
 let epoch=0, pending=false;
 const active=()=>!$('workspace').hidden;
 function close(){panel.hidden=true;bell.setAttribute('aria-expanded','false');}
 function reset(){epoch++;pending=false;close();list.replaceChildren();status.textContent='';$('nt-count').hidden=true;$('nt-count').textContent='';}
 async function refresh(){if(!active()||pending||document.hidden||!navigator.onLine)return;pending=true;const e=epoch;try{
 const d=await api('/api/notifications/unread');if(e!==epoch||!active())return;
 $('nt-count').textContent=d.count>99?'99+':String(d.count);$('nt-count').hidden=!d.count;
 if(!panel.hidden){const data=await api('/api/notifications');if(e!==epoch||!active()||panel.hidden)return;list.replaceChildren();
 for(const n of data.notifications){const item=document.createElement('article');item.className='nt-item'+(n.is_read?'':' nt-unread');const title=document.createElement('strong');title.textContent=n.title;const msg=document.createElement('p');msg.textContent=n.message;const time=document.createElement('small');time.textContent=n.created_at||'';const actions=document.createElement('div');actions.className='nt-actions';
 if(!n.is_read){const b=document.createElement('button');b.textContent='Mark read';b.onclick=()=>change('/api/notifications/'+n.id+'/read','PATCH');actions.append(b);}
 const del=document.createElement('button');del.textContent='Delete';del.onclick=()=>change('/api/notifications/'+n.id,'DELETE');actions.append(del);item.append(title,msg,time,actions);list.append(item);}
 if(!data.notifications.length)list.textContent='No notifications yet.';}
 status.textContent='';
 }catch(err){if(e===epoch&&active())status.textContent=err.message;}finally{if(e===epoch)pending=false;}}
 async function change(url,method){const e=epoch;try{await api(url,{method,body:JSON.stringify({})});if(e===epoch)await refresh();}catch(err){if(e===epoch)status.textContent=err.message;}}
 bell.onclick=()=>{if(!panel.hidden){close();return;}panel.hidden=false;bell.setAttribute('aria-expanded','true');refresh();};
 $('nt-close').onclick=close;$('nt-all').onclick=()=>change('/api/notifications/read-all','POST');$('nt-test').onclick=()=>change('/api/notifications/test','POST');
 document.addEventListener('keydown',e=>{if(e.key==='Escape')close();});
 document.addEventListener('click',e=>{if(!e.target.closest('.nt-wrap'))close();});
 new MutationObserver(()=>{reset();if(active())refresh();}).observe($('workspace'),{attributes:true,attributeFilter:['hidden']});

// NEXUS_SMART_POLLING_V11

let notificationTimer = null;
const mobilePolling = matchMedia('(max-width: 780px)');

function schedulePolling(immediate=false){
    clearTimeout(notificationTimer);
    if(!active() || document.hidden || !navigator.onLine) return;

    if(immediate) refresh();

    const delay = mobilePolling.matches && panel.hidden
        ? 60000 : 30000;

    notificationTimer = setTimeout(
        ()=>schedulePolling(true), delay
    );
}

document.addEventListener('visibilitychange',
    ()=>schedulePolling(!document.hidden));

window.addEventListener('online',()=>schedulePolling(true));
window.addEventListener('offline',()=>schedulePolling());

mobilePolling.addEventListener('change',()=>schedulePolling());

new MutationObserver(()=>schedulePolling()).observe(
    $('workspace'),{attributes:true,attributeFilter:['hidden']}
);

new MutationObserver(()=>schedulePolling()).observe(
    panel,{attributes:true,attributeFilter:['hidden']}
);

schedulePolling(true);

})();

// Telegram pairing (no report delivery yet)
(()=>{
 const root=$('tg-link'),workspace=$('workspace'),out=$('tg-link-status'),cmd=$('tg-link-code'),bot=$('tg-link-bot');
 let busy=false,epoch=0;
 function clear(){cmd.textContent='';bot.textContent='';bot.removeAttribute('href');}
 function render(d){out.textContent=d.linked?(d.automatic_delivery?'Telegram linked. Scheduled report delivery enabled.':d.delivery_opt_in?'Telegram linked. Delivery disabled in server configuration.':'Telegram linked. Scheduled report delivery off.'):d.pending?'Send the linking command in your private bot chat, then click Verify.':'Telegram not linked.'; $('tg-link-start').hidden=d.linked;$('tg-link-verify').hidden=d.linked;$('tg-link-delete').hidden=!d.linked&&!d.pending;const delivery=$('tg-link-delivery');delivery.hidden=!d.linked;delivery.textContent=d.delivery_opt_in?'Disable scheduled reports':'Enable scheduled reports';delivery.dataset.enabled=d.delivery_opt_in?'true':'false';if(d.linked)clear();}
 async function action(path='',method='GET',body={}){if(busy||workspace.hidden)return;busy=true;const e=epoch;for(const b of root.querySelectorAll('button'))b.disabled=true;try{const d=await api('/api/telegram/link'+path,method==='GET'?{}:{method,body:JSON.stringify(body)});if(e!==epoch||workspace.hidden)return;if(path==='/start'){cmd.textContent=d.command;bot.textContent='Open @'+d.bot_username;bot.href='https://t.me/'+d.bot_username;render({linked:false,pending:true});}else if(method==='DELETE'){clear();render({linked:false,pending:false});}else render(d);}catch(err){if(e===epoch&&!workspace.hidden)out.textContent=err.message;}finally{if(e===epoch){busy=false;for(const b of root.querySelectorAll('button'))b.disabled=false;}}}
 $('tg-link-start').onclick=()=>action('/start','POST');$('tg-link-verify').onclick=()=>action('/verify','POST');$('tg-link-delete').onclick=()=>{if(confirm('Remove Telegram linking?'))action('','DELETE');};$('tg-link-refresh').onclick=()=>action();$('tg-link-delivery').onclick=()=>{const enabled=$('tg-link-delivery').dataset.enabled!=='true';if(!enabled||confirm('Send future scheduled task results to your linked Telegram chat? Results may contain private information and will leave Agentic Nexus.'))action('/delivery','POST',{enabled});};
 $('notification-bell').addEventListener('click',()=>{if(!$('nt-panel').hidden)action();});
 new MutationObserver(()=>{epoch++;busy=false;clear();out.textContent='';for(const b of root.querySelectorAll('button'))b.disabled=false;}).observe(workspace,{attributes:true,attributeFilter:['hidden']});
})();

// UNIVERSAL_AI_RESPONSE_DELIVERY_V1
(() => {

    const selectors = [
        '.message.assistant .message-content',
        '.gh-chat-answer',
        '#gh-ai-report',
        '#gh-arch-report'
    ].join(',');

    function addResponseDelivery(element) {

        const answer = String(
            element.dataset.raw || ''
        ).trim();

        if (!answer) return;

        const root = element.closest('.message.assistant')
            || element;

        if (root.querySelector(
            ':scope > .agent-delivery-panel'
        )) return;

        let type = 'chat';

        if (element.closest('#github-page')) {
            type = 'github';
        }

        showAgentDelivery(
            api,
            json,
            toast,
            {answer: answer},
            '',
            type,
            root
        );
    }

    let timer;

    const observer = new MutationObserver(() => {

        clearTimeout(timer);

        timer = setTimeout(() => {

            document.querySelectorAll(selectors)
                .forEach(addResponseDelivery);

        }, 500);

    });

    observer.observe(document.body, {
        childList: true,
        subtree: true,
        attributes: true,
        attributeFilter: ['data-raw']
    });

    document.querySelectorAll(selectors)
        .forEach(addResponseDelivery);

})();



// GLOBAL_AI_PROCESSING_V2

(() => {

    const originalApi = api;

    const operations = [

        [/\/api\/email\/send/, 'Sending Email'],
        [/\/api\/email\//, 'Processing Email Request'],
        [/\/api\/agents\/delivery\/telegram/, 'Sending Telegram Message'],
        [/\/api\/telegram\//, 'Processing Telegram Request'],

        [/\/api\/github\/ai-analyze/, 'Analyzing Repository with AI'],
        [/\/api\/github\/ask/, 'Generating Repository Answer'],
        [/\/api\/github\/architecture/, 'Generating Architecture'],
        [/\/api\/github\/report/, 'Generating PDF Report'],
        [/\/api\/github\/repository/, 'Loading GitHub Repository'],
        [/\/api\/github\/analyze/, 'Analyzing Repository'],
        [/\/api\/github\/search/, 'Searching Repository'],
        [/\/api\/github\/file/, 'Reading Source File'],
        [/\/api\/github\/reports/, 'Loading Saved Reports'],

        [/\/api\/agents\/data\//, 'Processing Dataset'],
        [/\/api\/agents\//, 'Processing AI Agent Request'],

        [/\/api\/mcp/, 'Executing MCP Tool'],
        [/\/api\/workflows/, 'Executing Workflow'],
        [/\/api\/scheduler/, 'Processing Scheduled Task'],

        [/\/api\/documents/, 'Processing Document'],
        [/\/api\/knowledge-base/, 'Processing Knowledge Base'],

        [/\/api\/search/, 'Searching Information'],
        [/\/api\/chat/, 'Processing Conversation'],
        [/\/api\/.*pdf/, 'Generating PDF Document']

    ];

    api = async function(url, opts = {}) {

        const path = new URL(
            url, window.location.href
        ).pathname;

        // WEBSITE_LOADER_EXCLUSION_V1
        if (path === '/api/website-testing/run') {
            return originalApi(url, opts);
        }

        if (!path.startsWith('/api/')) {
            return originalApi(url, opts);
        }

        const operation = operations.find(
            item => item[0].test(path)
        );

        const titleText = operation
            ? operation[1]
            : 'Processing Request';

        const panel = document.createElement('section');

        panel.className = 'ai-processing-panel';
        panel.setAttribute('role', 'status');

        const title = document.createElement('strong');
        title.textContent = titleText;

        const status = document.createElement('p');
        status.textContent = 'Sending request to server...';
        status.setAttribute('aria-live', 'polite');

        const elapsed = document.createElement('small');

        const bar = document.createElement('div');
        bar.className = 'ai-processing-bar';

        panel.append(title, status, bar, elapsed);

        const started = performance.now();

        let visible = false;

        const showTimer = setTimeout(() => {

            visible = true;
            document.body.append(panel);

        }, 800);

        const timer = setInterval(() => {

            const seconds = Math.floor(
                (performance.now() - started) / 1000
            );

            elapsed.textContent =
                'Elapsed time: ' + seconds + ' seconds';

            if (seconds >= 2) {
                status.textContent =
                    'Waiting for server response...';
            }

        }, 1000);

        try {

            const result = await originalApi(url, opts);

            status.textContent = 'Request completed successfully.';

            panel.classList.add('processing-complete');

            return result;

        } catch (error) {

            status.textContent = 'Request failed: ' + error.message;

            panel.classList.add('processing-error');

            throw error;

        } finally {

            clearTimeout(showTimer);
            clearInterval(timer);

            bar.remove();

            if (visible) {
                setTimeout(() => panel.remove(), 3000);
            }

        }

    };

})();





// GITHUB_REAL_SSE_FRONTEND_V1

(() => {

    const originalApi = api;

    const operations = {
        '/api/github/ai-analyze': {
            title: 'Analyzing repository with AI',
            status: 'gh-ai-status',
            output: 'gh-ai-report'
        },
        '/api/github/ask': {
            title: 'Generating repository answer',
            status: 'gh-chat-status',
            output: 'gh-chat-messages'
        },
        '/api/github/architecture': {
            title: 'Generating project architecture',
            status: 'gh-arch-status',
            output: 'gh-arch-report'
        }
    };

    function scrollTo(element) {

        if (!element?.isConnected ||
            !element.getClientRects().length) return;

        element.scrollIntoView({
            behavior: matchMedia(
                '(prefers-reduced-motion: reduce)'
            ).matches ? 'auto' : 'smooth',
            block: 'start'
        });
    }

    api = async function(url, options = {}) {

        const path = new URL(
            url, location.href
        ).pathname;

        const operation = operations[path];

        if (!operation ||
            String(options.method || 'GET').toUpperCase() !== 'POST') {
            return originalApi(url, options);
        }

        const anchor = document.getElementById(
            operation.status
        );

        if (!anchor) {
            return originalApi(url, options);
        }

        const progressId = crypto.randomUUID();

        const panel = document.createElement('section');
        panel.className = 'inline-live-progress';
        panel.setAttribute('role', 'status');

        const heading = document.createElement('div');
        heading.className = 'inline-progress-heading';

        const spinner = document.createElement('span');
        spinner.className = 'inline-spinner';

        const title = document.createElement('strong');
        title.textContent = operation.title;

        heading.append(spinner, title);

        const status = document.createElement('p');
        status.textContent = 'Connecting to server...';
        status.setAttribute('aria-live', 'polite');

        const steps = document.createElement('div');

        const bar = document.createElement('div');
        bar.className = 'ai-processing-bar';

        const elapsed = document.createElement('small');
        elapsed.textContent = 'Elapsed time: 0 seconds';

        panel.append(
            heading, status, steps, bar, elapsed
        );

        anchor.after(panel);

        const started = performance.now();

        const timer = setInterval(() => {
            elapsed.textContent = 'Elapsed time: ' +
                Math.floor(
                    (performance.now() - started) / 1000
                ) + ' seconds';
        }, 1000);

        scrollTo(panel);

        let events = null;
        let completed = false;
        let previous = '';

        try {

            try {

                events = new EventSource(
                    '/api/progress/' + progressId
                );

                events.addEventListener('progress', event => {

                    try {

                        const data = JSON.parse(event.data);

                        if (previous &&
                            previous !== data.message) {

                            const row = document.createElement('p');
                            row.textContent = previous;
                            steps.append(row);

                            if (steps.children.length > 10) {
                                steps.firstElementChild.remove();
                            }
                        }

                        previous = data.message;
                        status.textContent = data.message;

                    } catch (error) {
                        console.warn('Invalid progress event');
                    }
                });

                events.onerror = () => {
                    status.textContent =
                        'Live updates unavailable. Waiting for result...';
                };

            } catch (error) {
                status.textContent = 'Waiting for server response...';
            }

            const headers = new Headers(options.headers || {});
            headers.set('X-Progress-ID', progressId);

            const result = await originalApi(url, {
                ...options,
                headers: Object.fromEntries(headers.entries())
            });

            completed = true;

            return result;

        } finally {

            events?.close();
            clearInterval(timer);
            panel.remove();

            if (completed) {

                requestAnimationFrame(() => {
                    requestAnimationFrame(() => {

                        let output = document.getElementById(
                            operation.output
                        );

                        if (path === '/api/github/ask') {
                            output = output?.querySelector(
                                '.gh-chat-answer:last-of-type'
                            ) || output;
                        }

                        scrollTo(output);
                    });
                });

            } else {
                requestAnimationFrame(() => scrollTo(anchor));
            }
        }

    };

})();



// NEXUS_EMAIL_SUCCESS_TOAST_V1
function showEmailSuccess() {
    document.getElementById('nexus-email-success')?.remove();

    const box = document.createElement('div');
    box.id = 'nexus-email-success';
    box.setAttribute('role', 'status');

    box.innerHTML = `
        <strong style="color:#22c55e;font-size:16px;">
            &#10003; Email sent successfully
        </strong>
        <div style="margin-top:9px;">
            Your email has been sent successfully.
        </div>
    `;

    Object.assign(box.style, {
        position: 'fixed',
        right: '24px',
        bottom: '24px',
        zIndex: '2147483647',
        background: 'var(--panel, #191e2d)',
        color: 'var(--text, #ffffff)',
        border: '1px solid #22c55e',
        borderRadius: '14px',
        padding: '18px 22px',
        maxWidth: 'calc(100vw - 48px)',
        boxShadow: '0 8px 30px rgba(0,0,0,.25)',
        pointerEvents: 'none'
    });

    
    const modal = document.querySelector('dialog[open]');

    if (modal) {
        modal.appendChild(box);
    } else {
        document.body.appendChild(box);
    }

    box.style.zIndex = '2147483647';
    box.style.filter = 'none';
    box.style.opacity = '1';

    setTimeout(() => box.remove(), 5000);
}
