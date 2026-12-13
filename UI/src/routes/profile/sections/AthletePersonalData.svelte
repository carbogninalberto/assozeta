<script>
    import {onMount} from 'svelte';
    import {apiFetch} from 'utils/ApiMiddleware.js';
    import {personalDataFromSubscriptions} from 'utils/athleteApp.js';

    let people = [];
    let loading = true;
    let failed = false;

    onMount(async () => {
        try {
            const res = await apiFetch(__bakney.env.API.SUBSCRIPTION.LIST, {method: 'GET'});
            if (res.error) failed = true;
            else people = personalDataFromSubscriptions(Object.values(res.response?.data || {}));
        } catch {
            failed = true;
        } finally {
            loading = false;
        }
    });
</script>

<section aria-labelledby="bkn_personal_data_title" class="mt-12">
    <h5 id="bkn_personal_data_title" class="font-weight-boldest mb-2 font-size-h2">Dati anagrafici</h5>
    <p class="text-muted font-size-sm mb-6">
        Questi sono i dati che la tua associazione ha registrato. Per correggerli contatta l'associazione.
    </p>
    {#if loading}
        <p class="text-muted" role="status">Caricamento dati…</p>
    {:else if failed}
        <p class="text-danger" role="alert">Impossibile caricare i dati anagrafici. Ricarica la pagina per riprovare.</p>
    {:else if people.length === 0}
        <p class="text-muted">Nessun dato anagrafico: non risultano iscrizioni a tuo nome.</p>
    {:else}
        {#each people as person (person.id)}
            <div class="border rounded-lg p-4 mb-4">
                <h6 class="font-weight-bolder mb-1">{person.name}</h6>
                {#if person.association}
                    <p class="text-muted font-size-sm mb-3">{person.association}</p>
                {/if}
                <dl class="row mb-0">
                    {#each person.fields as field (field.name)}
                        <dt class="col-5 col-md-3 font-weight-bold">{field.label}</dt>
                        <dd class="col-7 col-md-9 text-break">{field.value ?? '—'}</dd>
                    {/each}
                </dl>
            </div>
        {/each}
    {/if}
</section>
