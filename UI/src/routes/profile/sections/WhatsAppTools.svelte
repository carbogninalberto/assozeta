<script>
    import {v4 as uuidv4} from 'uuid';
    import InstanceDialog from './InstanceDialog.svelte';
    import {deliveryHelp, deliveryStatus, events, renderTemplate, reviewStatus} from './whatsApp.js';
    import {formatDate} from './instanceFormat.js';

    export let config;
    export let catalog;
    export let catalogError;
    export let loadTemplates;
    export let request;
    export let disabled;
    export let changes;
    export let busy;

    let name = '';
    let language = 'it';
    let body = '';
    let examples = [];
    let recipient = '';
    let selection = '';
    let parameters = [];
    let confirmOpen = false;
    let pending = null;
    let previousTest = null;
    let history;
    let status = '';
    let error = '';
    let historyError = '';
    let loadingHistory = false;
    let detailsOpen = false;
    $: options = catalog?.filter(t => t.supported) || [];
    $: selected = options.find(t => t.name + '/' + t.language === selection);
    $: count = Math.min(10, (body.match(/\{\{[0-9]+\}\}/g) || []).length);
    $: canRead = config.business_account_id && config.access_token_configured;
    $: blocked = changes || disabled || busy;

    function prepare(action) {
        if (blocked) return;
        error = status = '';
        if (action === 'send' && selected) {
            const values = parameters.slice(0, selected.parameter_count);
            const test = {recipient, name: selected.name, language: selected.language, body: selected.body, parameters: values};
            const key = JSON.stringify(test);
            if (previousTest?.key !== key) previousTest = {key, id: uuidv4()};
            pending = {action, ...test, request_id: previousTest.id};
        } else if (action === 'register') {
            pending = {action, name, language, body, examples: examples.slice(0, count)};
        } else return;
        confirmOpen = true;
    }

    async function refreshHistory() {
        if (loadingHistory) return;
        loadingHistory = true;
        historyError = '';
        try {
            history = await request('/admin/whatsapp');
        } catch (e) {
            historyError = e.message;
        } finally {
            loadingHistory = false;
        }
    }

    async function submit() {
        if (!pending || !confirmOpen || blocked) return;
        busy = true;
        error = status = '';
        try {
            const answer = await request('/admin/whatsapp', {method: 'POST',
                body: JSON.stringify({...pending, confirmed: true, revision: config.revision})});
            if (pending.action === 'register') {
                status = 'Modello inviato a Meta. ' + (reviewStatus[answer.status] || answer.status) + '. Aggiorna i modelli per controllarne lo stato.';
                name = body = '';
                examples = [];
                detailsOpen = false;
            } else {
                status = 'Prova registrata. ' + (deliveryStatus[answer.status] || answer.status) + '.';
                previousTest = null;
                await refreshHistory();
            }
        } catch (e) {
            error = e.message;
            if (pending.action === 'send') await refreshHistory();
        } finally {
            busy = confirmOpen = false;
        }
    }
</script>

