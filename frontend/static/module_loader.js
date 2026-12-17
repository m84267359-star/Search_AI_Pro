
// NEXUS_ON_DEMAND_MODULES_V20
(() => {
    'use strict';

    const modules = {
    "workflow-builder-tab": [
        "/static/workflow/node_editor.js?v=1",
        "/static/workflow/builder.js?v=a1ac692b32bc"
    ],
    "code-studio-tab": [
        "/static/code_studio.js?v=lazy-loading-7"
    ],
    "jobs-tab": [
        "/static/job_agent.js?v=2"
    ],
    "website-testing-tab": [
        "/static/website_testing.js?v=35"
    ]
};
    const requests = new Map();
    const ready = new Set();

    let navigation = 0;

    function loadScript(url) {
        if (requests.has(url)) {
            return requests.get(url);
        }

        const promise = new Promise((resolve, reject) => {
            const script = document.createElement('script');

            script.src = url;
            script.async = false;

            script.onload = () => resolve();

            script.onerror = () => {
                script.remove();
                reject(new Error('Unable to load ' + url));
            };

            document.head.append(script);
        }).catch(error => {
            requests.delete(url);
            throw error;
        });

        requests.set(url, promise);
        return promise;
    }


    // NEXUS_LAZY_CSS_V21

    const moduleStyles = {
    "workflow-builder-tab": "/static/workflow/workflow.css?v=8a9571b540d1",
    "code-studio-tab": "/static/code_studio.css?v=local-runner-1",
    "jobs-tab": "/static/job_agent.css?v=2",
    "website-testing-tab": "/static/website_testing.css?v=35"
};
    const styleRequests = new Map();

    function loadStyle(url) {

        if (!url) return Promise.resolve();

        if (styleRequests.has(url)) {
            return styleRequests.get(url);
        }

        const promise = new Promise((resolve, reject) => {

            const link = document.createElement('link');

            link.rel = 'stylesheet';
            link.href = url;

            link.onload = () => resolve();

            link.onerror = () => {
                link.remove();
                reject(new Error('Unable to load module styles'));
            };

            document.head.append(link);

        }).catch(error => {
            styleRequests.delete(url);
            throw error;
        });

        styleRequests.set(url, promise);

        return promise;
    }

async function loadModule(id) {
        await loadStyle(moduleStyles[id]);
        for (const url of modules[id]) {
            await loadScript(url);
        }

        ready.add(id);
    }

    document.addEventListener('click', async event => {
        const button = event.target.closest?.('button');

        if (!button) return;

        const id = button.id;

        if (!modules[id]) {
            if (button.closest('.sidebar') ||
                button.matches('[data-prompt]')) {
                navigation++;
            }
            return;
        }

        const ticket = ++navigation;

        if (ready.has(id)) return;

        event.preventDefault();
        event.stopImmediatePropagation();

        const workspace = document.getElementById('workspace');

        if (!workspace || workspace.hidden) return;

        // NEXUS_V24: shared requests; latest navigation wins.

        button.dataset.nxLoading = 'true';
        button.setAttribute('aria-busy', 'true');

        try {
            toast('Loading workspace module...');

            await loadModule(id);

            if (ticket !== navigation ||
                workspace.hidden) return;

            button.click();

        } catch (error) {
            toast(error.message + '. Please try again.');
            console.error(error);

        } finally {
            delete button.dataset.nxLoading;
            button.removeAttribute('aria-busy');
        }

    }, true);

    const workspace = document.getElementById('workspace');

    if (workspace) {
        new MutationObserver(() => {
            if (workspace.hidden) navigation++;
        }).observe(workspace, {
            attributes: true,
            attributeFilter: ['hidden']
        });
    }
})();
