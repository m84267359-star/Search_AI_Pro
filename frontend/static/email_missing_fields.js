function mountMissingEmailFields() {

    const subject = document.getElementById("email-subject");
    const body = document.getElementById("email-body");
    const form = document.getElementById("email-send-form");

    if (!subject || !body || !form) return;
    if (document.getElementById("email-missing-fields")) return;

    const panel = document.createElement("section");
    panel.id = "email-missing-fields";
    panel.hidden = true;

    subject.before(panel);

    let subjectTemplate = "";
    let bodyTemplate = "";

    const values = new Map();

    function findFields(text) {

        const pattern = /```[\s\S]*?```|`[^`\n]*`|\[[^\]\n]+\]\([^)\n]*\)|\[([^\[\]\r\n]{1,100})\]/g;

        return [...text.matchAll(pattern)]
            .filter(match => {
                const label = match[1];

                if (!label) return false;

                return /^FIELD\s*:/i.test(label) ||
                    /\b(name|date|year|time|company|manager|recipient|sender|reason|designation|department|project|address|phone|email|amount|location|duration|deadline|number|details|title|position|purpose|subject)\b/i.test(label);
            })
            .map(match => match[0]);
    }

    function updatePreview() {

        let nextSubject = subjectTemplate;
        let nextBody = bodyTemplate;

        for (const [field, value] of values) {

            const replacement = value.trim() || field;

            nextSubject = nextSubject.split(field)
                .join(replacement);

            nextBody = nextBody.split(field)
                .join(replacement);
        }

        subject.value = nextSubject;
        body.value = nextBody;
    }

    function scan() {

        subjectTemplate = subject.value;
        bodyTemplate = body.value;

        values.clear();
        panel.replaceChildren();

        const fields = [...new Set(
            findFields(subjectTemplate + "\n" + bodyTemplate)
        )];

        panel.hidden = fields.length === 0;

        if (!fields.length) return;

        const heading = document.createElement("h3");
        heading.textContent = "Complete Missing Information";

        const description = document.createElement("p");
        description.textContent =
            "Enter the missing details below. Your email will update automatically.";

        panel.append(heading, description);

        for (const field of fields) {

            const fieldName = field
                .slice(1, -1)
                .replace(/^FIELD\s*:\s*/i, "")
                .trim();

            const label = document.createElement("label");

            label.textContent = fieldName + " *";

            const input = document.createElement("input");

            input.type = "text";
            input.required = true;
            input.maxLength = 500;
            input.placeholder = "Enter " + fieldName;

            label.append(input);

            values.set(field, "");

            input.addEventListener("input", () => {

                values.set(field, input.value);

                updatePreview();
            });

            panel.append(label);
        }
    }

    function clear() {

        values.clear();

        subjectTemplate = "";
        bodyTemplate = "";

        panel.replaceChildren();
        panel.hidden = true;
    }

    form.addEventListener("reset", clear);

    const observer = new MutationObserver(() => {

        if (!form.hidden) {
            scan();
        }
    });

    observer.observe(form, {
        attributes: true,
        attributeFilter: ["hidden"]
    });

    subject.addEventListener("change", scan);
    body.addEventListener("change", scan);

    window.emailMissingFields = {
        scan,
        clear
    };
}