<section class="wa-tools">
    <h4>4. Verifica la consegna</h4>
    <p class="si-hint">La verifica del mittente controlla ID e token. Per verificare l’invio scegli un modello approvato e un numero di prova autorizzato. Gli eventi automatici possono restare disattivati.</p>
    {#if changes}
        <p class="si-hint">Salva o annulla le modifiche per usare gli strumenti Meta.</p>
    {:else if !config.enabled}
        <p class="si-hint">Abilita e salva WhatsApp Business per inviare una prova.</p>
    {/if}
    {#if canRead}
        <div class="d-flex flex-wrap mb-4" style="gap: .75rem">
            <button type="button" class="btn btn-sm btn-light-primary" disabled={blocked} on:click={loadTemplates}>Carica modelli per la prova</button>
            <button type="button" class="btn btn-sm btn-light" disabled={blocked} aria-expanded={detailsOpen} on:click={() => detailsOpen = !detailsOpen}>
                {detailsOpen ? 'Chiudi proposta' : 'Proponi un modello a Meta'}
            </button>
        </div>
        {#if catalogError}<p class="text-danger">{catalogError}</p>{/if}
        {#if detailsOpen}
            <form on:submit|preventDefault={() => prepare('register')}>
                <fieldset disabled={blocked}>
                    <legend>Nuovo modello Meta</legend>
                    <p class="si-hint">Solo notifiche di servizio (Utility). Usa testo fisso o fino a dieci variabili in ordine numerico, dalla prima {'{{1}}'}. Gli eventi automatici accettano zero o una variabile. Non inserire dati reali negli esempi.</p>
                    <div class="si-grid-2">
                        <label>Nome modello Meta
                            <input class="form-control" bind:value={name} required pattern="[a-z0-9_]+" maxlength="512" placeholder="conferma_pagamento" title="Solo lettere minuscole, numeri e trattini bassi" />
                        </label>
                        <label>Lingua Meta
                            <input class="form-control" bind:value={language} required pattern="[a-zA-Z0-9_]+" maxlength="35" placeholder="it" title="Codice di lingua Meta, ad esempio it o en_US" />
                        </label>
                        <label class="wide">Testo del modello
                            <textarea class="form-control" bind:value={body} rows="3" maxlength="1024" placeholder={'Abbiamo ricevuto il pagamento. Dettagli {{1}}.'} required></textarea>
                        </label>
                        {#each Array(count) as _, i}
                            <label>Esempio per {'{{' + (i + 1) + '}}'}
                                <input class="form-control" bind:value={examples[i]} maxlength="1024" required />
                            </label>
                        {/each}
                    </div>
                    <button class="btn btn-light-primary mt-3" type="submit">Controlla proposta</button>
                </fieldset>
            </form>
        {/if}
        {#if config.enabled && catalog}
            {#if options.length}
                <form on:submit|preventDefault={() => prepare('send')}>
                    <fieldset disabled={blocked}>
                        <legend>Messaggio di prova</legend>
                        <div class="si-grid-2">
                            <label>Numero di prova
                                <input type="tel" class="form-control" placeholder="+39…" bind:value={recipient} maxlength="32" required />
                            </label>
                            <label>Modello di prova
                                <select class="form-control" bind:value={selection} required on:change={() => parameters = []}>
                                    <option value="">Scegli una traduzione</option>
                                    {#each options as t}
                                        <option value={t.name + '/' + t.language}>{t.name} · {t.language}</option>
                                    {/each}
                                </select>
                            </label>
                            {#each Array(selected?.parameter_count || 0) as _, i}
                                <label>Valore per {'{{' + (i + 1) + '}}'}
                                    <input class="form-control" bind:value={parameters[i]} maxlength="1024" required />
                                </label>
                            {/each}
                        </div>
                        {#if selected}
                            <p class="wa-preview" aria-live="polite">{renderTemplate(selected.body, parameters)}</p>
                        {/if}
                        <button class="btn btn-primary mt-3" type="submit" disabled={!selected}>Prepara prova</button>
                    </fieldset>
                </form>
            {:else}
                <p class="si-hint">Nessun modello approvato compatibile. Controlla lo stato dei modelli sopra.</p>
            {/if}
        {/if}
    {/if}
    {#if error}<p class="text-danger mt-3" role="alert">{error}</p>{/if}
    {#if status}<p class="mt-3" role="status">{status}</p>{/if}
    <h4>Ricevute e attività</h4>
    <p class="si-hint">Ultimi 20 invii di prova di questo mittente e notifiche dell’istanza. L’accettazione da parte di Meta precede la conferma di consegna.</p>
    <button class="btn btn-light-primary btn-sm" type="button" disabled={disabled || loadingHistory || busy} on:click={refreshHistory}>
        {loadingHistory ? 'Aggiornamento…' : 'Aggiorna consegne'}
    </button>
    {#if historyError}<p class="text-danger" role="alert">{historyError}</p>{/if}
    {#if history}
        <p class="mt-3 si-hint" role="status">
            {history.last_receipt_at ? 'Ultima ricevuta webhook per una prova del mittente ' + formatDate(history.last_receipt_at) : 'Nessuna ricevuta webhook per una prova del mittente. Dopo un invio controlla la sottoscrizione al campo messages in Meta.'}
        </p>
        <ul class="list-unstyled mb-0">
            {#each history.deliveries as item}
                <li>
                    <div>
                        <strong>{item.event === 'test' ? 'Prova ' + item.recipient : events.find(event => event.key === item.event)?.label}</strong>
                        · {formatDate(item.created_at)} · {deliveryStatus[item.status] || item.status}
                    </div>
                    {#if item.code}<span class="si-hint">{deliveryHelp(item.code)} ({item.code})</span>{/if}
                </li>
            {:else}
                <li>Nessun invio registrato.</li>
            {/each}
        </ul>
    {/if}
</section>

<InstanceDialog bind:open={confirmOpen} title={pending?.action === 'send' ? 'Conferma invio di prova' : 'Conferma proposta a Meta'} locked={busy}>
    {#if pending}
        {#if pending.action === 'send'}
            <p>Confermi che <strong>{pending.recipient}</strong> è un numero di prova autorizzato? Il messaggio verrà messo in coda.</p>
        {:else}
            <p>Meta riceverà il modello e gli esempi per la revisione. Nessun messaggio verrà inviato ai contatti.</p>
        {/if}
        <strong>{pending.name} · {pending.language}</strong>
        <p class="wa-preview">{pending.body}</p>
        {#if pending.parameters?.length || pending.examples?.length}
            <span class="si-hint">Anteprima</span>
            <p class="wa-preview">{renderTemplate(pending.body, pending.parameters || pending.examples)}</p>
        {/if}
    {/if}
    <svelte:fragment slot="footer">
        <button type="button" class="btn btn-light" data-autofocus disabled={busy} on:click={() => confirmOpen = false}>Annulla</button>
        <button type="button" class="btn btn-primary" disabled={blocked} on:click={submit}>{pending?.action === 'send' ? 'Invia prova' : 'Invia a Meta'}</button>
    </svelte:fragment>
</InstanceDialog>

<style>
    .wa-tools {margin-top: 2rem; border-top: 1px solid var(--border-color); padding-top: .5rem;}
    h4,legend {font-size: 1.12rem; margin: 1.3rem 0 .55rem; font-weight: 600;}
    form {background: var(--bg-hover); padding: 1rem; margin-top: 1rem; border-radius: .55rem;}
    fieldset {min-width: 0;}
    legend {margin-top: 0;}
    .wide {grid-column: 1 / -1;}
    .wa-preview {white-space: pre-wrap; overflow-wrap: anywhere; background: var(--bg-card); border: 1px solid var(--border-color); border-radius: .5rem; padding: .8rem; margin: .7rem 0 0;}
    li {border-top: 1px solid var(--border-color); padding: .8rem 0;}
</style>
