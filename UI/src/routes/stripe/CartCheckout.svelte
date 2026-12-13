<script>
    import {onDestroy, onMount} from 'svelte';
    import {brandPalette, stripeAppearance} from 'utils/BrandTheme.js';
    import {apiFetch} from 'utils/ApiMiddleware';
    import {getStripe} from 'utils/stripeLoader.js';
    import {replace} from 'svelte-spa-router';
    import {fade} from 'svelte/transition';
    import {Circle} from 'svelte-loading-spinners';
    import {Files, PersonSimpleRun, Wallet} from 'phosphor-svelte';
    import {toast} from 'svelte-sonner';
    import {blockPage, unblockPage} from 'store/loadingStore.js';
    import {stripeConfig} from 'store/instanceStore.js';
    import {get} from 'svelte/store';
    import {EURcurrency} from 'utils/Functions.js';
    import {
        CART_STORAGE_KEY,
        CHECKOUT_SUMMARY_KEY,
        cartIdsFromHash,
        cartTotal,
        checkoutSummary,
        paymentAmount,
        paymentSubjectLabel,
        paymentTitle,
        selectCartPayments,
        storedCartIds,
    } from 'utils/cartPayments.js';

    export let inModal = false;

    const subjectIcons = {0: Wallet, 1: Files, 2: PersonSimpleRun};

    let stopAppearance;
    let destroyed = false;
    onDestroy(() => {
        destroyed = true;
        stopAppearance?.();
        // Leaving the page must never leave its loading overlay behind.
        unblockPage();
    });

    let cartPayments = [];
    let checkoutInfo = '';
    let clientSecret = '';
    let loaded = false;
    let isPaying = false;

    $: total = cartTotal(cartPayments);

    onMount(async () => {
        blockPage({
            overlayColor: '#000000',
            state: 'primary',
            message: 'Caricamento in corso...',
        });
        try {
            if (!(await loadCart()) || destroyed) return;
            loaded = true;
            await loadStripeComponent();
        } catch (error) {
            console.error('[STRIPE] Cart checkout failed', error);
            leave('Non è stato possibile aprire il carrello, riprova.');
        }
    });

    /** Clears the overlay and goes back to the payments with a message. */
    function leave(message, kind = 'error') {
        unblockPage();
        if (destroyed) return;
        toast[kind](message);
        replace('/payment/list');
    }

    function hasSession() {
        try {
            return JSON.parse(localStorage.getItem('sessionToken')) != null;
        } catch {
            return false;
        }
    }

    /** The signed-in user's payments, or null when they cannot be read. */
    async function fetchPaymentList() {
        if (!hasSession()) return null;
        const res = await apiFetch(__bakney.env.API.PAYMENT.LIST);
        if (res.error || !res.response?.data) return null;
        return Object.values(res.response.data);
    }

    /**
     * Restores the cart (link ids, the stored cart, or the user's unpaid payments on a bare link)
     * and creates its PaymentIntent. Returns false after leaving the page.
     */
    async function loadCart() {
        const linked = cartIdsFromHash(window.location.hash);
        const ids = linked.length ? linked : storedCartIds(sessionStorage.getItem(CART_STORAGE_KEY));
        const list = await fetchPaymentList();
        const selected = list ? selectCartPayments(list, ids) : [];
        // Without the list (no session) the ids are sent as they are and the answer names the payments.
        const payIds = list ? selected.map(payment => String(payment.payment_id)) : ids;
        if (!payIds.length) {
            sessionStorage.removeItem(CART_STORAGE_KEY);
            leave('Non ci sono pagamenti da saldare nel carrello.', 'info');
            return false;
        }
        sessionStorage.setItem(CART_STORAGE_KEY, JSON.stringify(payIds));

        const res = await apiFetch(__bakney.env.API.STRIPE.MULTIPLE_PAY, {
            method: 'POST',
            body: JSON.stringify({payments: payIds}),
        });
        if (res.error || !res.response?.data?.client_secret) {
            leave(
                res.status == 409
                    ? 'I pagamenti online non sono attivi per questa associazione.'
                    : 'Non è stato possibile avviare il pagamento del carrello, riprova.'
            );
            return false;
        }
        const answered = Array.isArray(res.response.payments) ? res.response.payments : [];
        // The list rows say what each payment is for; the answer's rows stand in without a session.
        cartPayments = (selected.length ? selected : answered).filter(payment => payment && payment.paid !== true);
        if (!cartPayments.length || cartTotal(cartPayments) <= 0) {
            sessionStorage.removeItem(CART_STORAGE_KEY);
            leave('Non ci sono pagamenti da saldare nel carrello.', 'info');
            return false;
        }
        clientSecret = res.response.data.client_secret;
        checkoutInfo = res.response.data.info?.checkout_info || '';
        return true;
    }

    async function initStripe() {
        // Read the runtime instance config: Vite inlines `__bakney` per reference, so the
        // key applied at runtime by applyRuntimeConfig is not visible through `__bakney` here.
        const publicKey = get(stripeConfig)?.publicKey;
        if (!publicKey) return console.warn('[STRIPE] Cannot load Stripe Component because of missing public key');
        return getStripe(publicKey);
    }

    async function loadStripeComponent() {
        const stripe = await initStripe();
        if (destroyed) return;
        if (!stripe) return leave('Il pagamento online non è disponibile al momento, riprova più tardi.');

        const options = {
            clientSecret,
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

        // listen for the submit event
        form.addEventListener('submit', async event => {
            event.preventDefault();
            isPaying = true;
            // What is being paid, for the confirmation page.
            sessionStorage.setItem(CHECKOUT_SUMMARY_KEY, JSON.stringify(checkoutSummary(cartPayments, clientSecret)));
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
<div class="d-flex flex-column-fluid">
    <!--begin::Container-->
    <div class="container {inModal ? 'p-0' : ''}">
        <!-- svelte-ignore missing-declaration -->
        <div class="{!inModal ? 'card card-custom' : ''} gutter-b">
            {#if !inModal}
                <div class="card-header px-0 bg-white">
                    <div class="card-title d-flex align-items-center justify-content-between w-100">
                        <h1 class="font-size-h3 font-weight-boldest text-primary mb-0">Cassa</h1>

                        {#if loaded}
                            <div class="d-flex align-items-center">
                                <span class="text-dark font-weight-boldest font-size-h5 py-2 mr-4"> Totale </span>
                                <span class="text-dark font-weight-boldest font-size-h5 py-2">
                                    {EURcurrency.format(total)}
                                </span>
                            </div>
                        {/if}
                    </div>
                </div>
            {/if}
            <div class="card-body px-0">
                <div class="row" style={!loaded ? 'opacity:0.3;pointer-events:none' : ''}>
                    {#if loaded}
                        <div class="col-12 {!inModal ? 'col-lg-7 px-3' : ''}" style="padding-top: 1rem !important;">
                            <div class="mb-8">
                                <h2 class="h4">Riepilogo Costi</h2>
                                <div>
                                    <ul class="card-body p-0 pt-7 list-unstyled mb-0">
                                        {#each cartPayments as payment (payment.payment_id)}
                                            <li class="mb-6">
                                                <div class="d-flex align-items-center justify-content-between p-0 rounded">
                                                    <!--begin::Icon-->
                                                    <div
                                                        class="d-none d-lg-flex align-items-center gap-2 bg-light rounded-lg px-3 py-2">
                                                        <svelte:component
                                                            this={subjectIcons[payment?.subject] || Wallet}
                                                            size={24}
                                                            weight="duotone" />
                                                        <span class="text-dark-75 font-weight-bolder font-size-lg mb-0">
                                                            {paymentSubjectLabel(payment)}
                                                        </span>
                                                    </div>
                                                    <!--end::Icon-->
                                                    <!--begin::Description-->
                                                    <div class="ml-1 p-0 flex-grow-1 px-lg-4">
                                                        <h3 class="text-dark-75 font-weight-bolder font-size-lg mb-1">
                                                            {paymentTitle(payment)}
                                                        </h3>
                                                        {#if payment?.associate?.first_name || payment?.associate?.last_name}
                                                            <span class="text-muted font-weight-bold">
                                                                Intestatario: {payment?.associate?.first_name || ''}
                                                                {payment?.associate?.last_name || ''}
                                                            </span>
                                                        {/if}
                                                    </div>
                                                    <div class="ml-1 p-4 text-nowrap">
                                                        <span class="text-dark-80 font-weight-bold font-size-lg">
                                                            {EURcurrency.format(paymentAmount(payment))}
                                                        </span>
                                                    </div>
                                                    <!--end::Description-->
                                                </div>
                                            </li>
                                        {/each}
                                    </ul>
                                    <!--begin::Item-->
                                    <div
                                        class="d-flex align-items-center"
                                        style="border-top: 0.2rem solid var(--border-color);">
                                        <!--begin::Content-->
                                        <div class="d-flex align-items-center flex-wrap flex-row-fluid p-2">
                                            <div class="d-flex flex-column pr-5 flex-grow-1" />
                                            <span class="text-dark font-weight-boldest font-size-h3 py-2 mr-4">Totale</span>
                                            <span class="text-dark font-weight-boldest font-size-h3 py-2">
                                                {EURcurrency.format(total)}
                                            </span>
                                        </div>
                                        <!--end::Content-->
                                    </div>
                                    <!--end::Item-->
                                </div>
                            </div>
                        </div>
                    {/if}
                    <div class="col-12 {!inModal ? 'col-lg-5 p-4 p-lg-8' : ''}" style="padding-top: 1rem !important;">
                        <form id="payment-form">
                            <div class="mb-8">
                                <h2 class="h4">Dati pagamento</h2>
                            </div>
                            {#if checkoutInfo && checkoutInfo !== '<p><br></p>'}
                                <div class="border border-secondary rounded-xl p-4 mb-6">
                                    <h6
                                        class="text-dark
                                        font-weight-boldest mb-4">
                                        Informazioni aggiuntive
                                    </h6>
                                    <div>
                                        {@html checkoutInfo}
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
                                    disabled={isPaying}
                                    id="submit">
                                    {#if isPaying}
                                        <Circle size="18" color="#FFFFFF" unit="px" duration="1s" />
                                        <span class="ml-2">Pagamento in corso</span>
                                    {:else}
                                        Paga ora {EURcurrency.format(total)}
                                    {/if}
                                </button>
                            {/if}
                            <div id="error-message" role="alert">
                                <!-- Display error message to your customers here -->
                            </div>
                        </form>
                    </div>
                </div>
            </div>
        </div>
    </div>
</div>
