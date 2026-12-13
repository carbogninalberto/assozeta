<script>
    import Switch from '../../../components/inputs/Switch.svelte';
    import {events, credentials, renderTemplate, templateRoute, reviewStatus} from './whatsApp.js';

    export let config;
    export let draft;
    export let catalog;
    export let loadTemplates;
    export let loading;
    export let catalogError;

    let copyStatus = '';
    $: senderChanged = draft.phone_number_id !== config.phone_number_id || draft.business_account_id !== config.business_account_id
        || !!draft.secrets.access_token || draft.clear.access_token;
    $: available = catalog?.filter(t => t.supported && t.parameter_count <= 1) || [];
    $: noRoutes = !Object.values(draft.routes).some(Boolean) && !Object.keys(draft.otherRoutes).length;

    async function copyWebhook() {
        try {
            await navigator.clipboard.writeText(config.webhook_url);
            copyStatus = 'Copiato';
        } catch {
            copyStatus = 'Seleziona e copia l’indirizzo qui sopra.';
        }
    }
</script>

<p class="si-hint">
    {config.source === 'instance' ? 'Valori salvati nell’istanza.' : 'Valori del server.'}
    Puoi configurare e verificare il mittente anche con WhatsApp disattivato.
    {#if !draft.enabled}Gli invii in coda sono sospesi.{/if}
</p>

<h4>1. Collega il mittente</h4>
<p class="si-hint">Apri la tua app in <a href="https://developers.facebook.com/apps/" target="_blank" rel="noopener noreferrer">Meta for Developers</a>.
    In WhatsApp → Configurazione API seleziona il mittente e copia i due ID numerici.</p>
<div class="si-grid-2">
    <label>ID numero di telefono<input class="form-control" bind:value={draft.phone_number_id} aria-label="ID numero di telefono" aria-describedby="wa-phone-help" inputmode="numeric" pattern="[0-9]+" title="Solo le cifre del Phone number ID, non il numero di telefono" maxlength="64" required={draft.enabled} />
        <span class="si-hint" id="wa-phone-help">Phone number ID del mittente. Non inserire il numero con prefisso.</span>
    </label>
    <label>ID account WhatsApp Business<input class="form-control" bind:value={draft.business_account_id} aria-label="ID account WhatsApp Business" aria-describedby="wa-waba-help" inputmode="numeric" pattern="[0-9]+" title="Solo le cifre del WhatsApp Business Account ID" maxlength="64" required={draft.enabled} />
        <span class="si-hint" id="wa-waba-help">WhatsApp Business Account ID (WABA) che contiene i modelli.</span>
    </label>
    {#each credentials as {key, label, help}}
        <div class="si-field">
            <label>{label}
                <input type="password" class="form-control" autocomplete="new-password" maxlength="2000" bind:value={draft.secrets[key]}
                    required={draft.enabled && !config[key + '_configured']} disabled={draft.clear[key]} aria-describedby={'wa-help-' + key}
                    placeholder={config[key + '_configured'] ? 'Salvato (lascia vuoto)' : ''} />
            </label>
            <span class="si-hint" id={'wa-help-' + key}>{help}</span>
            {#if config[key + '_configured']}
                <Switch id={'whatsapp-clear-' + key} label={'Rimuovi ' + label.toLowerCase()} bind:checked={draft.clear[key]} disabled={!!draft.secrets[key]} />
            {/if}
        </div>
    {/each}
</div>

<h4>2. Configura le ricevute</h4>
<p class="si-hint">Salva il token di verifica qui e inseriscilo anche nella configurazione webhook di Meta. Registra questo URL pubblico HTTPS e iscriviti al campo <code>messages</code> per il tuo WABA.</p>
{#if config.webhook_url}
    <div class="wa-endpoint">
        <code>{config.webhook_url}</code>
        <button type="button" class="btn btn-sm btn-light-primary" on:click={copyWebhook}>Copia URL webhook</button>
        <span class="si-hint" role="status">{copyStatus}</span>
    </div>
{/if}

<h4>3. Scegli gli invii automatici</h4>
<p class="si-hint">Le regole si applicano a tutte le associazioni dell’istanza. Attiva solo gli eventi per cui puoi contattare i destinatari. Serve un numero internazionale nel profilo dell’utente che riceve la notifica.</p>
{#if draft.invalidRoutes}
    <div class="alert alert-warning" role="alert">
        Le regole salvate contengono valori non leggibili. Verifica la configurazione originale prima di sostituirli.
        <label class="d-block mt-2"><input type="checkbox" required bind:checked={draft.replaceInvalid} /> Sostituisci le regole non leggibili con le scelte qui sotto</label>
    </div>
{/if}
{#if Object.keys(draft.otherRoutes).length}
    <p class="si-hint">Altre regole conservate per gli eventi {Object.keys(draft.otherRoutes).join(', ')}.</p>
{/if}
<div class="d-flex align-items-center flex-wrap mb-4" style="gap: .75rem">
    <button type="button" class="btn btn-light-primary" disabled={senderChanged || !config.business_account_id || !config.access_token_configured}
        on:click={loadTemplates}>{loading ? 'Caricamento…' : 'Aggiorna modelli Meta'}</button>
    <span class="si-hint" role="status">
        {#if senderChanged || !config.business_account_id || !config.access_token_configured}
            Salva prima ID e token per caricare le traduzioni.
        {:else if catalog}
            {available.length} modelli utilizzabili per gli eventi.
        {:else}
            Carica le traduzioni approvate per scegliere un modello.
        {/if}
    </span>
</div>
{#if catalogError}<p class="text-danger" role="alert">{catalogError}</p>{/if}
{#if catalog && !senderChanged}
    {#if !catalog.length}
        <p class="si-hint">Nessun modello trovato. Puoi inviare una proposta a Meta nella sezione sotto.</p>
    {:else}
        <details class="mb-4">
            <summary>Stato dei modelli Meta ({catalog.length})</summary>
            {#each catalog as t}
                <div class="wa-model">
                    <strong>{t.name} · {t.language}</strong> · {reviewStatus[t.status] || t.status}
                    <div class="wa-copy">{t.body}</div>
                    {#if t.reason}<span class="si-hint">{t.reason}</span>
                    {:else if t.parameter_count > 1}<span class="si-hint">Usabile per la prova e i messaggi personalizzati. Per gli eventi serve al massimo una variabile.</span>{/if}
                </div>
            {/each}
        </details>
    {/if}
{/if}
<div class="si-grid-2">
    {#each events as {key, label, help, sample}}
        {@const route = draft.routes[key]}
        {@const selected = available.find(t => templateRoute(t) === route)}
        <div class="si-field">
            <label>{label}
                <select class="form-control" aria-label={label} bind:value={draft.routes[key]}>
                    <option value="">Nessun invio</option>
                    <option value="text">Testo della notifica</option>
                    {#if route && route !== 'text' && !selected}
                        <option value={route} disabled>{route.split('/').slice(0, 2).join(' · ')} (salvato)</option>
                    {/if}
                    {#each available as t}
                        <option disabled={senderChanged} value={templateRoute(t)}>{t.name} · {t.language} · {t.parameter_count ? 'con notifica' : 'testo fisso'}</option>
                    {/each}
                </select>
            </label>
            <span class="si-hint">{help}</span>
            {#if route === 'text'}
                <span class="si-hint">Meta consente il testo libero solo entro 24 ore dall’ultimo messaggio del destinatario. Per le notifiche successive scegli un modello approvato.</span>
            {:else if route && !selected}
                <span class:text-danger={!!catalog} class="si-hint">{catalog ? 'Traduzione non più disponibile o incompatibile. Scegli un’altra opzione.' : 'Aggiorna i modelli per controllare la regola salvata.'}</span>
            {/if}
            {#if route === 'text' || selected}
                <span class="si-hint">Esempio</span>
                <div class="wa-copy">{selected ? renderTemplate(selected.body, [sample]) : sample}</div>
            {/if}
        </div>
    {/each}
</div>
{#if noRoutes}
    <p class="mt-4 mb-0 si-hint" role="status">Nessun invio automatico. Puoi abilitare il mittente per le prove e i messaggi personalizzati.</p>
{/if}
{#if senderChanged && Object.values(draft.routes).some(route => route && route !== 'text')}
    <p class="mt-4 text-warning">Se cambi mittente o token, verifica di nuovo i modelli prima di attivare gli invii.</p>
{/if}

<style>
    h4 {font-size: 1.12rem; margin: 1.65rem 0 .6rem;}
    .si-grid-2 {align-items: start;}
    .wa-endpoint {display: flex; flex-wrap: wrap; align-items: center; gap: .75rem;}
    .wa-endpoint code {overflow-wrap: anywhere; min-width: 0;}
    .wa-model {padding: .75rem 0; border-bottom: 1px solid var(--border-color);}
    .wa-copy {padding: .7rem; border-radius: .45rem; background: var(--bg-hover); white-space: pre-wrap; overflow-wrap: anywhere; font-weight: 400;}
</style>
