<script>
    import {scale} from 'svelte/transition';
    import * as easing from 'svelte/easing';
    import {onDestroy, onMount} from 'svelte';
    import {ArrowRight, FirstAid, FirstAidKit, Info, Lock, PaperPlaneTilt, PersonSimpleRun, Signature} from 'phosphor-svelte';
    import {apiFetch} from 'utils/ApiMiddleware';
    import {applyWizardChoices, hasLoggedInSession, resumeAfterAccountLogin} from 'utils/accountSession.js';
    import {
        applyEnrollmentDraft,
        clearEnrollmentDraft,
        loadEnrollmentDraft,
        saveEnrollmentDraft,
    } from 'utils/enrollmentDraft.js';
    import {register, init, _, waitLocale, locale} from 'svelte-i18n';
    import Step0 from './wizard/Step0.svelte';
    import Step1 from './wizard/Step1.svelte';
    import Step2 from './wizard/Step2.svelte';
    import Step3 from './wizard/Step3.svelte';
    import Step4 from './wizard/Step4.svelte';
    import {toast} from 'svelte-sonner';
    import {oemConfig} from 'store/instanceStore.js';
    import {publicCourseTitles} from 'utils/courseEnrollment.js';

    export let params;
    let loaded = false;
    let draftTimer = null;
    let submitted = false;
    let language = 'it';
    let creatingSubscription = false;

    let wizardData = {
        // Titles of the association's courses: the form does not enroll in
        // courses, so the first step says where to pick one.
        courseTitles: [],
        sportAssociationData: {
            user: {
                avatar_image: null,
                sport_association: {},
            },
            sport_association_id: null,
        },
        formData: {
            subscription_id: null,
            preregistration: params?.preregistration ?? false,
            membership_plan_id: null,
            membership_plan_label: null,
            plan_id: null,
            plan_label: null,
            additional_fields: [],
            custom_data: {
                type: 2,
                type_of_associate: null,
                type_of_request: 'affiliazione',
                membership_number: null,
                type_of_qualifications: null,
            },
            new_user_account: {
                new_member: false,
                new_member_info: {
                    first_name: '',
                    last_name: '',
                    phone: '',
                    email: '',
                },
            },
            associate_data: {
                type: null,
                is_minor: false,
                first_name: '',
                last_name: '',
                sex: 'F',
                tax_code: '',
                born_date: '',
                born_city: '',
                address: '',
                address_city: '',
                address_cap: '',
                phone: '',
                email: '',
            },
            associate_tutor_data: {
                first_name: '',
                last_name: '',
                sex: 'F',
                tax_code: '',
                born_date: '01/01/1990',
                born_city: '',
                address: '',
                address_city: '',
                address_cap: '',
                phone: '',
                email: '',
            },
            signature: {
                there_is_signature: false,
                data: '',
            },
            medical_certificate: {
                certificate_expring_date: null,
                medical_id: null,
                filename: null,
                certificate_expring_date: null,
            },
        },
        activeStep: 0,
        maxStep: 5,
        steps: [],
        nextStep: nextStep,
        prevStep: prevStep,
        toStep: toStep,
        createSubscription: createSubscription,
    };

    function nextStep() {
        wizardData.activeStep++;
        if (wizardData.activeStep > wizardData.maxStep) {
            wizardData.activeStep = wizardData.maxStep;
        }
    }

    function prevStep() {
        wizardData.activeStep--;
        if (wizardData.activeStep < 0) {
            wizardData.activeStep = 0;
        }
    }

    function toStep(step) {
        wizardData.activeStep = step;
    }

    async function createSubscription() {
        creatingSubscription = true;
        let bodyRequest = {
            new_user_account: wizardData.formData.new_user_account,
            sport_association: wizardData?.sportAssociationData?.user?.username,
            plan_id: wizardData.formData.plan_id,
            membership_plan_id: wizardData.formData.membership_plan_id,
            associate_data: wizardData.formData.associate_data,
            associate_tutor_data: wizardData.formData.associate_tutor_data,
            signature: wizardData.formData.signature,
            medical_certificate: wizardData.formData.medical_certificate,
            custom_data: wizardData.formData.custom_data,
            additional_fields: wizardData.formData.additional_fields,
            subscription_id: wizardData.formData.subscription_id || null,
        };

        bodyRequest.medical_certificate.certificate_expring_date = moment(
            bodyRequest.medical_certificate.certificate_expring_date,
            'DD/MM/YYYY'
        ).format('YYYY-MM-DD');

        // check if bodyRequest.medical_certificate.certificate_expring_date is a valid date
        // if not, set it to null
        if (!moment(bodyRequest.medical_certificate.certificate_expring_date).isValid()) {
            bodyRequest.medical_certificate.certificate_expring_date = null;
        }

        if (params?.preregistration) {
            bodyRequest.preregistration = true;
        }

        // perform nested object cleanup, replace all empty strings with null
        // it should go deep into the nested object until all empty strings are replaced
        const cleanObject = obj => {
            for (const key in obj) {
                if (typeof obj[key] === 'object') {
                    cleanObject(obj[key]);
                } else {
                    if (obj[key] === '') {
                        obj[key] = null;
                    }
                }
            }
        };

        cleanObject(bodyRequest);

        let res = await apiFetch(`${__bakney.env.API.SUBSCRIPTION.ADD}`, {
            method: 'POST',
            body: JSON.stringify(bodyRequest),
        });

        if (!res.error) {
            submitted = true;
            clearTimeout(draftTimer);
            clearEnrollmentDraft(draftScope());
            toast.success('Nuova iscrizione creata con successo.');
            setTimeout(() => {
                if (hasLoggedInSession()) {
                    // check the role from the localstorage "role"
                    if (JSON.parse(localStorage.getItem('role')) === 'association') {
                        // redirect to the page #/members/list
                        history.pushState(null, '', '/#/members/list');
                    } else {
                        // check if payment online:
                        // /#/stripe/pay/{payment_id}
                        if (wizardData.sportAssociationData.user.online_payments) {
                            if (res?.response?.payment_id) {
                                history.pushState(
                                    null,
                                    '',
                                    `/#/stripe/pay/${res?.response?.payment_id}?redir=${window.location.href}`
                                );
                            } else {
                                window.location.reload();
                            }
                        } else {
                            history.pushState(null, '', '/#/payment/list');
                        }
                    }
                } else {
                    // check if payment online:
                    // /#/stripe/pay/{payment_id}
                    //debugger;
                    if (wizardData.sportAssociationData.user.online_payments) {
                        if (res?.response?.payment_id) {
                            history.pushState(
                                null,
                                '',
                                `/#/stripe/pay/${res?.response?.payment_id}?redir=${window.location.href}`
                            );
                        } else {
                            // If payment_id is empty, reload the page
                            window.location.reload();
                        }
                    } else {
                        history.pushState(null, '', `/#/search/profile/${params?.sportAssociationUsername}`);
                    }
                }
                window.location.reload();
            }, 1000);
        } else {
            if (parseInt(res.response.code ?? '400') === 409) {
                toast.warning('Questa iscrizione esiste già.');
            } else {
                toast.error(
                    'Si è verificato un errore durante la creazione della nuova iscrizione.\n' +
                        'Apri un ticket con il seguente errore: ' +
                        JSON.stringify(res.response)
                );
            }
            creatingSubscription = false;
        }
    }

    async function loadData() {
        let result = await apiFetch(
            `${__bakney.env.API.SEARCH.PROFILE}/${params?.sportAssociationUsername}?module_info=1`
        );
        wizardData.sportAssociationData = result.response.data;
        wizardData.formData.additional_fields =
            wizardData?.sportAssociationData?.user?.sport_association?.additional_fields || [];
        // check and set if federation
        wizardData.sportAssociationData.isFederation =
            wizardData.sportAssociationData?.user?.preview_and_custom_features?.find(
                x => x === 'Iscrizioni per Enti e Federazioni'
            ) !== undefined;

        if (wizardData.sportAssociationData.isFederation) {
            wizardData.formData.associate_data.type = 3;
        }

        sessionStorage.setItem('wizardData', JSON.stringify(wizardData));
    }

    // Best effort: the note about courses is optional, so a failure here never
    // blocks the form.
    async function loadCourseTitles() {
        try {
            const result = await apiFetch(`${__bakney.env.API.SEARCH.PROFILE}/${params?.sportAssociationUsername}`);
            if (!result.error) wizardData.courseTitles = publicCourseTitles(result.response?.data);
        } catch (error) {
            console.warn('Could not load the association courses', error);
        }
    }

    onMount(async () => {
        // load i18n
        register('it', () => import('./lang/it.json'));
        register('en', () => import('./lang/en.json'));

        init({
            fallbackLocale: 'en',
            initialLocale: 'it',
        });
        await waitLocale();
        // Back from "CREA o ACCEDI con l'account": read before clearing sessionStorage.
        const resumed = resumeAfterAccountLogin(window.location.hash);
        // localStorage.clear();
        sessionStorage.clear();
        sessionStorage.setItem('sportAssociationUsername', params?.sportAssociationUsername);
        // sessionStorage.setItem('redirectAfterLogin', 1);
        await loadData();
        loadCourseTitles();
        // Back from the login: keep the first-step choices on the first step,
        // where the member continues (or renews) with the account.
        if (resumed) {
            applyWizardChoices(wizardData.formData, resumed.state);
        } else {
            restoreDraft();
        }
        loaded = true;
    });

    // Logged-in members who leave before sending find the wizard as they left it.
    function draftScope() {
        return {association: params?.sportAssociationUsername, preregistration: Boolean(params?.preregistration)};
    }

    function restoreDraft() {
        const draft = loadEnrollmentDraft(draftScope());
        if (!draft) return;
        applyEnrollmentDraft(wizardData.formData, draft);
        wizardData.activeStep = draft.step;
        toast.info("Abbiamo ripristinato l'iscrizione che avevi lasciato in sospeso.");
    }

    function saveDraft() {
        clearTimeout(draftTimer);
        draftTimer = null;
        if (loaded && !submitted) {
            saveEnrollmentDraft({...draftScope(), step: wizardData.activeStep, formData: wizardData.formData});
        }
    }

    function scheduleDraftSave() {
        clearTimeout(draftTimer);
        draftTimer = setTimeout(saveDraft, 500);
    }

    $: if (loaded && !creatingSubscription) scheduleDraftSave(wizardData.activeStep, wizardData.formData);

    // Leaving the page within the save delay keeps the last answers too.
    onDestroy(() => {
        if (draftTimer) saveDraft();
    });
