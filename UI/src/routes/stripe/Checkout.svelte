<script>
    import {onDestroy} from 'svelte';
    import {brandPalette, stripeAppearance} from 'utils/BrandTheme.js';
    let stopAppearance;
    let destroyed = false;
    onDestroy(() => {
        destroyed = true;
        stopAppearance?.();
        // Leaving the page must never leave its loading overlay behind.
        unblockPage();
    });
    import {scale} from 'svelte/transition';
    import * as easing from 'svelte/easing';
    import {params} from 'svelte-spa-router';
    import {apiFetch, replaceUID} from 'utils/ApiMiddleware';
    import {getStripe} from 'utils/stripeLoader.js';
    import {replace} from 'svelte-spa-router';
    import {fade} from 'svelte/transition';
    import {Circle} from 'svelte-loading-spinners';
    import {onMount} from 'svelte';
    import {userData} from 'store/stores';
    import {Files, PersonSimpleRun, Wallet} from 'phosphor-svelte';
    import {blockPage, unblockPage} from 'store/loadingStore.js';
    import {oemConfig, stripeConfig} from 'store/instanceStore.js';
    import {get} from 'svelte/store';
    import {toast} from 'svelte-sonner';
    import {CHECKOUT_SUMMARY_KEY, intentIdFromSecret, paymentAmount} from 'utils/cartPayments.js';

    userData.useLocalStorage();

    /** What the payment is for, as the summary above names it. */
    function paymentLabel(payment) {
        const info = payment?.info || {};
        if (payment?.subject == 2) {
            return [info.title, info.sport_association?.denomination].filter(Boolean).join(' di ') || 'Corso';
        }
        if (payment?.subject == 1) return info.denomination ? `Iscrizione a ${info.denomination}` : 'Iscrizione';
        return info.event_title || info.payment_category_name || payment?.description || info.denomination || 'Altro pagamento';
    }

    /** Keeps what is being paid for the confirmation page. */
    function rememberCheckout(clientSecret) {
        const amount = paymentAmount(data);
        const summary = {intent: intentIdFromSecret(clientSecret), items: [{title: paymentLabel(data), amount}], total: amount};
        sessionStorage.setItem(CHECKOUT_SUMMARY_KEY, JSON.stringify(summary));
    }

    export let inModal = false;
    export let id;

    const subjectMap = {
        1: {
            value: 'subscription',
            text: 'Iscrizione',
        },
        2: {
            value: 'course',
            text: 'Corso',
        },
        0: {
            value: 'other',
            text: 'Altro pagamento',
        },
    };
    let data = {
        subject: 1,
        amount: '0.00',
    };
    let stripeData = {
        client_secret: '',
    };
    let loaded = false;
    let isPaying = false;

    $: $params, checkParamsId();

    async function checkParamsId() {
        loaded = false;
        if ($params?.id) {
            blockPage({
                overlayColor: '#000000',
                state: 'primary',
                message: 'Caricamento in corso...',
            });
            await fetchPaymentInfo($params.id);
            await fetchPaymentIntent($params.id);
            await loadStripeComponent();
        }
        loaded = true;
    }

    onMount(async () => {
        if (!$params?.id && id) {
            loaded = false;
            blockPage({
                overlayColor: '#000000',
                state: 'primary',
                message: 'Caricamento in corso...',
            });
            await fetchPaymentInfo(id);
            await fetchPaymentIntent(id);
            await loadStripeComponent();
        }
    });

    /**
     * fetch payment info
     * @param id
     */
    async function fetchPaymentInfo(id) {
        if (!id) return;
        const res = await apiFetch(
            `${replaceUID(__bakney.env.API.PAYMENT.INFO, id)}${
                $params.one_fee_payment == '1' ? '?one_fee_payment=true' : ''
            }`
        );
        data = res.response.data;
    }

    /**
     * fetch stripe intent or create a new one if doesn't exists
     * @param id
     */
    async function fetchPaymentIntent(id) {
        if (!id) return;
        const res = await apiFetch(
            `${replaceUID(__bakney.env.API.STRIPE.PAY, id)}${
                $params.one_fee_payment == '1' ? '?one_fee_payment=true' : ''
            }`,
            {
                method: 'POST',
            }
        );
        if (!res.error && res?.response?.data?.status != 'paid') {
            stripeData.client_secret = res?.response?.data?.client_secret || '';
        } else {
            unblockPage();
            if (res?.response?.data?.status == 'paid') toast.info('Questo pagamento è già stato effettuato.');
            else toast.error('Non è stato possibile avviare il pagamento, riprova.');
            replace('/payment/list');
        }
    }

    async function initStripe() {
        // Read the runtime instance config: Vite inlines `__bakney` per reference, so the
        // key applied at runtime by applyRuntimeConfig is not visible through `__bakney` here.
        const publicKey = get(stripeConfig)?.publicKey;
        if (!publicKey) return console.warn('[STRIPE] Cannot load Stripe Component because of missing public key');
        return getStripe(publicKey);
    }

    async function loadStripeComponent() {
        const client_secret = stripeData.client_secret || null;
        const stripe = await initStripe();
        if (destroyed) return;
        if (!stripe) return unblockPage();

        if (client_secret == null) {
            unblockPage();
            return console.warn('[STRIPE] Cannot load Stripe Component because of missing client_secret');
        }

        const options = {
            clientSecret: client_secret,
            // Fully customizable with appearance API.
            appearance: stripeAppearance(),
        };

        // Set up Stripe.js and Elements to use in checkout form, passing the client secret obtained in step 2
        const elements = stripe.elements(options);
        stopAppearance?.();
        stopAppearance = brandPalette.subscribe(palette => elements.update({appearance: stripeAppearance(palette)}));

        // Create and mount the Payment Element
        const paymentElement = elements.create('payment');
        // mounting the component on the UI
        paymentElement.mount('#payment-element');
        // create the payment form
        const form = document.getElementById('payment-form');
        // get url params, consider the framework is a SPA based on # hash, so that i have like /#/page?param=value
        // real example: https://localhost:5001/#/stripe/pay/0c2a1dad-f6a6-4e0b-8879-979021ac26e2?go_to=https://localhost:5001/#/subscribe/stretch.team
        var urlParams =
            window.location.hash.split('?').length > 1
                ? new URLSearchParams(window.location.hash.split('?')[1])
                : new URLSearchParams();
        if (urlParams?.get('redir')) {
            sessionStorage.setItem('redirTo', urlParams?.get('redir'));
        }

        // listen for the submit event
        form.addEventListener('submit', async event => {
            event.preventDefault();
            isPaying = true;
            rememberCheckout(client_secret);
            const prefix = __bakney.env.DOMAIN || window.location.origin;
            const {error} = await stripe.confirmPayment({
                //`Elements` instance that was used to create the Payment Element
                elements,
                confirmParams: {
                    return_url: `${prefix}/#/stripe/payment/done`,
                },
            });

            isPaying = false;

            if (error) {
                // This point will only be reached if there is an immediate error when
                // confirming the payment. Show error to your customer (for example, payment
                // details incomplete)
                const messageContainer = document.querySelector('#error-message');
                messageContainer.textContent = error.message;
            } else {
                // Your customer will be redirected to your `return_url`. For some payment
                // methods like iDEAL, your customer will be redirected to an intermediate
                // site first to authorize the payment, then redirected to the `return_url`.
            }
        });

        paymentElement.on('ready', () => {
            loaded = true;
            // spinner stop
            unblockPage();
        });

        paymentElement.on('loaderror', () => {
            // spinner stop
            unblockPage();
            swal.fire({
                text: 'Scusa, ho individuato degli errori, riprova.',
                icon: 'error',
                buttonsStyling: false,
                confirmButtonText: 'Ok!',
                customClass: {
                    confirmButton: 'btn font-weight-bold btn-light-primary',
                },
            }).then(function () {
                replace('/payment/list');
                window.scrollTo({top: 0, behavior: 'smooth'});
            });
        });
    }
