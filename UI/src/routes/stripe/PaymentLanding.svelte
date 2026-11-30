<script>
    import {onMount} from 'svelte';
    import {apiFetch, replaceUID} from 'utils/ApiMiddleware';
    import {ArrowRight} from 'phosphor-svelte';
    import {EURcurrency} from 'utils/Functions.js';
    import {CART_STORAGE_KEY, CHECKOUT_SUMMARY_KEY, summaryForIntent} from 'utils/cartPayments.js';

    let paymentSuccess = false;
    let showResult = false;
    let summary = null;
    let redirTo = sessionStorage.getItem('redirTo') || '/#/payment/list';

    onMount(() => {
        var urlParams;
        (window.onpopstate = function () {
            var match,
                pl = /\+/g, // Regex for replacing addition symbol with a space
                search = /([^&=]+)=?([^&]*)/g,
                decode = function (s) {
                    return decodeURIComponent(s.replace(pl, ' '));
                },
                query = window.location.search.substring(1);

            urlParams = {};
            while ((match = search.exec(query))) urlParams[decode(match[1])] = decode(match[2]);
        })();

        apiFetch(
            `${replaceUID(__bakney.env.API.STRIPE.PAY, 'stripe-checkout')}?payment_intent_id=${
                urlParams.payment_intent
            }`,
            {method: 'POST'}
        );

        if (urlParams.redirect_status) {
            if (urlParams.redirect_status == 'succeeded') {
                paymentSuccess = true;
            }
        }
        // What was paid, kept by the checkout page before it handed over to Stripe.
        summary = summaryForIntent(sessionStorage.getItem(CHECKOUT_SUMMARY_KEY), urlParams.payment_intent);
        if (paymentSuccess) sessionStorage.removeItem(CART_STORAGE_KEY);
        showResult = true;
        redirTo = sessionStorage.getItem('redirTo') || '/#/payment/list';
    });

    function finish() {
        sessionStorage.removeItem('redirTo');
        sessionStorage.removeItem(CHECKOUT_SUMMARY_KEY);
    }
</script>

{#if showResult}
    <div style="margin: auto; text-align: center;">
        <div class="mb-10">
            {#if paymentSuccess}
                <img src="/static/onboarded_ok.png" alt="" style="max-width: 100%;width: 600px;" />
                <br />
                <h2 class="display-4 text-center text-dark-75 font-weight-bolder py-3">
                    <img src="/static/stripe_watermark.png" alt="" style="max-width: 50%; width: 100px;" /> <br />
                    Pagamento effettuato con successo!
                </h2>
            {:else}
                <img src="/static/onboarded_ko.png" alt="" style="max-width: 100%;width: 600px;" />
                <br />
                <h2 class="display-4 text-center text-dark-75 font-weight-bolder py-3">
                    <img src="/static/stripe_watermark.png" alt="" style="max-width: 50%; width: 100px;" /> <br />
                    Si sono verificati degli errori nel completare il pagamento!
                </h2>
            {/if}
            {#if summary}
                <div class="border rounded-lg p-4 mx-auto mt-4 text-left" style="max-width: 32rem;">
                    <p class="font-weight-bolder text-dark mb-3">
                        {paymentSuccess ? 'Hai pagato' : 'Importo non addebitato'}
                    </p>
                    <ul class="list-unstyled mb-3">
                        {#each summary.items as item}
                            <li class="d-flex justify-content-between mb-2">
                                <span class="mr-4">{item.title}</span>
                                <span class="text-nowrap font-weight-bold">{EURcurrency.format(item.amount)}</span>
                            </li>
                        {/each}
                    </ul>
                    <div class="d-flex justify-content-between border-top pt-3 font-weight-boldest font-size-h5">
                        <span>Totale</span>
                        <span>{EURcurrency.format(summary.total)}</span>
                    </div>
                    {#if paymentSuccess}
                        <p class="text-muted mt-3 mb-0">La ricevuta sarà disponibile nella sezione Pagamenti.</p>
                    {/if}
                </div>
            {/if}
        </div>
        <a
            href={redirTo}
            on:click={finish}
            class="btn btn-pill btn-primary font-weight-bolder py-4 px-8">
            Continua
            <ArrowRight size={16} weight="bold" class="text-primary ml-2" />
        </a>
    </div>
{/if}
