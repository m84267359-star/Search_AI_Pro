function chooseDeliveryFormat(channel) {

    return new Promise(resolve => {

        const dialog = document.createElement("dialog");

        dialog.className = "delivery-format-dialog";

        dialog.innerHTML = `
            <div class="delivery-format-header">
                <h2>Choose Delivery Format</h2>
                <button type="button" data-format="cancel">X</button>
            </div>

            <p data-role="channel"></p>

            <button type="button"
                    class="delivery-format-option"
                    data-format="pdf">

                <strong>PDF Document</strong>
                <span>Send as a PDF attachment</span>

            </button>

            <button type="button"
                    class="delivery-format-option"
                    data-format="text">

                <strong>Plain Text</strong>
                <span>Send as a normal text message</span>

            </button>

            <button type="button"
                    class="delivery-format-cancel"
                    data-format="cancel">
                Cancel
            </button>
        `;

        dialog.querySelector('[data-role="channel"]').textContent =
            "Send via " + channel;

        let selected = null;

        dialog.querySelectorAll("[data-format]").forEach(button => {

            button.onclick = () => {

                selected = button.dataset.format;

                if (selected === "cancel") {
                    selected = null;
                }

                dialog.close();
            };
        });

        dialog.addEventListener("close", () => {

            dialog.remove();
            resolve(selected);

        }, {once: true});

        document.body.append(dialog);

        dialog.showModal();
    });
}
