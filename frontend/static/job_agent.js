(() => {
    'use strict';
    const $ = id => document.getElementById(id);
    const countries = ('AD AE AF AG AI AL AM AO AQ AR AS AT AU AW AX AZ BA BB BD BE BF BG BH BI BJ BL BM BN BO BQ BR BS BT BV BW BY BZ CA CC CD CF CG CH CI CK CL CM CN CO CR CU CV CW CX CY CZ DE DJ DK DM DO DZ EC EE EG EH ER ES ET FI FJ FK FM FO FR GA GB GD GE GF GG GH GI GL GM GN GP GQ GR GS GT GU GW GY HK HM HN HR HT HU ID IE IL IM IN IO IQ IR IS IT JE JM JO JP KE KG KH KI KM KN KP KR KW KY KZ LA LB LC LI LK LR LS LT LU LV LY MA MC MD ME MF MG MH MK ML MM MN MO MP MQ MR MS MT MU MV MW MX MY MZ NA NC NE NF NG NI NL NO NP NR NU NZ OM PA PE PF PG PH PK PL PM PN PR PS PT PW PY QA RE RO RS RU RW SA SB SC SD SE SG SH SI SJ SK SL SM SN SO SR SS ST SV SX SY SZ TC TD TF TG TH TJ TK TL TM TN TO TR TT TV TW TZ UA UG UM US UY UZ VA VC VE VG VI VN VU WF WS YE YT ZA ZM ZW').split(' ');
    const labels = new Map(), codes = new Map();
    const regionNames = new Intl.DisplayNames(['en'], {type: 'region'});
    for (const code of countries) {
        const label = regionNames.of(code);
        if (label && label !== code) {
            labels.set(code, label);
            codes.set(label.toLowerCase(), code);
            const option = document.createElement('option');
            option.value = label;
            $('job-country-options').append(option);
        }
    }

    const statuses = [
        ['saved', 'Saved'], ['draft', 'Draft'], ['ready_to_apply', 'Ready to Apply'],
        ['awaiting_confirmation', 'Awaiting Confirmation'], ['submitted', 'Submitted'],
        ['submission_failed', 'Submission Failed'], ['under_review', 'Under Review'],
        ['interview_scheduled', 'Interview Scheduled'], ['rejected', 'Rejected'],
        ['selected', 'Selected'], ['withdrawn', 'Withdrawn'],
    ];
    let profileRecord = null, preferences = {}, locations = [], jobs = [], savedPage = 1;
    let currentPage = 1, activeJob = null, applicationId = null, applicationFields = {};
    let selectedView = 'search', provider = null;
    // CAREER_WIZARD_V1
    let careerStep = 1;
    function showCareerStep(step) {
        if (step > 1 && !profileRecord) return toast('Upload and analyze your resume first.');
        careerStep = step;
        $('job-search-view').dataset.careerStep = String(step);
        document.querySelectorAll('.career-steps button').forEach(el => {
            const n = Number(el.dataset.careerStep);
            el.classList.toggle('active', n === step);
            el.classList.toggle('done', n < step);
            if (n === step) el.setAttribute('aria-current','step'); else el.removeAttribute('aria-current');
            el.disabled = n > 1 && !profileRecord;
        });
    }
    function syncCareerExperience() {
        document.querySelectorAll('[data-career-experience]').forEach(el => el.setAttribute('aria-pressed', String(el.dataset.careerExperience === $('job-experience-type').value)));
    }
    document.querySelectorAll('[data-career-step]').forEach(el => el.addEventListener('click', () => showCareerStep(Number(el.dataset.careerStep))));
    document.querySelectorAll('[data-career-experience]').forEach(el => el.addEventListener('click', () => {
        $('job-experience-type').value = el.dataset.careerExperience;
        $('job-experience-type').dispatchEvent(new Event('change'));
    }));
    $('job-experience-type').addEventListener('change', syncCareerExperience);
    const drop = $('career-drop'), fileInput = $('job-resume-file');
    fileInput.addEventListener('change', () => { $('career-file-name').textContent = fileInput.files[0]?.name || ''; });
    ['dragover','dragenter'].forEach(name => drop.addEventListener(name,e => {e.preventDefault();drop.classList.add('dragging');}));
    drop.addEventListener('dragleave', () => drop.classList.remove('dragging'));
    drop.addEventListener('drop', e => {
        e.preventDefault(); drop.classList.remove('dragging');
        const file = e.dataTransfer.files[0];
        if (!file || !/\.(pdf|docx|txt)$/i.test(file.name)) return toast('Choose a PDF, DOCX or TXT resume.');
        const transfer = new DataTransfer(); transfer.items.add(file); fileInput.files = transfer.files;
        fileInput.dispatchEvent(new Event('change'));
    });
    $('career-continue').addEventListener('click', async () => {
        try {
            const result = await api('/api/jobs/profile', json('PUT', {profile:readProfileEditor(),linkedin_url:$('job-linkedin-url').value.trim()}));
            profileRecord.profile = result.profile; profileRecord.linkedin_url = result.linkedin_url;
            const roles = await api('/api/jobs/roles');
            if (!preferences.preferred_roles?.length) $('job-roles').value = (roles.roles || []).filter(x=>x.toLowerCase() !== 'professional').join(', ');
            showCareerStep(2);
        } catch(error) { toast(error.message); }
    });
    showCareerStep(1); syncCareerExperience();
    const text = (tag, value, cls) => {
        const item = document.createElement(tag);
        item.textContent = value == null ? '' : String(value);
        if (cls) item.className = cls;
        return item;
    };
    const button = (label, fn, cls) => {
        const item = text('button', label, cls);
        item.type = 'button';
        item.addEventListener('click', fn);
        return item;
    };
    const setStatus = (id, value) => { $(id).textContent = value || ''; };


    // CAREER_RESUME_CLEAR_V1

    const clearResumeButton = document.createElement('button');
    clearResumeButton.type = 'button';
    clearResumeButton.id = 'career-clear-resume';
    clearResumeButton.textContent = 'Clear Resume & Profile';
    clearResumeButton.hidden = true;

    const replaceResumeButton = document.createElement('button');
    replaceResumeButton.type = 'button';
    replaceResumeButton.id = 'career-replace-resume';
    replaceResumeButton.textContent = 'Replace Resume';
    replaceResumeButton.hidden = true;

    const resumeActions = document.createElement('div');
    resumeActions.className = 'career-resume-actions';

    resumeActions.append(
        replaceResumeButton,
        clearResumeButton
    );

    $('job-resume-upload').after(resumeActions);

    replaceResumeButton.addEventListener('click', () => {
        $('job-resume-file').click();
    });

    clearResumeButton.addEventListener('click', async () => {

        if ($('job-resume-upload').disabled) {
            return toast('Resume analysis is running.');
        }

        const confirmed = window.confirm(
            'Remove your saved resume and all extracted profile details? Saved jobs and application history will remain unchanged.'
        );

        if (!confirmed) return;

        clearResumeButton.disabled = true;
        replaceResumeButton.disabled = true;
        $('job-resume-upload').disabled = true;
        $('job-profile-save').disabled = true;

        if ($('career-continue')) {
            $('career-continue').disabled = true;
        }

        try {
            await api('/api/jobs/profile', {
                method: 'DELETE'
            });

            profileRecord = null;

            $('job-resume-file').value = '';
            $('job-linkedin-url').value = '';
            $('job-linkedin-information').value = '';
            $('job-roles').value = '';

            if ($('career-file-name')) {
                $('career-file-name').textContent = '';
            }

            renderProfile(null);

            $('job-results').replaceChildren();

            setStatus('job-search-status', '');

            setStatus(
                'job-resume-status',
                'Resume and profile cleared successfully. Upload a new resume to continue.'
            );

            toast('Resume and profile cleared');

        } catch (error) {
            setStatus('job-resume-status', error.message);
            toast(error.message);

        } finally {
            clearResumeButton.disabled = false;
            replaceResumeButton.disabled = false;
            $('job-resume-upload').disabled = false;
            $('job-profile-save').disabled = false;

            if ($('career-continue')) {
                $('career-continue').disabled = false;
            }
        }
    });

    function renderProfile(record) {
        profileRecord = record;
        clearResumeButton.hidden = !record;
        replaceResumeButton.hidden = !record;
        const root = $('job-profile-editor');
        root.replaceChildren();
        $('job-profile-save').hidden = !record;
        $('career-continue').hidden = !record;
        showCareerStep(record ? careerStep : 1);
        if (!record) {
            root.append(text('p', 'Upload a resume to extract and review your profile.'));
            return;
        }
        $('job-linkedin-url').value = record.linkedin_url || '';
        const profile = record.profile || {};
        root.append(text('p', record.filename + ' · Upload another resume to replace this profile.'));
        for (const key of ['name', 'email', 'phone', 'years_experience', 'qualifications', 'skills', 'experience',
            'projects', 'certifications', 'previous_companies', 'professional_domains']) {
            const label = text('label', key.replaceAll('_', ' ').replace(/\b\w/g, x => x.toUpperCase()));
            let input;
            if (Array.isArray(profile[key])) {
                input = document.createElement('textarea');
                input.rows = Math.min(7, Math.max(2, profile[key].length));
                input.value = profile[key].join('\n');
                input.dataset.array = 'true';
            } else {
                input = document.createElement('input');
                input.value = profile[key] == null ? '' : profile[key];
                input.type = key === 'email' ? 'email' : key === 'years_experience' ? 'number' : 'text';
                if (key === 'years_experience') {
                    input.min = '0'; input.max = '80'; input.step = '0.5';
                }
            }
            input.dataset.profileKey = key;
            label.append(input);
            root.append(label);
        }
    }

    function readProfileEditor() {
        const result = {};
        document.querySelectorAll('#job-profile-editor [data-profile-key]').forEach(input => {
            const key = input.dataset.profileKey;
            if (input.dataset.array) result[key] = input.value.split(/\r?\n/).map(x => x.trim()).filter(Boolean);
            else if (key === 'years_experience') result[key] = input.value === '' ? null : Number(input.value);
            else result[key] = input.value.trim();
        });
        return result;
    }

    function countryToCode() {
        const typed = $('job-country').value.trim().toLowerCase();
        if (/^[a-z]{2}$/.test(typed)) return typed;
        return codes.get(typed) || '';
    }

    function renderLocations() {
        const root = $('job-locations');
        root.replaceChildren();
        locations.forEach((location, index) => {
            const chip = text('span', location, 'job-chip');
            chip.append(button('×', () => {
                locations.splice(index, 1);
                renderLocations();
            }));
            root.append(chip);
        });
        $('job-location-input').disabled = $('job-anywhere').checked;
    }

    function readChecks(name) {
        return [...document.querySelectorAll(`input[name="${name}"]:checked`)].map(item => item.value);
    }

    function fillPreferences(value) {
        preferences = value || {};
        $('job-experience-type').value = preferences.experience_type || 'fresher';
        $('job-years').value = preferences.years_experience ?? '';
        $('job-years-wrap').hidden = $('job-experience-type').value !== 'experienced';
        const code = (preferences.country || '').toUpperCase();
        $('job-country-code').value = code;
        $('job-country').value = labels.get(code) || '';
        locations = Array.isArray(preferences.locations) ? [...preferences.locations] : [];
        $('job-anywhere').checked = Boolean(preferences.anywhere);
        $('job-salary').value = preferences.salary_min ?? '';
        $('job-roles').value = (preferences.preferred_roles || []).join(', ');
        $('job-relocation').checked = Boolean(preferences.relocation);
        $('job-visa').checked = Boolean(preferences.visa_sponsorship);
        for (const input of document.querySelectorAll('input[name="job-work-mode"]')) {
            input.checked = (preferences.work_modes || []).includes(input.value);
        }
        for (const input of document.querySelectorAll('input[name="job-employment"]')) {
            input.checked = (preferences.employment_types || []).includes(input.value);
        }
        renderLocations();
        syncCareerExperience();
    }

    async function loadProvider() {
        provider = await api('/api/jobs/provider');
        $('job-provider-badge').textContent = provider.configured ? 'Adzuna connected' : 'Provider setup required';
        $('job-provider-badge').classList.toggle('configured', provider.configured);
        $('job-provider-notice').textContent = provider.configured
            ? 'Jobs come from Adzuna. Each listing links to its original source. No LinkedIn scraping or automatic application submission is used.'
            : 'Job search needs ADZUNA_APP_ID and ADZUNA_APP_KEY. Resume analysis and preferences remain available until configured.';
    }

    async function loadWorkspace() {
        try { await loadProvider(); } catch (error) { setStatus('job-provider-badge', 'Provider status unavailable'); setStatus('job-provider-notice', error.message); }
        try {
            const [resume, pref, roles] = await Promise.all([
                api('/api/jobs/profile'), api('/api/jobs/preferences'), api('/api/jobs/roles'),
            ]);
            renderProfile(resume.resume);
            fillPreferences(pref.preferences);
            if (!preferences.preferred_roles?.length) $('job-roles').value = (roles.roles || []).join(', ');
            await loadJobs(1);
        } catch (error) {
            setStatus('job-resume-status', error.message);
        }
    }

    function renderJobs(root, data) {
        root.replaceChildren();
        if (!data.length) {
            root.append(text('p', 'No matching job listings yet. Use Search jobs to discover current vacancies.'));
            return;
        }
        for (const job of data) {
            const card = document.createElement('article');
            card.className = 'job-result-card';
            const heading = document.createElement('div');
            heading.className = 'job-result-heading';
            const identity = document.createElement('div');
            identity.append(text('h4', job.title), text('p', `${job.company || 'Company not listed'} · ${job.location || 'Location not listed'}`));
            const match = (job.match || {}).match_percent;
            const badge = text('strong', match == null ? 'Match —' : `${match}% match`, 'job-match');
            heading.append(identity, badge);
            card.append(heading);
            const facts = [
                job.salary_min || job.salary_max ? `Salary: ${job.salary_min || ''}${job.salary_max ? '–' + job.salary_max : ''}` : '',
                job.contract_type ? `Type: ${job.contract_type.replaceAll('_', ' ')}` : '',
                job.created ? `Posted: ${new Date(job.created).toLocaleDateString()}` : '',
                `Source: ${job.source || 'Unknown'}`,
                job.availability_verified ? 'Provider listing verified at search time' : '',
            ].filter(Boolean);
            card.append(text('p', facts.join(' · '), 'job-facts'));
            if (job.skills?.length) card.append(text('p', `Required skills found: ${job.skills.join(', ')}`, 'job-facts'));
            if (job.match) {
                const matchInfo = document.createElement('details');
                matchInfo.append(text('summary', 'Why this match'));
                matchInfo.append(text('p', 'Matched skills: ' + (job.match.matched_skills.join(', ') || 'None identified')));
                matchInfo.append(text('p', 'Missing skills: ' + (job.match.missing_skills.join(', ') || 'None identified')));
                matchInfo.append(text('p', `Eligibility: ${job.match.eligible === null ? 'Review required' : job.match.eligible ? 'Experience requirement met' : 'Experience requirement not met'}`));
                for (const reason of job.match.reasons || []) matchInfo.append(text('p', reason));
                card.append(matchInfo);
            }
            const detail = document.createElement('details');
            detail.className = 'job-description';
            detail.append(text('summary', 'Job description'));
            detail.append(text('p', job.description || 'The source did not provide a description.'));
            card.append(detail);
            const actions = document.createElement('div');
            actions.className = 'job-actions';
            actions.append(button('View Details', () => { detail.open = !detail.open; }));
            actions.append(button(job.saved ? 'Saved' : 'Save Job', () => toggleSaved(job), job.saved ? 'saved' : ''));
            actions.append(button('Apply', () => openApplication(job), 'primary'));
            actions.append(button('Interview Prep', async () => {
                try {
                    const result = await api(`/api/jobs/${encodeURIComponent(job.id)}/interview-preparation`);
                    const prep = result.preparation;
                    const panel = document.createElement('details');
                    panel.open = true;
                    panel.append(text('summary', 'Interview practice topics'));
                    panel.append(text('p', `Practice topics from the listing: ${prep.practice_topics.join(', ') || 'No skills published by source'}`));
                    panel.append(text('p', `Your resume skills: ${prep.resume_skills.join(', ') || 'No skills reviewed yet'}`));
                    card.append(panel);
                } catch (error) { toast(error.message); }
            }));
            const link = document.createElement('a');
            link.textContent = 'Original listing';
            link.href = job.url;
            link.target = '_blank';
            link.rel = 'noopener noreferrer';
            link.className = 'job-source-link';
            actions.append(link);
            card.append(actions);
            root.append(card);
        }
    }

    async function loadJobs(page = 1, saved = false) {
        const query = $('job-search-query').value.trim();
        const sort = $('job-sort').value;
        const response = await api(`/api/jobs/list?page=${page}&sort=${encodeURIComponent(sort)}&saved=${saved}&q=${encodeURIComponent(query)}`);
        jobs = response.jobs || [];
        if (saved) renderJobs($('job-saved-results'), jobs);
        else renderJobs($('job-results'), jobs);
        $('job-page-label').textContent = `Page ${page} · ${response.total} jobs`;
        $('job-page-prev').disabled = page <= 1;
        $('job-page-next').disabled = page * response.page_size >= response.total;
        currentPage = page;
        savedPage = page;
    }

    async function toggleSaved(job) {
        try {
            if (job.saved) await api(`/api/jobs/saved/${encodeURIComponent(job.id)}`, {method: 'DELETE'});
            else await api('/api/jobs/saved', json('POST', {job_id: job.id}));
            job.saved = !job.saved;
            renderJobs(selectedView === 'saved' ? $('job-saved-results') : $('job-results'), jobs);
        } catch (error) { toast(error.message); }
    }

    function savePreferencePayload() {
        const code = countryToCode();
        if (!code) throw Error('Choose a country from the country suggestions.');
        $('job-country-code').value = code.toUpperCase();
        const experience = $('job-experience-type').value;
        return {
            experience_type: experience,
            years_experience: experience === 'experienced' ? Number($('job-years').value) : 0,
            country: code,
            locations: locations,
            anywhere: $('job-anywhere').checked,
            work_modes: readChecks('job-work-mode'),
            employment_types: readChecks('job-employment'),
            salary_min: $('job-salary').value === '' ? null : Number($('job-salary').value),
            preferred_roles: $('job-roles').value.split(',').map(x => x.trim()).filter(Boolean),
            relocation: $('job-relocation').checked,
            visa_sponsorship: $('job-visa').checked,
        };
    }

    function addLocation() {
        const value = $('job-location-input').value.trim();
        if (!value) return;
        if (locations.length >= 10) return toast('You can add up to 10 locations.');
        if (!locations.some(item => item.toLowerCase() === value.toLowerCase())) locations.push(value);
        $('job-location-input').value = '';
        renderLocations();
    }

    function fillApplicationFields(fields) {
        applicationFields = fields;
        const root = $('job-application-fields');
        root.replaceChildren();
        for (const key of ['name', 'email', 'phone', 'years_experience', 'linkedin_url', 'job_title', 'company']) {
            const label = text('label', key.replaceAll('_', ' ').replace(/\b\w/g, x => x.toUpperCase()));
            const input = document.createElement('input');
            input.dataset.applicationKey = key;
            input.value = fields[key] == null ? '' : fields[key];
            input.type = key === 'email' ? 'email' : key === 'years_experience' ? 'number' : 'text';
            label.append(input);
            root.append(label);
        }
        for (const key of ['qualifications', 'skills', 'experience', 'projects', 'certifications', 'previous_companies', 'professional_domains']) {
            const label = text('label', key.replaceAll('_', ' ').replace(/\b\w/g, x => x.toUpperCase()));
            const input = document.createElement('textarea');
            input.rows = 3;
            input.dataset.applicationKey = key;
            input.dataset.array = 'true';
            input.value = Array.isArray(fields[key]) ? fields[key].join('\n') : '';
            label.append(input);
            root.append(label);
        }
        const screening = document.createElement('section');
        screening.className = 'job-screening-editor';
        screening.append(text('h4', 'Employer screening questions'));
        screening.append(text('p', 'Add questions from the employer form and enter only accurate answers.', 'hint'));
        const questionList = document.createElement('div');
        questionList.dataset.screeningList = 'true';
        const addQuestion = () => {
            const row = document.createElement('div');
            row.className = 'job-screening-question';
            const question = document.createElement('input');
            question.placeholder = 'Screening question';
            question.maxLength = 300;
            question.dataset.screeningQuestion = 'true';
            const answer = document.createElement('textarea');
            answer.placeholder = 'Your answer';
            answer.rows = 2;
            answer.maxLength = 2000;
            answer.dataset.screeningAnswer = 'true';
            row.append(question, answer, button('Remove', () => row.remove()));
            questionList.append(row);
        };
        Object.entries(fields.screening_answers || {}).forEach(([question, answer]) => {
            addQuestion();
            const row = questionList.lastElementChild;
            row.querySelector('[data-screening-question]').value = question;
            row.querySelector('[data-screening-answer]').value = answer;
        });
        screening.append(questionList, button('Add screening question', addQuestion));
        root.append(screening);
    }

    function readApplicationFields() {
        const fields = {};
        document.querySelectorAll('#job-application-fields [data-application-key]').forEach(input => {
            const key = input.dataset.applicationKey;
            if (input.dataset.array) {
                fields[key] = input.value.split(/\r?\n/).map(x => x.trim()).filter(Boolean);
            } else if (key === 'years_experience') {
                fields[key] = input.value === '' ? null : Number(input.value);
            } else fields[key] = input.value.trim();
        });
        fields.screening_answers = {};
        document.querySelectorAll('#job-application-fields [data-screening-list] .job-screening-question').forEach(row => {
            const question = row.querySelector('[data-screening-question]').value.trim();
            const answer = row.querySelector('[data-screening-answer]').value;
            if (question) fields.screening_answers[question] = answer;
        });
        return fields;
    }

    function openApplication(job) {
        activeJob = job;
        applicationId = null;
        $('job-application-job').textContent = `${job.title} · ${job.company}`;
        $('job-application-status').textContent = '';
        $('job-application-confirm').hidden = true;
        $('job-application-save').textContent = 'Save draft & review';
        $('job-application-resume-choice').value = 'current';
        $('job-application-resume-upload').hidden = true;
        $('job-application-resume-file').value = '';
        const known = profileRecord?.profile || {};
        fillApplicationFields({
            ...known,
            email: known.email || $('user-email').textContent.trim(),
            linkedin_url: profileRecord?.linkedin_url || '',
            job_title: job.title,
            company: job.company,
            job_url: job.url,
            screening_answers: {},
        });
        $('job-cover-letter').value = '';
        $('job-application-dialog').showModal();
    }

    function tab(name) {
        selectedView = name;
        document.querySelectorAll('[data-job-tab]').forEach(item => {
            item.setAttribute('aria-selected', String(item.dataset.jobTab === name));
        });
        $('job-search-view').hidden = name !== 'search';
        $('job-saved-view').hidden = name !== 'saved';
        $('job-applications-view').hidden = name !== 'applications';
        if (name === 'saved') loadJobs(1, true).catch(error => toast(error.message));
        if (name === 'applications') loadApplications().catch(error => toast(error.message));
    }

    async function loadApplications() {
        const response = await api('/api/jobs/applications');
        const root = $('job-applications');
        root.replaceChildren();
        if (!response.applications.length) {
            root.append(text('p', 'No applications yet.'));
            return;
        }
        response.applications.forEach(application => {
            const card = document.createElement('article');
            card.className = 'job-application-row';
            card.append(text('h4', `${application.title} · ${application.company}`));
            card.append(text('p', `Status: ${statuses.find(([key]) => key === application.status)?.[1] || application.status}`));
            const select = document.createElement('select');
            statuses.forEach(([key, label]) => select.add(new Option(label, key)));
            select.value = application.status;
            const update = button('Update status', async () => {
                const next = select.value;
                let userConfirmed = false;
                if (next === 'submitted') {
                    userConfirmed = window.confirm('Confirm that you personally submitted this application on the employer website?');
                    if (!userConfirmed) return;
                }
                try {
                    await api(`/api/jobs/applications/${application.id}/status`, json('PUT', {
                        status: next, note: '', user_confirmed_submission: userConfirmed,
                    }));
                    await loadApplications();
                } catch (error) { toast(error.message); }
            });
            card.append(select, update);
            if (application.url) {
                const link = document.createElement('a');
                link.href = application.url;
                link.target = '_blank';
                link.rel = 'noopener noreferrer';
                link.textContent = 'Original listing';
                card.append(link);
            }
            root.append(card);
        });
    }

    async function runSearch(page) {

        // JOB_COUNTRY_FILTER_FIX_V1

        $('job-results').replaceChildren();
        $('job-page-label').textContent = '';
        $('job-page-prev').disabled = true;
        $('job-page-next').disabled = true;

        jobs = [];

        await loadProvider();

        const selectedCountry = countryToCode().toLowerCase();

        const supportedCountries = (
            provider.supported_countries || []
        ).map(code => code.toLowerCase());

        if (!provider.configured) {
            throw Error('Job search provider is not configured.');
        }

        if (!supportedCountries.includes(selectedCountry)) {
            const countryName = $('job-country').value;

            throw Error(
                'Job search is currently unavailable for '
                + countryName
                + '. Please select a supported country.'
            );
        }

        if (!profileRecord) throw Error('Upload and review your resume first.');
        if (!preferences.country) {
            const saved = await api('/api/jobs/preferences');
            preferences = saved.preferences;
        }
        if (!preferences.country) throw Error('Save your job preferences first.');
        const progressId = crypto.randomUUID();
        const source = new EventSource(`/api/progress/${progressId}`);
        source.addEventListener('progress', event => {
            try { setStatus('job-search-status', JSON.parse(event.data).message); } catch {}
        });
        setStatus('job-search-status', 'Searching Adzuna for current listings…');
        try {
            const roles = $('job-roles').value.split(',').map(x => x.trim()).filter(Boolean);
            const searchResponse = await api('/api/jobs/search', {
                method: 'POST',
                headers: {'X-Progress-ID': progressId},
                body: JSON.stringify({page, roles: roles.length ? roles : undefined}),
            });
            jobs = searchResponse.jobs || [];
            renderJobs($('job-results'), jobs);

            currentPage = page;

            $('job-page-label').textContent =
                `Page ${page} - ${jobs.length} matching jobs`;

            $('job-page-prev').disabled = page <= 1;
            $('job-page-next').disabled = jobs.length === 0;
            setStatus('job-search-status', 'Search complete. Recommendations are ranked by explainable resume evidence.');
            toast('Job search completed. Listings are from Adzuna.');
        } finally {
            source.close();
        }
    }

    $('jobs-tab').addEventListener('click', () => {
        showPage('jobs');
        loadWorkspace().catch(error => toast(error.message));
    });
    document.querySelectorAll('[data-job-tab]').forEach(item => item.addEventListener('click', () => tab(item.dataset.jobTab)));
    $('job-experience-type').addEventListener('change', () => {
        $('job-years-wrap').hidden = $('job-experience-type').value !== 'experienced';
    });
    $('job-country').addEventListener('input', () => {
        $('job-country-code').value = countryToCode().toUpperCase();
        $('job-location-options').replaceChildren();
    });
    $('job-location-input').addEventListener('input', () => {
        const country = countryToCode();
        const query = $('job-location-input').value.trim();
        if (!country || !query) return;
        clearTimeout(window.jobLocationTimer);
        window.jobLocationTimer = setTimeout(async () => {
            try {
                const data = await api(`/api/jobs/locations?country=${encodeURIComponent(country)}&q=${encodeURIComponent(query)}`);
                $('job-location-options').replaceChildren(...data.locations.map(value => {
                    const option = document.createElement('option');
                    option.value = value;
                    return option;
                }));
            } catch {}
        }, 350);
    });
    $('job-anywhere').addEventListener('change', renderLocations);
    $('job-location-add').addEventListener('click', addLocation);
    $('job-location-input').addEventListener('keydown', event => {
        if (event.key === 'Enter') { event.preventDefault(); addLocation(); }
    });
    $('job-preferences-form').addEventListener('submit', async event => {
        event.preventDefault();
        try {
            const result = await api('/api/jobs/preferences', json('PUT', savePreferencePayload()));
            fillPreferences(result.preferences);
            setStatus('job-resume-status', 'Job preferences saved.');
            showCareerStep(3);
            try { await runSearch(1); } catch(error) { setStatus('job-search-status', error.message); }
        } catch (error) { toast(error.message); }
    });
    $('job-resume-upload').addEventListener('click', async () => {
        const file = $('job-resume-file').files[0];
        if (!file) return toast('Choose a resume file first.');
        const form = new FormData();
        form.append('resume', file);
        form.append('linkedin_url', $('job-linkedin-url').value.trim());
        form.append('linkedin_information', $('job-linkedin-information').value);
        setStatus('job-resume-status', 'Reading and analyzing resume…');
        $('job-resume-upload').disabled = true;
        try {
            const result = await api('/api/jobs/resumes', {method: 'POST', body: form});
            renderProfile(result.resume);
            setStatus('job-resume-status', 'Resume analyzed. Review and edit the extracted fields before searching.');
            toast('Resume analysis complete');
        } catch (error) { setStatus('job-resume-status', error.message); }
        finally { $('job-resume-upload').disabled = false; }
    });
    $('job-profile-save').addEventListener('click', async () => {
        try {
            const result = await api('/api/jobs/profile', json('PUT', {
                profile: readProfileEditor(), linkedin_url: $('job-linkedin-url').value.trim(),
            }));
            profileRecord.profile = result.profile;
            profileRecord.linkedin_url = result.linkedin_url;
            toast('Resume profile updated');
        } catch (error) { toast(error.message); }
    });
    $('job-search-form').addEventListener('submit', async event => {
        event.preventDefault();
        try { await runSearch(1); } catch (error) { setStatus('job-search-status', error.message); }
    });
    $('job-sort').addEventListener('change', () => loadJobs(1).catch(error => toast(error.message)));
    $('job-page-prev').addEventListener('click', () => loadJobs(Math.max(1, currentPage - 1)).catch(error => toast(error.message)));
    $('job-page-next').addEventListener('click', () => runSearch(currentPage + 1).catch(error => setStatus('job-search-status', error.message)));
    $('job-application-cancel').addEventListener('click', () => $('job-application-dialog').close());
    $('job-application-resume-choice').addEventListener('change', () => {
        $('job-application-resume-upload').hidden = $('job-application-resume-choice').value !== 'another';
    });
    $('job-application-resume-analyze').addEventListener('click', async () => {
        const file = $('job-application-resume-file').files[0];
        if (!file) return toast('Choose another resume first.');
        const form = new FormData();
        form.append('resume', file);
        form.append('linkedin_url', $('job-linkedin-url').value.trim());
        form.append('linkedin_information', $('job-linkedin-information').value);
        $('job-application-resume-analyze').disabled = true;
        try {
            const result = await api('/api/jobs/resumes', {method: 'POST', body: form});
            profileRecord = result.resume;
            fillApplicationFields({
                ...result.resume.profile,
                email: result.resume.profile.email || $('user-email').textContent.trim(),
                linkedin_url: result.resume.linkedin_url || '',
                job_title: activeJob.title,
                company: activeJob.company,
                job_url: activeJob.url,
                screening_answers: {},
            });
            setStatus('job-application-status', 'Alternate resume analyzed. Review the extracted information before saving.');
        } catch (error) {
            setStatus('job-application-status', error.message);
        } finally {
            $('job-application-resume-analyze').disabled = false;
        }
    });
    $('job-application-form').addEventListener('submit', async event => {
        event.preventDefault();
        try {
            const fields = {...applicationFields, ...readApplicationFields()};
            const body = {
                job_id: activeJob.id, fields,
                generate_cover_letter: $('job-use-cover-letter').checked,
            };
            const response = applicationId
                ? await api(`/api/jobs/applications/${applicationId}`, json('PUT', {
                    fields, cover_letter: $('job-cover-letter').value,
                }))
                : await api('/api/jobs/applications', json('POST', body));
            if (!applicationId) applicationId = response.application_id;
            applicationFields = fields;
            $('job-cover-letter').value = response.cover_letter || $('job-cover-letter').value;
            setStatus('job-application-status', response.missing_mandatory?.length
                ? `Missing required fields: ${response.missing_mandatory.join(', ')}`
                : 'Draft saved. Review every field; nothing has been submitted.');
            $('job-application-confirm').hidden = false;
            $('job-application-save').textContent = 'Save changes';
        } catch (error) { setStatus('job-application-status', error.message); }
    });
    $('job-application-open').addEventListener('click', async () => {
        if (!applicationId) return toast('Save the application draft before continuing.');
        if (!window.confirm('I have reviewed the complete application. Open the original employer page? Agentic Nexus will not submit it.')) return;
        try {
            const result = await api(`/api/jobs/applications/${applicationId}/open`, json('POST', {final_confirmation: true}));
            const opened = window.open(result.url, '_blank', 'noopener,noreferrer');
            if (!opened) {
                const link = document.createElement('a');
                link.href = result.url;
                link.target = '_blank';
                link.rel = 'noopener noreferrer';
                link.textContent = 'Open the employer application page';
                $('job-application-status').replaceChildren(text('span', result.message), link);
            } else $('job-application-status').textContent = result.message;
            $('job-application-dialog').close();
            tab('applications');
        } catch (error) { setStatus('job-application-status', error.message); }
    });
    $('logout').addEventListener('click', () => {
        profileRecord = null; preferences = {}; locations = []; jobs = [];
        fileInput.value = ''; $('career-file-name').textContent = ''; $('career-continue').hidden = true; showCareerStep(1);
        $('job-profile-editor').replaceChildren();
        $('job-results').replaceChildren();
        $('job-applications').replaceChildren();
    });
    document.addEventListener('visibilitychange', () => {
        if (document.visibilityState === 'visible' && !$('jobs-page').hidden) {
            // Keep the current search results.
        }
    });
})();
