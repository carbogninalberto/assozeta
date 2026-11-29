<script>
	import { X } from 'lucide-svelte';
    import Portal from 'svelte-portal';
    import {getDataFromForm} from 'utils/Functions';
    import {apiFetch} from 'utils/ApiMiddleware';
    import {EMAIL_LIST_PATTERN, withNormalizedEmailList} from 'utils/emailList.js';
    import {getAthletesEmails} from 'utils/Functions';
    import {toast} from 'svelte-sonner';
    const scrollToTop = () => window.scrollTo({ top: 0, behavior: 'smooth' });
    import {blockPage, unblockPage} from 'store/loadingStore.js';
    import {hideModal} from 'shim/modal.js';

    let sendForm;

    export let type = 'EMAIL';
    export let id;

    function resetForm() {
        // reset the form values
        document.getElementById('send_form_' + id).reset();
        // reset the form validation
        sendForm = null;
    }

    async function create(data) {
        blockPage({
            overlayColor: '#000000',
            state: 'primary',
            message: 'Invio...',
        });

        try {
            const url = __bakney.env.API.COMMUNICATIONS.SEND.EMAIL;

            const res = await apiFetch(url, {
                method: 'POST',
                body: JSON.stringify(data),
            });

            if (res.status == 200) {
                toast.success('Creato con successo.');
            } else {
                swal.fire({
                    text: 'Scusa, ho individuato degli errori, riprova.',
                    icon: 'error',
                    buttonsStyling: false,
                    confirmButtonText: 'Ok, capito!',
                    customClass: {
                        confirmButton: 'btn font-weight-bold btn-light-primary',
                    },
                }).then(function () {
                    scrollToTop();
                });
            }

            resetForm();
        } finally {
            unblockPage();
        }
    }

    function initForm() {
        const validationFields = {
            email: {
                validators: {
                    notEmpty: {
                        message: 'Lista email obbligatoria',
                    },
                    regexp: {
                        regexp: EMAIL_LIST_PATTERN,
                        message: 'Inserisci una lista di email valida',
                    },
                },
            },
        };

        sendForm?.destroy();
        sendForm = FormValidation.formValidation(document.getElementById('send_form_' + id), {
            fields: validationFields,
            plugins: {
                trigger: new FormValidation.plugins.Trigger(),
                bootstrap: new FormValidation.plugins.Bootstrap(),
            },
        });
    }

    function handleValidation(e) {
        if (!sendForm) initForm();
        sendForm?.validate().then(function (status) {
            if (status === 'Valid') {
                create(withNormalizedEmailList(getDataFromForm(e)));
                hideModal('sendModal' + id);
            }
        });
    }
</script>

<Portal target="#portal-elements">
    <!-- Modal-->
    <form class="form" id="send_form_{id}" on:submit|preventDefault={handleValidation}>
        <div
            class="modal fade"
            id="sendModal{id}"
            tabindex="-1"
            role="dialog"
            aria-labelledby="staticBackdrop"
            aria-hidden="true">
            <div class="modal-dialog modal-dialog-centered modal-dialog-scrollable" role="document">
                <div class="modal-content">
                    <div class="modal-header">
                        <h5 class="modal-title" id="exampleModalLabel">Invio di un messaggio</h5>
                        <button type="button" class="close" data-dismiss="modal" aria-label="Close">
                            <X size={16} aria-hidden="true" />
                        </button>
                    </div>
                    <div class="modal-body pb-0">
                        <!-- hidden id input -->
                        <input type="hidden" name="message_id" value={id} />
                        <!-- hidden type input -->
                        <input type="hidden" name="type" value={type} />
                            <!-- list of phone numbers with validation on change, pattern should be +39NUMBER,+39NUMBER -->
                            <div class="form-group">
                                <!-- svelte-ignore a11y-label-has-associated-control -->
                                <div class="d-flex justify-content-between">
                                    <label>Lista email<b>*</b></label>
                                    <button
                                        on:click|preventDefault={getAthletesEmails}
                                        class="btn btn-sm btn-light-primary font-weight-bold">importa atleti</button>
                                </div>
                                <textarea
                                    id="email-textarea"
                                    name="email"
                                    style="resize: none;"
                                    rows="4"
                                    class="form-control form-control-solid form-control-lg margin-t-2"
                                    placeholder="Inserisci le email separate da una virgola...(ad esempio: asd@asd.com,xyz@xyz" />
                                <!-- svelte-ignore a11y-label-has-associated-control -->
                                <label style="font-size: 1rem;" class="text-muted text-center"
                                    >Scrivi una lista di email separate da virgola, ad esempio: asd@asd.com,xyz@xyz</label>
                            </div>
                    </div>
                    <div class="modal-footer">
                        <button type="button" class="btn btn-light-primary font-weight-bold" data-dismiss="modal"
                            >Chiudi</button>
                        <button type="submit" class="btn btn-primary font-weight-bold">Invia</button>
                    </div>
                </div>
            </div>
        </div>
    </form>
</Portal>
