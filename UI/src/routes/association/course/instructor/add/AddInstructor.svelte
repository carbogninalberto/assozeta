<script>
    import {push} from 'svelte-spa-router';
    import {sessionToken} from 'store/stores.js';
    import Section1 from './sections/Section1.svelte';
    import {scale} from 'svelte/transition';
    import * as easing from 'svelte/easing';
    import {createEventDispatcher, onMount} from 'svelte';
    import {getDataFromForm} from 'utils/Functions';
    import {optionalDisplayDateForApi} from 'utils/dateValues.js';
    import {apiErrorFields, apiFieldErrorLines} from 'utils/apiFieldErrors.js';
    import {apiFetch} from 'utils/ApiMiddleware';
    import {toast} from 'svelte-sonner';
    import BackButton from 'components/buttons/BackButton.svelte';
	import { UiApp, UiUtil } from 'shim/ui.js';

    const dispatch = createEventDispatcher();

    export let inDrawer = false;

    sessionToken.useLocalStorage();

    let instructorForm;

    function clearServerErrors() {
        document
            .querySelectorAll('#instructor_form .is-invalid[data-server-error]')
            .forEach(input => {
                input.classList.remove('is-invalid');
                input.removeAttribute('data-server-error');
                input.removeAttribute('aria-invalid');
            });
    }

    // Highlights the inputs the server rejected and returns a message element that
    // lists them by their form label, or null when the body has no field errors.
    function showServerErrors(body) {
        const labels = {};
        for (const field of apiErrorFields(body)) {
            const input = document.querySelector(`#instructor_form [name="${CSS.escape(field)}"]`);
            if (input) {
                input.classList.add('is-invalid');
                input.setAttribute('data-server-error', '');
                input.setAttribute('aria-invalid', 'true');
            }
            const label = document.querySelector(`#instructor_form label[for="${CSS.escape(field)}"]`);
            if (label) labels[field] = label.textContent.trim();
        }
        const lines = apiFieldErrorLines(body, labels);
        if (!lines.length) return null;
        const container = document.createElement('div');
        const intro = document.createElement('p');
        intro.textContent = 'Controlla questi campi e riprova:';
        const list = document.createElement('ul');
        list.className = 'text-left mb-0';
        for (const line of lines) {
            const item = document.createElement('li');
            item.textContent = line;
            list.appendChild(item);
        }
        container.append(intro, list);
        return container;
    }

    async function createInstructor(data) {
        UiApp.blockPage({
            overlayColor: '#000000',
            state: 'primary',
            message: 'Creazione istruttore...',
        });

        const url = __bakney.env.API.INSTRUCTOR.ADD;
        // Both dates are optional: an empty (or disabled, for volunteers) input must be
        // sent as null, not as moment's "Invalid date" or today's date.
        data.born_date = optionalDisplayDateForApi(data.born_date);
        data.stipulated_contract_in = optionalDisplayDateForApi(data.stipulated_contract_in);
        clearServerErrors();

        const res = await apiFetch(url, {
            method: 'POST',
            body: JSON.stringify(data),
        });
        // spinner stop
        UiApp.unblockPage();

        if (res.status == 200) {
            toast.success('Istruttore creato con successo.');
            if (inDrawer) {
                dispatch('created');
            } else {
                push('/course/instructor/list');
            }
        } else {
            const details = showServerErrors(res.response);
            swal.fire({
                text: details ? undefined : 'Scusa, ho individuato degli errori, riprova.',
                html: details || undefined,
                icon: 'error',
                buttonsStyling: false,
                confirmButtonText: 'Ok, capito!',
                customClass: {
                    confirmButton: 'btn font-weight-bold btn-light-primary',
                },
            }).then(function () {
                UiUtil.scrollTop();
            });
        }
    }

    onMount(() => {
        initForm();
    });

    function initForm() {
        instructorForm?.destroy();
        instructorForm = FormValidation.formValidation(document.getElementById('instructor_form'), {
            fields: {
                first_name: {
                    validators: {
                        notEmpty: {
                            message: 'Il nome è obbligatorio.',
                        },
                    },
                },
                last_name: {
                    validators: {
                        notEmpty: {
                            message: 'Il cognome è obbligatorio.',
                        },
                    },
                },
                email: {
                    validators: {
                        notEmpty: {
                            message: "L'email è obbligatoria.",
                        },
                        emailAddress: {
                            message: "L'email non è in formato valido.",
                        },
                    },
                },
                phone: {
                    validators: {
                        regexp: {
                            regexp: /^\+?\d{7,15}$/,
                            message: 'Il numero di telefono non è valido.',
                        },
                    },
                },
                phone_2: {
                    validators: {
                        regexp: {
                            regexp: /^\+?\d{7,15}$/,
                            message: 'Il numero di telefono non è valido.',
                        },
                    },
                },
            },
            plugins: {
                trigger: new FormValidation.plugins.Trigger(),
                bootstrap: new FormValidation.plugins.Bootstrap(),
                // submitButton: new FormValidation.plugins.SubmitButton(),
            },
        });
    }

    // define the form submission function
    function handleValidation(e) {
        if (!instructorForm) initForm();
        instructorForm?.validate().then(function (status) {
            if (status === 'Valid') {
                createInstructor(getDataFromForm(e));
            } else {
                swal.fire({
                    text: 'Per favore, inserisci tutti i dati e riprova.',
                    icon: 'error',
                    buttonsStyling: false,
                    confirmButtonText: 'Ok',
                    customClass: {
                        confirmButton: 'btn font-weight-bold btn-light-primary',
                    },
                }).then(function () {
                    UiUtil.scrollTop();
                });
            }
        });
        // send the form data to your Django backend
    }

    // function handleSaveDraft() {
    //     // get the form data
    //     const form = document.getElementById('instructor_form');
    //     const formData = new FormData(form);
    //     // get data in JSON format
    //     const data = Object.fromEntries(formData.entries());
    //     data.draft = true;
    //     createInstructor(data);
    // }
