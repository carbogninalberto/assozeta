<script>
    // The document archive lives on MinIO or Garage. Switching copies the
    // documents through the existing runner, which owns retries and history.
    import {v4 as uuidv4} from 'uuid';
    import InstanceDialog from './InstanceDialog.svelte';
    import {historyTone, stageLabel, storageName as operationStorageName} from './operationLabels.js';
    import {
        nextStorageRequest,
        operationForRequest,
        storageFailure,
        storageName,
        storageStatus,
        storageSwitchBody,
    } from './storageSwitch.js';

    export let request;
    export let runner = {available: false, storage: undefined, active: null, history: []};
    export let disabled = false;
    export let blockedReason = '';
    export let busy = false;
    export let unresolved = false;
    export let onOperation = () => {};

    let dialog = null;
    let password = '';
    let error = '';
    let pending = null; // {id, target, ambiguous}; retained until the outcome is known

    $: view = storageStatus(runner?.available === true, runner?.storage);
    $: activeStorage = runner?.active?.kind === 'storage_switch' ? runner.active : null;
    $: lastStorage = (runner?.history || []).find(operation => operation?.kind === 'storage_switch') || null;
    $: shownStorage = activeStorage || lastStorage;
    $: reconcile(pending, runner);

    function reconcile(current, currentRunner) {
        if (!current || !operationForRequest(currentRunner, current.id)) return;
        pending = null;
        unresolved = false;
        busy = false;
        dialog = null;
        password = '';
        error = '';
    }

    function openSwitch(target) {
        if (!target || busy || unresolved || disabled || blockedReason || runner?.active?.kind === 'storage_switch') return;
        pending = nextStorageRequest(null, target, uuidv4);
        unresolved = false;
        dialog = {target};
        password = '';
        error = '';
    }

    function resume() {
        if (busy || !pending) return;
        dialog = {target: pending.target};
        password = '';
        error = '';
    }

    function closeDialog() {
        if (busy) return;
        dialog = null;
        password = '';
    }

    async function submit() {
        if (!dialog || !password || busy || !pending) return;
        if (!unresolved && (disabled || blockedReason)) return;
        if (unresolved && pending.target !== dialog.target) return;

        const target = dialog.target;
        const requestId = pending.id;
        busy = true;
        error = '';
        try {
            const result = await request('/admin/storage-switches', {
                method: 'POST',
                body: JSON.stringify(storageSwitchBody(requestId, target, password)),
            });
            pending = null;
            unresolved = false;
            dialog = null;
            onOperation(result.operation);
        } catch (cause) {
            const failure = storageFailure(cause);
            error = failure.message;
            if (failure.ambiguous && pending) {
                pending = {...pending, ambiguous: true};
                unresolved = true;
            } else {
                unresolved = false;
            }
        } finally {
            busy = false;
            password = '';
        }
    }
</script>

<section class="si-card" aria-labelledby="instance-storage-heading" data-testid="instance-storage">
    <div class="si-card-head">
        <div>
            <h2 id="instance-storage-heading" class="si-title">Archiviazione documenti</h2>
        </div>
    </div>

    {#if view.kind === 'ready'}
        <p>Archivio attuale · <strong>{storageName(view.backend)}</strong></p>
        {#if view.backend}
            {@const target = view.backend === 'minio' ? 'garage' : 'minio'}
            <button type="button" class="btn btn-light-primary si-btn" disabled={disabled || !view.canSwitch || busy || unresolved}
                on:click={() => openSwitch(target)}>Passa a {storageName(target)}</button>
        {/if}

        {#if !view.canSwitch}
            <p class="si-reason mb-0" role="status">{view.reason || 'Il cambio archivio non è disponibile in questo momento.'}</p>
        {:else if blockedReason}
            <p class="si-reason mb-0">{blockedReason}</p>
        {/if}

        {#if unresolved}
            <div class="storage-warning" role="alert">
                <strong>Esito del cambio non confermato</strong>
                <p>{error || 'La richiesta può essere stata accettata. Verifica lo stato prima di inviarne un’altra.'}</p>
                <button type="button" class="btn btn-light btn-sm si-btn" disabled={busy} on:click={resume}>Riprendi verifica</button>
            </div>
        {/if}

    {:else if view.kind === 'unsupported'}
        <p class="storage-unsupported" role="status">Il servizio di aggiornamento installato non fornisce lo stato dell’archivio. Aggiorna l’istanza per gestire MinIO e Garage da qui.</p>
    {:else}
        <p class="si-muted" role="status">{blockedReason || "Servizio di aggiornamento non raggiungibile."}</p>
    {/if}

    {#if shownStorage}
        {@const tone = historyTone(shownStorage)}
        <div class="storage-operation" role="status">
            <h3 class="si-subtitle">{activeStorage ? 'Cambio archivio in corso' : 'Ultimo cambio archivio'}</h3>
            <p>
                <span class="si-pill {tone}">{stageLabel(shownStorage)}</span>
                <span>Verso {operationStorageName(shownStorage.target)}</span>
            </p>
            {#if shownStorage.error && ['failed', 'recovery_required'].includes(shownStorage.stage)}<p class="text-danger mb-0">{shownStorage.error}</p>{/if}
            {#if shownStorage.recovery}<p class="si-reason mb-0">{shownStorage.recovery}</p>{/if}
        </div>
    {/if}
</section>

<InstanceDialog open={!!dialog} title={dialog ? `Passare a ${storageName(dialog.target)}?` : ''} locked={busy} on:close={closeDialog}>
    <p>La copia inizia mentre l’app è disponibile. Per la verifica finale il servizio sospende temporaneamente l’app.</p>
    <p class="si-small">Verifica di avere spazio per una seconda copia di tutti i documenti e metti in pausa i programmi esterni che scrivono nell’archivio.</p>
    {#if unresolved}
        <p class="storage-warning-text" role="alert">Stai riprovando la stessa richiesta. Non verrà creato un secondo cambio.</p>
    {/if}
    <form id="instance-storage-form" on:submit|preventDefault={submit}>
        <label class="si-field" for="instance-storage-password">Conferma la tua password
            <input id="instance-storage-password" class="form-control" type="password" autocomplete="current-password" bind:value={password} disabled={busy} />
        </label>
        {#if error}<p class="text-danger mt-2 mb-0" role="alert">{error}</p>{/if}
    </form>
    <svelte:fragment slot="footer">
        <button type="button" class="btn btn-light" disabled={busy} on:click={closeDialog}>Annulla</button>
        <button type="submit" form="instance-storage-form" class="btn btn-primary si-btn" disabled={!password || busy || !unresolved && (disabled || !!blockedReason)}>
            {busy ? 'Verifica…' : unresolved ? 'Riprova verifica' : 'Avvia cambio'}
        </button>
    </svelte:fragment>
</InstanceDialog>

<style>
    .storage-warning { background: var(--si-warning-bg); }
    .storage-warning p { margin: .25rem 0 .75rem; }
    .storage-warning-text { padding: .75rem 1rem; border-radius: .5rem; background: var(--si-warning-bg); }
    .storage-operation { margin-top: 1.5rem; padding-top: 1.5rem; border-top: 1px solid var(--border-color); }
    .storage-operation h3 { margin-bottom: .75rem; }
    .storage-operation p { display: flex; flex-wrap: wrap; align-items: center; gap: .5rem .75rem; margin-bottom: .5rem; }
</style>