</script>

<!--begin::Entry-->
<div  class="d-flex flex-column-fluid">
    <!--begin::Container-->
    <div class="container {inModal ? 'p-0' : ''}">
        {#if JSON.stringify($userData) === '{}' || !$userData}
            <div class="row">
                <!-- LOGO IMAGE -->
                <div class="col-12 text-center my-8">
                    <img src={$oemConfig?.logo || ''} alt="Logo" class="max-h-75px" style="max-width: 200px;" />
                </div>
            </div>
        {/if}
        <!-- svelte-ignore missing-declaration -->
        <div class="{!inModal ? 'card card-custom' : ''} gutter-b">
            {#if !inModal}
                <div class="card-header px-0 bg-white">
                    <div class="card-title d-flex align-items-center justify-content-between w-100">
                        <div class="font-size-h3 font-weight-boldest text-primary">Cassa</div>

                        <div class="d-flex align-items-center">
                            <span class="text-dark font-weight-boldest font-size-h5 py-2 mr-4"> Totale </span>
                            <span class="text-dark font-weight-boldest font-size-h5 py-2">
                                €{data?.amount?.replace(',', '').replace('.', ',') || ''}
                            </span>
                        </div>
                    </div>
                </div>
            {/if}
            <div class="card-body px-0">
                <div class="row" style={!loaded ? 'opacity:0.3;pointer-events:none' : ''}>
                    <div class="col-12 {!inModal ? 'col-lg-7 px-3' : ''}" style="padding-top: 1rem !important;">
                        <div class="mb-8">
                            <h4>Riepilogo Costi</h4>
                            <div>
                                <div class="card-body p-0 pt-7">
                                    <!--begin::Item-->

                                    <!--end::Item-->
                                    <!--begin::Item-->
                                    <div
                                        id="accordion-payment-details"
                                        class="accordion accordion-light accordion-toggle-arrow">
                                        <div
                                            class="d-flex align-items-center justify-content-between p-0 rounded gutter-b collapsed"
                                            data-toggle="collapse"
                                            data-target="#info-payment-invoice"
                                            style="cursor: pointer;">
                                            <!--begin::Icon-->
                                            <div
                                                class="d-none d-lg-flex align-items-center gap-2 bg-light rounded-lg px-3 py-2">
                                                {#if subjectMap[data?.subject]?.value == 'subscription'}
                                                    <Files size={24} weight="duotone" />
                                                    <span class="text-dark-75 font-weight-bolder font-size-lg mb-0">
                                                        {subjectMap[data?.subject]?.text}
                                                    </span>
                                                {:else if subjectMap[data?.subject]?.value == 'course'}
                                                    <PersonSimpleRun size={24} weight="duotone" />
                                                    <span class="text-dark-75 font-weight-bolder font-size-lg mb-0">
                                                        {subjectMap[data?.subject]?.text}
                                                    </span>
                                                {:else if subjectMap[data?.subject]?.value == 'other'}
                                                    <Wallet size={24} weight="duotone" />
                                                    <span class="text-dark-75 font-weight-bolder font-size-lg mb-0">
                                                        {subjectMap[data?.subject]?.text}
                                                    </span>
                                                {/if}
                                            </div>
                                            <!--end::Icon-->
                                            <!--begin::Description-->
                                            <div class="ml-1 p-0">
                                                <h3 class="text-dark-75 font-weight-bolder font-size-lg mb-0">
                                                    {#if data?.subject == 2}
                                                        {@html `${data?.info?.title}${
                                                            data?.info?.sport_association?.denomination ? ' di ' : ''
                                                        }
                                                    <span>${data?.info?.sport_association?.denomination}</span>`}
                                                    {:else if data?.subject == 1}
                                                        {@html `${subjectMap[data?.subject].text}${
                                                            data?.info?.denomination ? ' a ' : ''
                                                        }
                                                    <span>${data?.info?.denomination}</span>`}
                                                    {:else if data?.subject == 0}
                                                        {@html `${subjectMap[data?.subject].text} 
                                                    <span>${
                                                        data?.info?.event_title ||
                                                        data?.info?.payment_category_name ||
                                                        data?.info?.denomination
                                                    }</span>`}
                                                    {/if}
                                                </h3>
                                            </div>
                                            <div class="ml-1 p-4">
                                                <span class="text-dark-80 font-weight-bold font-size-lg"
                                                    >€{data?.amount?.replace(',', '').replace('.', ',') || ''} x 1</span>
                                            </div>
                                            <!--end::Description-->
                                        </div>

                                        {#if Array.from(data?.info?.meta_payment_categories || []).length > 0}
                                            <div class="px-2">
                                                <div class="separator separator-dashed my-4" />
                                                <div class="m-0 p-0">
                                                    <h4 class="mb-2">Altre Causali</h4>
                                                </div>
                                                {#each Array.from(data?.info?.meta_payment_categories || []) as item, idx}
                                                    <div class="d-flex justify-content-between align-items-center">
                                                        <div class="p-0">
                                                            <h3
                                                                class="text-primary font-weight-bolder font-size-lg mb-0">
                                                                {item?.payment_category_name || 'Casuale ' + (idx + 1)}
                                                            </h3>
                                                        </div>
                                                        <div class="ml-1 p-4">
                                                            <span class="text-dark-80 font-weight-bold font-size-lg"
                                                                >€{String(parseFloat(item?.amount).toFixed(2))
                                                                    ?.replace(',', '')
                                                                    ?.replace('.', ',') || ''} x 1</span>
                                                        </div>
                                                    </div>
                                                {/each}
                                                <div class="separator separator-dashed my-4" />
                                            </div>
                                        {/if}
                                        <div
                                            id="info-payment-invoice"
                                            data-parent="#accordion-payment-details"
                                            class="p-2 mb-5 collapse show"
                                            style="max-width:100%;">
                                            <!--begin::Description-->
                                            <div>
                                                <h4 class="mb-6">Informazioni Ricevuta</h4>
                                                <span class="text-primary font-weight-bolder font-size-lg py-2 mr-4"
                                                    >Intestatario</span>
                                                <br />
                                                <span class="text-dark font-weight-bolder font-size-lg py-2"
                                                    >{data?.associate?.first_name || ''}
                                                    {data?.associate?.last_name || ''}</span>
                                                <br /><br />
                                                <span class="text-primary font-weight-bolder font-size-lg py-2 mr-4"
                                                    >Codice Fiscale</span>
                                                <br />
                                                <span class="text-dark font-weight-bolder font-size-lg py-2"
                                                    >{data?.associate?.tax_code || ''}</span>
                                            </div>
                                            <!--end::Description-->
                                        </div>
                                    </div>
                                    <!--end::Item-->
                                    <!--begin::Item-->
                                    <div class="d-flex align-items-center" style="border-top: 0.2rem solid var(--border-color);">
                                        <!--begin::Content-->
                                        <div class="d-flex align-items-center flex-wrap flex-row-fluid p-2">
                                            <!--begin::Text-->
                                            <div class="d-flex flex-column pr-5 flex-grow-1" />
                                            <!--end::Text-->
                                            <!--begin::Label-->
                                            <span class="text-dark font-weight-boldest font-size-h3 py-2 mr-4"
                                                >Totale</span>

                                            <span class="text-dark font-weight-boldest font-size-h3 py-2"
                                                >€{data?.amount?.replace(',', '').replace('.', ',') || ''}</span>
                                            <!--end::Label-->
                                        </div>
                                        <!--end::Content-->
                                    </div>
                                    <!--end::Item-->
                                </div>

                                <!-- <br>
                  <pre style="height: fit-content;">
                    {JSON.stringify(data, null, 4) || 'n.a.'}
                  </pre> -->
                            </div>
                        </div>
                    </div>
                    <div class="col-12 {!inModal ? 'col-lg-5 p-4 p-lg-8' : ''}" style="padding-top: 1rem !important;">
                        <form id="payment-form">
                            <div class="mb-8">
                                <h4>Dati pagamento</h4>
                            </div>

                            {#if data?.info?.checkout_info && data?.info?.checkout_info !== '' && data?.info?.checkout_info !== '<p><br></p>'}
                                <div class="border border-secondary rounded-xl p-4 mb-6">
                                    <h6
                                        class="text-dark
                                     font-weight-boldest mb-4">
                                        Informazioni aggiuntive
                                    </h6>
                                    <div>
                                        {@html data?.info?.checkout_info}
                                    </div>
                                </div>
                            {/if}
                            <div id="payment-element">
                                <!-- Elements will create form elements here -->
                            </div>
                            {#if loaded}
                                <button
                                    in:fade
                                    class="btn btn-primary mt-8 w-100 d-flex align-items-center justify-content-center"
                                    id="submit">
                                    {#if isPaying}
                                        <Circle size="18" color="#FFFFFF" unit="px" duration="1s" />
                                        <span class="ml-2">Pagamento in corso</span>
                                    {:else}
                                        Paga ora
                                    {/if}
                                </button>
                            {/if}
                            <div id="error-message">
                                <!-- Display error message to your customers here -->
                            </div>
                        </form>
                    </div>
                </div>
            </div>
        </div>
        {#if JSON.stringify($userData) === '{}' || !$userData}
            <hr class="my-8" />
            <div class="row">
                <!-- LOGO IMAGE -->
                <div class="col-12 text-center text-black font-weight-boldest mb-1">
                    Il pagamento è gestito da <a
                        href="https://stripe.com/it"
                        target="_blank"
                        class="font-weight-boldest">Stripe</a
                    >, un intermediario di pagamento sicuro e affidabile.
                </div>
                <div class="col-12 text-center mb-4">
                    {#if $oemConfig?.displaySettings?.sidebar?.showPrivacyPolicy && $oemConfig?.privacyPolicyUrl}
                        <a
                            href={$oemConfig.privacyPolicyUrl}
                            class="m-0 p-0 text-primary font-weight-bolder font-size-xs"
                            title="Privacy Policy ">Privacy Policy</a>
                        ·
                    {/if}
                    {#if $oemConfig?.displaySettings?.sidebar?.showTermsOfService && $oemConfig?.termsOfServiceUrl}
                        <a
                            href={$oemConfig.termsOfServiceUrl}
                            class="m-0 p-0 text-primary font-weight-bolder font-size-xs"
                            title="Termini e Condizioni ">Termini e Condizioni</a>
                        <!-- svelte-ignore a11y-invalid-attribute -->
                        ·
                    {/if}
                </div>
            </div>
        {/if}
    </div>
</div>