</script>

<!-- <pre style="min-height:50vh">
    {JSON.stringify(wizardData, null, 2)}
</pre> -->
{#if loaded}
    <div in:scale={{duration: 100, start: 0.98, easing: easing.cubicInOut}}>
        <div
            class="bg-{params?.preregistration ? 'warning' : 'primary'} pb-20"
            style="color: rgb(255, 255, 255); background-image: url('/static/forms/pattern.png'); background-size: cover;">
            <div class="d-flex align-items-center justify-content-between">
                <div class="align-items-center d-flex p-4">
                    <a href={$oemConfig?.url || '/'} target="_blank">
                        <img
                            class="h-20px"
                            alt="logo {$oemConfig?.name || 'assozeta'}"
                            src={$oemConfig?.logo || ''}
                            style="filter:brightness(100)" />
                    </a>
                    {#if params?.preregistration}
                        <span class="badge badge-primary font-weight-boldest ml-4">Preiscrizione</span>
                    {/if}
                </div>
                <div class="card-toolbar align-items-center p-4">
                    <ul class="d-flex justify-content-end m-0">
                        <button
                            class:btn-white={language == 'it'}
                            class:text-dark={language == 'it'}
                            class="btn p-0 btn-sm btn-icon btn-ghost text-white px-4 font-weight-bolder font-size-sm mr-2"
                            on:click={() => {
                                language = 'it';
                                locale.set('it');
                            }}>IT</button>
                        <button
                            class:btn-white={language != 'it'}
                            class:text-dark={language != 'it'}
                            class="btn p-0 btn-sm btn-icon btn-ghost text-white px-4 font-weight-bolder font-size-sm"
                            on:click={() => {
                                language = 'en';
                                locale.set('en');
                            }}>EN</button>
                    </ul>
                </div>
            </div>
            <div class="mx-auto w-100 w-md-50 px-12" style="min-width: 75% !important;">
                <div class="py-2">
                    <!-- {JSON.stringify(wizardData?.sportAssociationData?.user?.avatar_image || {})} -->
                    <div style="display: flex; flex-direction:column; align-items: center; justify-content:center;">
                        {#if wizardData?.sportAssociationData?.user?.avatar_image}
                            <img
                                alt="logo associazione {wizardData?.sportAssociationData?.user?.sport_association
                                    ?.denomination || ''}}"
                                src={wizardData?.sportAssociationData?.user?.avatar_image || ''}
                                class="rounded-circle" />
                        {:else}
                            <div class="symbol symbol-light-info symbol-100 symbol-circle" style="margin: auto;">
                                <span
                                    class="symbol-label font-weight-bold"
                                    style="font-size: 4rem !important;text-align: center;line-height: 4rem">
                                    {wizardData?.sportAssociationData?.user?.sport_association?.denomination?.charAt(
                                        0
                                    ) || ''}
                                    {wizardData?.sportAssociationData?.user?.sport_association?.denomination?.charAt(
                                        1
                                    ) || ''}
                                </span>
                            </div>
                        {/if}
                        <h1 class="text-center mt-10">
                            <span class="font-weight-boldest" style="font-size: 3.2rem; line-height: 1.2;"
                                >{wizardData?.sportAssociationData?.user?.sport_association?.denomination || ''}</span>
                        </h1>
                    </div>
                </div>
                <p class="m-auto text-center font-size-h6 pb-10">
                    <span class="font-size-h2 font-weight-boldest">
                        {#if params?.preregistration}
                            {$_('general.fill_out_module_preregistration')} <br />
                        {:else}
                            {$_('general.fill_out_module')} <br />
                        {/if}
                    </span>
                    {$_('general.make_login')}
                </p>
            </div>
        </div>
        <div
            class="bg-white"
            style="border-radius: 1rem 1rem 0 0;position:relative;top:-3.5rem;box-shadow:var(--shadow-lg);">
            {#if params?.preregistration && wizardData?.sportAssociationData?.user?.sport_association?.preregistration_module_closed}
                <div class="d-flex justify-content-center align-items-center mx-auto wizard-card font-size-xs">
                    <div class="d-flex align-items-center py-4">
                        <Lock size={24} weight="duotone" class="mr-3 text-warning" />
                        <h3 class="font-weight-boldest mb-0 text-warning">PREISCRIZIONI CHIUSE</h3>
                    </div>
                </div>
            {:else}
                <div class="d-flex justify-content-center align-items-center mx-auto wizard-card font-size-xs">
                    <div
                        class:text-primary={wizardData.activeStep >= 0}
                        class="my-4 d-flex justify-content-between align-items-center">
                        <div class="d-flex flex-column font-weight-boldest align-items-center">
                            <Info
                                size={24}
                                weight={wizardData.activeStep >= 0 ? 'duotone' : 'light'}
                                class="mx-auto mb-1" />
                            {$_('toolbar.info')}
                        </div>
                    </div>
                    {#if wizardData?.formData?.subscription_id === null}
                        <div class:text-primary={wizardData.activeStep >= 1} class="my-auto">
                            <ArrowRight size={12} weight={'bold'} class="mx-4 mx-md-8" />
                        </div>
                        <div
                            class:text-primary={wizardData.activeStep >= 1}
                            class="my-4 d-flex justify-content-between align-items-center">
                            <div class="d-flex flex-column font-weight-boldest">
                                <PersonSimpleRun
                                    weight={wizardData.activeStep >= 1 ? 'duotone' : 'light'}
                                    size={24}
                                    class="mx-auto mb-1" />
                                {$_('toolbar.personal_data')}
                            </div>
                        </div>
                        <div class:text-primary={wizardData.activeStep >= 2} class="my-auto">
                            <ArrowRight size={12} weight={'bold'} class="mx-4 mx-md-8" />
                        </div>
                        <div
                            class:text-primary={wizardData.activeStep >= 2}
                            class="my-4 d-flex justify-content-between align-items-center">
                            <div class="d-flex flex-column font-weight-boldest">
                                <Signature
                                    weight={wizardData.activeStep >= 2 ? 'duotone' : 'light'}
                                    size={24}
                                    class="mx-auto mb-1" />
                                {$_('toolbar.signature')}
                            </div>
                        </div>
                        <div class:text-primary={wizardData.activeStep >= 3} class="my-auto">
                            <ArrowRight size={12} weight={'bold'} class="mx-4 mx-md-8" />
                        </div>
                        <div
                            class:text-primary={wizardData.activeStep >= 3}
                            class="my-4 d-flex justify-content-between align-items-center">
                            <div class="d-flex flex-column font-weight-boldest">
                                <FirstAidKit
                                    weight={wizardData.activeStep >= 3 ? 'duotone' : 'light'}
                                    size={24}
                                    class="mx-auto mb-1" />
                                {$_('toolbar.medical_certificate')}
                            </div>
                        </div>
                        <div class:text-primary={wizardData.activeStep >= 4} class="my-auto">
                            <ArrowRight size={12} weight={'bold'} class="mx-4 mx-md-8" />
                        </div>
                        <div
                            class:text-primary={wizardData.activeStep >= 4}
                            class="my-4 d-flex justify-content-between align-items-center">
                            <div class="d-flex flex-column font-weight-boldest">
                                <PaperPlaneTilt
                                    weight={wizardData.activeStep >= 4 ? 'duotone' : 'light'}
                                    size={24}
                                    class="mx-auto mb-1" />
                                {$_('toolbar.send')}
                            </div>
                        </div>
                    {/if}
                </div>
            {/if}
        </div>
        <div class="w-100 w-md-50 mx-auto font-weight-semibold">
            {#if params?.preregistration && wizardData?.sportAssociationData?.user?.sport_association?.preregistration_module_closed}
                <div class="card mx-auto my-8 shadow-sm bg-light px-4 py-8" style="border-radius: 4rem;border: 1px solid var(--border-color) !important;width:fit-content;">
                    <div class="card-body text-center p-8">
                        <div class="mb-0">
                            <Lock size={64} weight="duotone" class="text-info mb-4" />
                        </div>
                        <h3 class="font-weight-boldest text-primary mb-2">Le preiscrizioni di quest'anno sono chiuse.</h3>
                        <p class="font-size-lg text-muted mb-12 font-weight-semibold">
                            Per iscriverti, devi compilare il modulo d'iscrizione standard.
                        </p>
                        <a 
                            href={`${__bakney.env.DOMAIN}/#/subscribe/${params?.sportAssociationUsername}`} 
                            class="btn btn-primary btn-lg font-weight-boldest">
                            <PersonSimpleRun size={20} class="mr-2" />
                            Procedi con l'iscrizione standard
                        </a>
                    </div>
                </div>
            {:else}
                <form id="subscribe-form" class="mx-auto p-2">
                    {#if wizardData?.activeStep == 0}
                        <Step0 bind:wizardData />
                    {:else if wizardData?.activeStep == 1}
                        <Step1 bind:wizardData />
                    {:else if wizardData?.activeStep == 2}
                        <Step2 bind:wizardData />
                    {:else if wizardData?.activeStep == 3}
                        <Step3 bind:wizardData />
                    {:else if wizardData?.activeStep == 4}
                        <Step4 bind:wizardData bind:creatingSubscription />
                    {/if}
                </form>
            {/if}
        </div>
    </div>
{/if}

<svelte:head>
    <style>
        body {
            background: var(--bg-surface);
        }
        #bkn_body {
            overflow-x: hidden !important;
        }
        .wizard-card {
            /* border: 1px solid #ebedf2; */
            border-radius: 0.55rem;
            /* padding: 1rem; */
        }
        .rounded-circle {
            width: 100px;
            height: 100px;
            object-fit: cover;
            border-radius: 50%;
            overflow: hidden;
        }
        body,
        .offcanvas-right {
            border-left: 0 !important;
        }
    </style>
</svelte:head>
