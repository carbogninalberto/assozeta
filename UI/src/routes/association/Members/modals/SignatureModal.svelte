<script>
    import {createEventDispatcher} from 'svelte';
    import BasicModal from 'components/modals/BasicModal.svelte';
    import SmoothSignature from 'components/signature/SmoothSignature.svelte';
    import {apiFetch} from 'utils/ApiMiddleware';
    import {viewDocument} from 'utils/download.js';
    import {toast} from 'svelte-sonner';

    const dispatch = createEventDispatcher();
    export let id;
    export let show;
    export let signature;
    // What is being signed: the enrolment form PDF, whose member and association.
    export let documentId = null;
    export let signerName = '';
    export let associationName = '';
    export let confirmAction = async () => {
        let res = await apiFetch(__bakney.env.API.SUBSCRIPTION.SIGN, {
            method: 'POST',
            body: JSON.stringify({
                subscription_id: id,
                signature: signature,
            }),
        });
        if (!res.error) {
            toast.success('Firma aggiunta con successo.');
            return true;
        }
        toast.error('Firma non salvata, riprova.');
        return false;
    };

    $: signed = !!signature?.there_is_signature;
</script>

<!-- svelte-ignore missing-declaration -->
<BasicModal
    id={`signature-modal-${id}`}
    bind:show
    title="Firma modulo"
    actionButton={'Firma'}
    actionDisabled={!signed}
    showActionButton={true}
    hideOnClickOutside={false}
    on:cancel={() => dispatch('cancel')}
    on:confirm={async () => {
        const ok = await confirmAction();
        dispatch('close', {signed: ok});
    }}
    scrollable={false}>
    <h2 class="text-center pt-8 pb-2">Firma il modulo d'iscrizione</h2>
    <p class="text-center mb-2">
        Stai firmando il modulo d'iscrizione{#if signerName}&nbsp;di <strong>{signerName}</strong>{/if}{#if associationName}&nbsp;per
            <strong>{associationName}</strong>{/if}.
        Con la firma confermi i dati e le dichiarazioni contenuti nel modulo.
    </p>
    {#if documentId}
        <p class="text-center mb-2">
            <button
                type="button"
                class="btn btn-link font-weight-bolder p-0"
                on:click={() => viewDocument(`${__bakney.env.API.DOCUMENT.RETRIEVE}/${documentId}`)}>
                Leggi il modulo prima di firmare
            </button>
        </p>
    {/if}
    <p id={`signature-help-${id}`} class="text-muted text-center font-size-sm mb-4">
        Firma con il dito o con il mouse nel riquadro qui sotto, sopra la linea. Usa “Cancella firma” per ricominciare.
    </p>
    <SmoothSignature
        {signature}
        on:update={e => {
            signature = e.detail;
        }} />
    {#if !signed}
        <p class="text-muted text-center font-size-sm mt-2 mb-0">Il pulsante “Firma” si attiva dopo aver disegnato la firma.</p>
    {/if}
</BasicModal>
