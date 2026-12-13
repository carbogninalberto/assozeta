<script>
    import {createEventDispatcher, onMount} from 'svelte';
    import BasicModal from 'components/modals/BasicModal.svelte';
    import {replaceUID} from 'utils/ApiMiddleware';
    import {canPerformAction} from 'utils/Permissions';
    import {messageChannels, messageTemplateRequest} from '../../messageTemplates';
    import {parameterError, resolveTemplate, translatedBody, translationKey, variableNames} from '../../messageTemplateTools';

    export let associateId;
    export let initialTemplate = null;

    const dispatch = createEventDispatcher();
    const endpoints = __bakney.env.API.COMMUNICATIONS.OUTGOING;
    const recipientURL = replaceUID(endpoints.RECIPIENT, associateId);
    let show = true;
    let options;
    let channel = initialTemplate?.channel || 'email';
    let locale = initialTemplate?.locale || 'it';
    let templateId = initialTemplate?.id || '';
    let date = '';
    let time = '';
    let link = '';
    let preview = null;
    let subject = '';
    let body = '';
    let busy = false;
    let error = '';
    let pendingAction = null;
    let catalog;
    let loadingCatalog = false;
    let parameters = [];
    let mode = 'direct';
    let inaccessible = false;
    const statuses = {
        queued: 'Messaggio in coda. La consegna non è ancora confermata.',
        sent: 'Messaggio accettato da WhatsApp. In attesa della conferma di consegna.',
        delivered: 'Messaggio consegnato.',
        read: 'Messaggio letto.',
        failed: 'Invio non riuscito. Verifica le impostazioni del mittente e il numero del destinatario.',
        unknown: 'Esito incerto. Verifica la consegna prima di ripetere l’invio.',
    };

    $: templates = options?.templates.filter(template => template.channel === channel) || [];
    $: locales = [...new Set(['it', ...templates.map(template => template.locale)])];
    $: selected = resolveTemplate(templates, locale, templateId);
    $: variables = variableNames((selected?.body || '') + (selected?.subject || ''));
    $: if (channel === 'whatsapp' && options && !catalog && !loadingCatalog) loadCatalog();
    $: approved = catalog?.templates.find(item => translationKey(item) === selected?.whatsapp_template);
    $: direct = channel === 'whatsapp' && !!approved && mode === 'direct';
    $: canEdit = preview?.status === 'preview' && !pendingAction;
    $: finalBody = preview?.whatsapp ? translatedBody(preview.whatsapp.body, parameters) : body;
    $: invalidParameter = preview?.whatsapp ? parameterError(finalBody, parameters) : '';

    async function loadCatalog() {
        loadingCatalog = true;
        try {
            catalog = (await messageTemplateRequest(recipientURL + '?whatsapp=1')).whatsapp;
        } catch (failure) {
            catalog = {templates: [], reason: failure.message};
        } finally {
            loadingCatalog = false;
        }
    }

    async function load() {
        busy = true;
        error = '';
        try {
            options = (await messageTemplateRequest(recipientURL)).data;
        } catch (failure) {
            error = failure.message;
        } finally {
            busy = false;
        }
    }

    async function renderPreview() {
        if (busy || !selected || (channel === 'whatsapp' && loadingCatalog)) return;
        busy = true;
        error = '';
        try {
            preview = (await messageTemplateRequest(recipientURL, 'POST', {
                channel, locale, template_id: templateId,
                ...(direct ? {whatsapp_template: selected.whatsapp_template} : {}),
                date: variables.includes('date') ? date : '',
                time: variables.includes('time') ? time : '',
                link: variables.includes('link') ? link : '',
            })).data;
            subject = preview.subject;
            body = preview.body;
            parameters = [...(preview.whatsapp?.parameters || [])];
        } catch (failure) {
            error = failure.message;
        } finally {
            busy = false;
        }
    }

    async function finish(action) {
        if (busy) return;
        if (action === 'discard' && !pendingAction && (finalBody !== preview.body || subject !== preview.subject)
                && !confirm('Vuoi scartare l’anteprima e le modifiche a questo messaggio?')) return;
        busy = true;
        error = '';
        pendingAction = action;
        try {
            const fields = action === 'discard' && invalidParameter ? {} : {subject, body: finalBody};
            preview = (await messageTemplateRequest(replaceUID(endpoints.PREVIEW, preview.id), 'POST', {
                action, ...fields, ...(preview.whatsapp && action === 'send' ? {parameters} : {}),
            })).data;
            if (preview.status !== 'sending') pendingAction = null;
        } catch (failure) {
            error = failure.message;
            if (failure.status === 409 && preview.status === 'preview') error += ' Scarta l’anteprima e verifica di nuovo i dati.';
            if ([403, 404].includes(failure.status)) inaccessible = true;
            // A network failure leaves the outcome unknown. Repeat the same action and text.
            if (failure.status && failure.status < 500) pendingAction = null;
        } finally {
            busy = false;
        }
    }

    onMount(load);
</script>

