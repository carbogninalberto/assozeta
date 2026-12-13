<script>
    import {createEventDispatcher, onMount} from 'svelte';
    import BasicModal from 'components/modals/BasicModal.svelte';
    import {messageTemplateRequest} from '../../messageTemplates';
    import OutgoingMessage from './OutgoingMessage.svelte';

    export let template;
    const dispatch = createEventDispatcher();
    let options = [];
    let loading = true;
    let error = '';
    let person = '';
    let ready = false;
    let search = '';
    $: filtered = options.filter(row => row.name.toLowerCase().includes(search.trim().toLowerCase()));

    async function load() {
        loading = true;
        error = '';
        try {
            const result = await messageTemplateRequest(__bakney.env.API.PERSONAS.ALL);
            options = result.data.map(person => ({
                id: person.associate_id,
                name: [person.first_name, person.last_name].filter(Boolean).join(' ') || person.associate_id,
            })).sort((a, b) => a.name.localeCompare(b.name, 'it'));
        } catch (failure) {
            error = failure.message;
        } finally {
            loading = false;
        }
    }

    onMount(load);
</script>

{#if ready}
    <OutgoingMessage associateId={person} initialTemplate={template} on:close />
{:else}
    <BasicModal show title="Scegli destinatario" showTitle modalSize="md" actionButton="Continua"
        actionDisabled={!person} on:confirm={() => ready = true} on:close={() => dispatch('close')}>
        <p>Modello <strong>{template.name} · {template.locale}</strong></p>
        {#if loading}
            <p role="status">Caricamento delle anagrafiche…</p>
        {:else if error}
            <p role="alert">{error}</p>
            <button type="button" class="btn btn-light-primary" on:click={load}>Riprova</button>
        {:else if !options.length}
            <p>Non ci sono anagrafiche disponibili.</p>
        {:else}
            {#if options.length > 12}
                <label for="person-filter">Cerca per nome</label>
                <input id="person-filter" class="form-control mb-3" type="search" bind:value={search} on:input={() => person = ''} />
            {/if}
            <label for="template-person">Destinatario</label>
            <select id="template-person" class="form-control mb-4" bind:value={person}>
                <option value="">{filtered.length ? 'Seleziona una persona' : 'Nessun risultato'}</option>
                {#each filtered as row (row.id)}
                    <option value={row.id}>{row.name}</option>
                {/each}
            </select>
            <p class="text-muted">Controlla il recapito nell’anteprima prima di inviare.</p>
        {/if}
    </BasicModal>
{/if}
