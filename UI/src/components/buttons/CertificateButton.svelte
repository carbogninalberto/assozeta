<script>
    import {Certificate} from 'phosphor-svelte';
    import {createEventDispatcher} from 'svelte';

    const dispatch = createEventDispatcher();

    export let disabled = false;
    export let hidden = false;
    export let popover_text = 'Certificato';
    // A certificateStatus() value: expired and expiring certificates are flagged.
    export let status = '';

    const tones = {expired: 'text-danger', expiring: 'text-warning'};
    const badges = {expired: 'label-danger', expiring: 'label-warning'};

    function open(event) {
        event.preventDefault();
        dispatch('open');
    }
</script>

<button
    type="button"
    {disabled}
    class="btn btn-xs btn-clean btn-icon {tones[status] || 'text-primary'} m-0 mr-2 position-relative {hidden ? 'd-none' : ''}"
    data-toggle="tooltip"
    data-placement="bottom"
    title={popover_text}
    aria-label={popover_text}
    on:touch={open}
    on:click={open}>
    <Certificate size="24" weight="duotone" aria-hidden="true" />
    {#if badges[status]}
        <span
            class="label label-dot {badges[status]} position-absolute"
            style="top: 0; right: 0;"
            aria-hidden="true" />
    {/if}
</button>