<BasicModal
    bind:show
    title={preview ? 'Anteprima del messaggio' : 'Nuovo messaggio da modello'}
    showTitle
    modalSize="lg"
    scrollable
    hideOnClickOutside={false}
    closeDisabled={busy || (!inaccessible && preview?.status === 'preview' && !pendingAction)}
    showCancelButton={false}
    showActionButton={false}
    on:close={() => dispatch('close')}>
    <div aria-busy={busy}>
        {#if error}<div class="alert alert-danger" role="alert">{error}</div>{/if}
        {#if inaccessible}
            <p>Anteprima non più disponibile. Verifica di poter ancora accedere al destinatario.</p>
        {:else if preview}
            <dl class="mb-4">
                <dt>Destinatario</dt>
                <dd class="recipient mb-0">{options.recipient_name} · {preview.recipient}</dd>
            </dl>
            <fieldset disabled={busy || !canEdit}>
                {#if preview.channel === 'email'}
                    <div class="form-group">
                        <label for="outgoing-subject">Oggetto</label>
                        <input id="outgoing-subject" class="form-control form-control-solid" maxlength="100" bind:value={subject} />
                    </div>
                {/if}
                {#if preview.whatsapp}
                    <p class="mb-3"><strong>WhatsApp Business</strong> · {preview.whatsapp.name} · {preview.whatsapp.language}</p>
                    {#if parameters.length}
                        <p class="text-muted">Modifica i valori che completano il testo approvato. Le modifiche valgono solo per questo invio.</p>
                    {:else}
                        <p class="text-muted">Il testo approvato è fisso.</p>
                    {/if}
                    {#each parameters as value, index}
                        <div class="form-group mb-3">
                            <label for={'outgoing-parameter-' + index}>Parametro {index + 1}</label>
                            <input id={'outgoing-parameter-' + index} class="form-control form-control-solid" maxlength="1024" bind:value={parameters[index]} />
                        </div>
                    {/each}
                    <div class="border rounded p-4 my-4">
                        <h4 class="font-size-h6">Testo del messaggio</h4>
                        <p class="recipient final-copy mb-0" aria-live="polite">{finalBody}</p>
                    </div>
                    {#if invalidParameter}<p class="text-danger" role="alert">{invalidParameter}</p>{/if}
                {:else}
                    <div class="form-group">
                        <label for="outgoing-body">Testo del messaggio</label>
                        <textarea id="outgoing-body" class="form-control form-control-solid" rows="6" maxlength="10000" bind:value={body}></textarea>
                    </div>
                {/if}
            </fieldset>
            {#if preview.warning}
                <div class="alert alert-warning mb-0" role="status">{preview.warning}</div>
            {:else if preview.whatsapp && statuses[preview.status]}
                <div class="alert alert-info mb-0" role="status">{statuses[preview.status]}</div>
            {:else if preview.status === 'submitted'}
                <div class="alert alert-success mb-0" role="status">Messaggio affidato al servizio di invio.</div>
            {:else if preview.status === 'sending'}
                <div class="alert alert-warning mb-0" role="status">L’invio è in attesa di conferma.</div>
            {:else if !preview.can_send}
                <div class="alert alert-warning mb-0" role="status">
                    {preview.can_open_whatsapp ? 'Completa l’invio manualmente in WhatsApp.' : 'Invio automatico non disponibile per questo canale.'}
                </div>
            {/if}
        {:else if busy && !options}
            <p role="status">Caricamento dei modelli…</p>
        {:else if options}
            <p class="mb-4"><strong>Destinatario</strong> {options.recipient_name}</p>
            {#if canPerformAction('association.communication.settings.read')}
                <a class="d-inline-block mb-4" href="/#/communication/configuration?page=templates">Gestisci i modelli di messaggio</a>
            {/if}
            <form id="outgoing-template-form" on:submit|preventDefault={renderPreview}>
                <fieldset disabled={busy}>
                    <div class="row">
                        <div class="col-sm-6 form-group">
                            <label for="outgoing-channel">Canale</label>
                            <select id="outgoing-channel" class="form-control form-control-solid" bind:value={channel}
                                on:change={() => { templateId = ''; locale = 'it'; mode = 'direct'; }}>
                                {#each Object.entries(messageChannels) as [key, label]}
                                    <option value={key}>{label}</option>
                                {/each}
                            </select>
                        </div>
                        <div class="col-sm-6 form-group">
                            <label for="outgoing-locale">Lingua del messaggio</label>
                            <select id="outgoing-locale" class="form-control form-control-solid" bind:value={locale} on:change={() => templateId = ''}>
                                {#each locales as code}
                                    <option value={code}>{code}</option>
                                {/each}
                            </select>
                        </div>
                    </div>
                    <div class="form-group">
                        <label for="outgoing-template">Modello</label>
                        <select id="outgoing-template" class="form-control form-control-solid" bind:value={templateId}>
                            <option value="">Usa il predefinito</option>
                            {#each templates as template (template.id)}
                                <option value={template.id}>{template.name} · {template.locale}</option>
                            {/each}
                        </select>
                        {#if selected}<div class="form-text text-muted">Modello selezionato · {selected.name} · {selected.locale}
                            {#if !templateId && selected.locale !== locale} (lingua di riserva){/if}</div>
                        {:else}<div class="form-text text-muted">Scegli un modello attivo per continuare.</div>{/if}
                    </div>
                    {#if channel === 'whatsapp'}
                        {#if options.latest_whatsapp}
                            <div class="alert alert-light border mb-4" role="status">
                                <strong>Il tuo ultimo invio WhatsApp Business</strong>
                                <p class="recipient final-copy mb-1">{options.latest_whatsapp.body}</p>
                                {statuses[options.latest_whatsapp.status]}
                                <button type="button" class="btn btn-link btn-sm" on:click={load}>Verifica esito</button>
                            </div>
                        {/if}
                        {#if loadingCatalog}
                            <p role="status">Verifica dei modelli WhatsApp Business…</p>
                        {:else if approved}
                            <div class="form-group">
                                <label for="outgoing-mode">Modalità di invio</label>
                                <select id="outgoing-mode" class="form-control" bind:value={mode}>
                                    <option value="direct">WhatsApp Business · {approved.name} · {approved.language}</option>
                                    <option value="manual">Apri manualmente in WhatsApp</option>
                                </select>
                            </div>
                        {:else}
                            <p class="text-muted">{catalog?.reason || (selected?.whatsapp_template
                                ? 'Traduzione non disponibile. Puoi aprire il testo manualmente in WhatsApp.'
                                : 'Apertura manuale. Per l’invio diretto collega una traduzione approvata da Meta nelle impostazioni del modello.')}
                                <button type="button" class="btn btn-link btn-sm" on:click={loadCatalog}>Aggiorna elenco</button>
                            </p>
                        {/if}
                    {:else if channel === 'sms'}
                        <p class="text-muted">Puoi copiare il testo dall’anteprima. L’invio SMS non è disponibile.</p>
                    {:else}
                        <p class="text-muted">L’invio email richiede una conferma nell’anteprima.</p>
                    {/if}
                    {#if variables.includes('date')}
                        <div class="form-group">
                            <label for="outgoing-date">Data</label>
                            <input id="outgoing-date" class="form-control form-control-solid" type="date" bind:value={date} required />
                        </div>
                    {/if}
                    {#if variables.includes('time')}
                        <div class="form-group">
                            <label for="outgoing-time">Ora</label>
                            <input id="outgoing-time" class="form-control form-control-solid" type="time" bind:value={time} required />
                        </div>
                    {/if}
                    {#if variables.includes('link')}
                        <div class="form-group mb-0">
                            <label for="outgoing-link">Link</label>
                            <input id="outgoing-link" class="form-control form-control-solid" type="url" bind:value={link} maxlength="2048" required />
                        </div>
                    {/if}
                </fieldset>
            </form>
        {/if}
    </div>
    <div slot="footer" class="d-flex flex-wrap justify-content-end">
        {#if inaccessible}
            <button type="button" class="btn btn-light-primary font-weight-bold" on:click={() => dispatch('close')}>Fine</button>
        {:else if !preview && options}
            <button type="submit" form="outgoing-template-form" class="btn btn-primary font-weight-bold" disabled={busy || !selected || (channel === 'whatsapp' && loadingCatalog)}>Mostra anteprima</button>
        {:else if !preview && error}
            <button type="button" class="btn btn-light-primary font-weight-bold" disabled={busy} on:click={load}>Riprova</button>
        {:else if pendingAction}
            <button type="button" class="btn btn-primary font-weight-bold" disabled={busy} on:click={() => finish(pendingAction)}>Verifica esito</button>
        {:else if canEdit}
            <button type="button" class="btn btn-light-danger font-weight-bold mr-2" disabled={busy}
                on:click={() => finish('discard')}>Scarta anteprima</button>
            {#if preview.can_send}
                <button type="button" class="btn btn-primary font-weight-bold" disabled={busy || !finalBody.trim() || !!invalidParameter || (preview.channel === 'email' && !subject.trim())}
                    on:click={() => finish('send')}>Invia ora</button>
            {:else if preview.can_open_whatsapp}
                <button type="button" class="btn btn-primary font-weight-bold" disabled={busy || !body.trim()}
                    on:click={() => finish('open_whatsapp')}>Prepara WhatsApp</button>
            {/if}
        {:else if preview}
            <button type="button" class="btn btn-light-primary font-weight-bold mr-2" on:click={() => dispatch('close')}>Fine</button>
            {#if preview.whatsapp && ['queued', 'sent', 'delivered', 'unknown'].includes(preview.status)}
                <button type="button" class="btn btn-primary font-weight-bold" disabled={busy} on:click={() => finish('send')}>Verifica esito</button>
            {/if}
            {#if preview.whatsapp_url}
                <a class="btn btn-primary font-weight-bold" href={preview.whatsapp_url} target="_blank" rel="noopener noreferrer">Apri in WhatsApp</a>
            {/if}
        {/if}
    </div>
</BasicModal>

<style>
    .final-copy {
        white-space: pre-wrap;
    }
    .recipient {
        overflow-wrap: anywhere;
    }
</style>