</script>

<!--begin::Container-->
<div  class="container container-overlay">
    <div class="card card-custom">
        <div class="card-header py-3 header-mobile-btn-back">
            <div class="card-toolbar">
                {#if !inDrawer}
                    <BackButton />
                {/if}
            </div>
            <h3 class="card-title font-size-h2">Nuovo Istruttore</h3>
            <div class="card-toolbar" />
        </div>
        <div class="card-body p-0">
            <!--begin: Wizard-->
            <div class="wizard wizard-2" id="bkn_wizard" data-wizard-state="step-first" data-wizard-clickable="false">
                <!--begin: Wizard Body-->
                <div class="wizard-body py-8 d-flex justify-content-center">
                    <!--begin: Wizard Form-->
                    <div class="row" style="max-width: 70rem;">
                        <div class="">
                            <form class="form" id="instructor_form" on:submit|preventDefault={handleValidation}>
                                <!--begin: Wizard Step 1-->
                                <Section1 />
                                <!--end: Wizard Step 1-->

                                <!--begin: Wizard Actions-->
                                <div class="d-flex justify-content-end border-top mt-5 pt-10">
                                    <div>
                                        <!-- <button
                                            id="subscription_save_draft"
                                            type="button"
                                            on:click={handleSaveDraft}
                                            name="draft"
                                            value="true"
                                            class="btn btn-light-warning font-weight-bolder px-10 py-3 mr-2"
                                            >Salva Bozza
                                        </button> -->
                                        <button
                                            id="subscription_submit"
                                            type="submit"
                                            name="draft"
                                            value="false"
                                            class="btn btn-primary font-weight-bolder px-10 py-3"
                                            >Crea Istruttore
                                        </button>
                                    </div>
                                </div>
                                <!--end: Wizard Actions-->
                            </form>
                        </div>
                        <!--end: Wizard-->
                    </div>
                    <!--end: Wizard Form-->
                </div>
                <!--end: Wizard Body-->
            </div>
            <!--end: Wizard-->
        </div>
    </div>
</div>
<!--end::Container-->
