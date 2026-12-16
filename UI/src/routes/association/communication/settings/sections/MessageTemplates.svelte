<script>
    import {onMount, tick} from 'svelte';
    import {FileText, Plus} from 'phosphor-svelte';
    import swal from 'sweetalert2';
    import {toast} from 'svelte-sonner';
    import {apiFetch, replaceUID} from 'utils/ApiMiddleware';
    import {canPerformAction} from 'utils/Permissions';
    import {getApiHost, isSelfHostedMode} from 'store/instanceStore.js';
    import {readImpersonation} from 'utils/impersonation.js';
    import {messageChannels, messageTemplateRequest} from '../../messageTemplates';
    import {mapVariables, translationKey, variableNames, variables as variableLabels} from '../../messageTemplateTools';
    import TemplateRecipient from '../../messages/modals/TemplateRecipient.svelte';

    const endpoints = __bakney.env.API.COMMUNICATIONS.SETTINGS.MESSAGE_TEMPLATES;
    const canEdit = canPerformAction('association.communication.settings.update');
    const canSend = canPerformAction('association.communication.messages.create') && canPerformAction('association.personas.read');
    let rows = [];
    let variables = [];
    let loading = true;
    let busy = false;
    let error = '';
    let draft = null;
    let sample = null;
    let sampleInput = '';
    let activeTemplate;
    let canConfigure = false;
    let catalog;
    let loadingCatalog = false;
    let baseline = '';
    let inputField = 'body';
    let fieldError = '';
    let bodyInput;
    let subjectInput;
    let manualBody = '';
    const discardQuestion = 'Vuoi scartare le modifiche al modello?';

    $: if (draft && JSON.stringify(draft) !== sampleInput) sample = null;
    $: dirty = !!draft && JSON.stringify(draft) !== baseline;
    $: if (draft?.channel === 'whatsapp' && !loadingCatalog && !catalog) loadCatalog();
    $: approved = catalog?.templates.find(item => translationKey(item) === draft?.whatsapp_template);
    $: fixed = !!approved && approved.parameter_count !== 1;
    $: mapped = variableNames(draft?.body || '');
    $: previousDefault = draft?.is_default && rows.find(row => row.is_default && row.id !== draft.id &&
        row.channel === draft.channel && row.locale === draft.locale.trim().toLowerCase());

    async function checkAccess() {
        if (!isSelfHostedMode() || readImpersonation()) return;
        const result = await apiFetch(getApiHost() + '/instance/access', {method: 'GET', skipForbidden: true});
        canConfigure = !result.error && (result.response?.is_owner || result.response?.is_administrator);
    }

    async function loadCatalog() {
        loadingCatalog = true;
        try {
            catalog = (await messageTemplateRequest(endpoints.LIST + '?whatsapp=1')).whatsapp;
        } catch (failure) {
            catalog = {templates: [], reason: failure.message};
        } finally {
            loadingCatalog = false;
        }
    }

    function selectTranslation(key) {
        const next = catalog?.templates.find(item => translationKey(item) === key);
        if (!fixed) manualBody = draft.body;
        draft.whatsapp_template = key;
        if (!next || next.parameter_count === 1) {
            if (fixed) draft.body = manualBody || draft.body;
            return;
        }
        const names = variableNames(manualBody);
        draft.body = mapVariables(next.body, Array.from({length: next.parameter_count}, (_, i) =>
            names[i] || variables[i % variables.length]));
    }

    function changeChannel(channel) {
        if (channel !== 'email') draft.subject = '';
        if (channel !== 'whatsapp') selectTranslation('');
        inputField = 'body';
    }

    function mapPosition(index, variable) {
        const names = [...mapped];
        names[index] = variable;
        draft.body = mapVariables(approved.body, names);
    }

    async function insertVariable(name) {
        const field = inputField === 'subject' && subjectInput ? 'subject' : 'body';
        const input = field === 'body' ? bodyInput : subjectInput;
        const token = '{{' + name + '}}';
        const start = input.selectionStart;
        const next = input.value.slice(0, start) + token + input.value.slice(input.selectionEnd);
        if (next.length > input.maxLength) {
            error = 'Lo spazio disponibile non basta per inserire la variabile.';
            return;
        }
        draft[field] = next;
        await tick();
        input.focus();
        input.setSelectionRange(start + token.length, start + token.length);
    }

    function cancel() {
        if (dirty && !confirm(discardQuestion)) return;
        draft = null;
        error = '';
    }

    function guardNavigation(event) {
        if (!dirty) return;
        if (event.type === 'beforeunload') {
            event.preventDefault();
            event.returnValue = '';
        } else if (event.target.closest?.('a[href]') && !confirm(discardQuestion)) {
            event.preventDefault();
            event.stopImmediatePropagation();
        }
    }

    async function load() {
        loading = true;
        error = '';
        try {
            const result = await messageTemplateRequest(endpoints.LIST);
            rows = result.data;
            variables = result.variables;
        } catch (failure) {
            error = failure.message;
        } finally {
            loading = false;
        }
    }

    function edit(row) {
        draft = row ? {whatsapp_template: '', ...row} : {
            name: '', channel: 'email', locale: 'it', subject: '', body: '', enabled: true, is_default: false,
            whatsapp_template: '',
        };
        baseline = JSON.stringify(draft);
        inputField = 'body';
        manualBody = draft.body;
        fieldError = '';
        catalog = null;
        error = '';
        sample = null;
    }

    async function submit(showSample) {
        if (busy) return;
        busy = true;
        error = '';
        fieldError = '';
        try {
            if (showSample) {
                const result = await messageTemplateRequest(endpoints.SAMPLE, 'POST', draft);
                sampleInput = JSON.stringify(draft);
                sample = result.data;
                return;
            }
            const target = draft.id ? replaceUID(endpoints.DETAIL, draft.id) : endpoints.LIST;
            const fields = {...draft};
            const saved = rows.find(row => row.id === draft.id);
            // Renaming or disabling an existing template must also work offline.
            if (saved && saved.whatsapp_template === fields.whatsapp_template && saved.body === fields.body) {
                delete fields.whatsapp_template;
            }
            await messageTemplateRequest(target, draft.id ? 'PATCH' : 'POST', fields);
            draft = null;
            toast.success('Modello salvato.');
            await load();
        } catch (failure) {
            error = failure.message;
            fieldError = failure.field;
        } finally {
            busy = false;
        }
    }

    async function remove() {
        busy = true;
        error = '';
        try {
            const result = await swal.fire({
                text: 'Vuoi archiviare questo modello? Non sarà più disponibile per i nuovi messaggi.',
                icon: 'warning',
                showCancelButton: true,
                confirmButtonText: 'Elimina',
                cancelButtonText: 'Annulla',
            });
            if (!result.isConfirmed) return;
            await messageTemplateRequest(replaceUID(endpoints.DETAIL, draft.id), 'DELETE');
            draft = null;
            toast.success('Modello eliminato.');
            await load();
        } catch (failure) {
            error = failure.message;
        } finally {
            busy = false;
        }
    }

    onMount(() => {
        load();
        checkAccess().catch(() => { canConfigure = false; });
        window.addEventListener('beforeunload', guardNavigation);
        document.addEventListener('click', guardNavigation, true);
        return () => {
            window.removeEventListener('beforeunload', guardNavigation);
            document.removeEventListener('click', guardNavigation, true);
        };
    });
</script>

<section class="card card-custom gutter-b" aria-labelledby="message-templates-title">
    <div class="card-header flex-wrap">
        <div class="card-title">
            <FileText size={24} weight="duotone" class="mr-3 text-primary" />
            <h2 id="message-templates-title" class="card-label">Modelli di messaggio</h2>
        </div>
        {#if canEdit && !draft}
            <div class="card-toolbar">
                <button type="button" class="btn btn-primary font-weight-bold" disabled={loading} on:click={() => edit()}>
                    <Plus size={17} class="mr-1" /> Nuovo modello
                </button>
            </div>
        {/if}
    </div>
    <div class="card-body">
        {#if !draft}
            <p>Questi modelli sono disponibili in <strong>Invia messaggio</strong> nella scheda della persona.
                {#if canSend}Scegli <strong>Usa</strong> per preparare qui un’anteprima per un destinatario.{/if}
            </p>
            <p class="text-muted mb-5">
                I modelli locali funzionano anche senza WhatsApp Business. Per l’invio diretto collega una traduzione approvata da Meta.
                {#if canConfigure}
                    <a href="/#/profile?page=self-instance&tab=integrations">Configura WhatsApp Business</a>
                {:else}
                    Il mittente viene gestito dall’amministratore dell’istanza.
                {/if}
            </p>
        {/if}
        {#if error}<div class="alert alert-danger" role="alert">{error}</div>{/if}
        {#if loading}
            <p role="status">Caricamento dei modelli…</p>
        {:else if draft}
            <h3 class="font-size-h5 mb-5">{draft.id ? 'Modifica modello' : 'Nuovo modello'}</h3>
            <form on:submit|preventDefault={event => submit(event.submitter?.value === 'sample')}>
                <fieldset disabled={busy}>
                    <div class="form-group">
                        <label for="message-template-name">Nome modello</label>
                        <input id="message-template-name" class="form-control form-control-solid" bind:value={draft.name} maxlength="100" aria-invalid={fieldError === 'name'} required />
                    </div>
                    <div class="row">
                        <div class="col-sm-6 form-group">
                            <label for="message-template-channel">Canale</label>
                            <select id="message-template-channel" class="form-control form-control-solid" bind:value={draft.channel}
                                on:change={event => changeChannel(event.currentTarget.value)}>
                                {#each Object.entries(messageChannels) as [key, label]}
                                    <option value={key}>{label}</option>
                                {/each}
                            </select>
                        </div>
                        <div class="col-sm-6 form-group">
                            <label for="message-template-locale">Lingua del modello</label>
                            <input id="message-template-locale" class="form-control form-control-solid" bind:value={draft.locale}
                                maxlength="35" placeholder="it, en, en-gb" aria-invalid={fieldError === 'locale'} required />
                            <small class="form-text text-muted">Usa un codice lingua, ad esempio it o en-gb.</small>
                        </div>
                    </div>
                    {#if draft.channel === 'email'}
                        <p>Invio tramite il servizio email dell’associazione.</p>
                        <div class="form-group">
                            <label for="message-template-subject">Oggetto</label>
                            <input id="message-template-subject" class="form-control form-control-solid" bind:value={draft.subject} maxlength="100"
                                bind:this={subjectInput} on:focus={() => inputField = 'subject'} aria-invalid={fieldError === 'subject'} required />
                        </div>
                    {:else if draft.channel === 'sms'}
                        <p class="alert alert-light-warning">Puoi salvare e copiare il testo. L’invio tramite SMS non è disponibile.</p>
                    {:else}
                        <div class="provider-options mb-5">
                            <div class="d-flex align-items-center justify-content-between flex-wrap mb-2">
                                <label for="meta-template" class="mb-0 font-weight-bold">Traduzione approvata da Meta</label>
                                <button type="button" class="btn btn-link btn-sm" disabled={loadingCatalog} on:click={loadCatalog}>
                                    {loadingCatalog ? 'Caricamento…' : 'Aggiorna elenco'}
                                </button>
                            </div>
                            <select id="meta-template" class="form-control" bind:value={draft.whatsapp_template}
                                aria-invalid={fieldError === 'whatsapp_template'} disabled={loadingCatalog}
                                on:change={event => selectTranslation(event.currentTarget.value)}>
                                <option value="">Solo apertura manuale in WhatsApp</option>
                                {#if draft.whatsapp_template && !approved}
                                    <option value={draft.whatsapp_template}>{draft.whatsapp_template} · da verificare</option>
                                {/if}
                                {#each catalog?.templates || [] as item}
                                    <option value={translationKey(item)}>{item.name} · {item.language}</option>
                                {/each}
                            </select>
                            {#if catalog?.reason}
                                <p class="mt-3 mb-0" role="status">{catalog.reason}</p>
                            {:else if draft.whatsapp_template && !approved && !loadingCatalog}
                                <p class="text-danger mt-3 mb-0">Questa traduzione non è più disponibile. Scegline un’altra o passa all’apertura manuale.</p>
                            {/if}
                            {#if approved}
                                <p class="preview-copy my-3">{approved.body}</p>
                                {#if approved.parameter_count === 1}
                                    <p class="text-muted mb-0">Il tuo testo personalizzato sostituirà <code>{'{{1}}'}</code>. Il resto del messaggio rimarrà fisso.</p>
                                {:else if approved.parameter_count > 1}
                                    <p>Abbina una variabile a ogni posizione. Potrai modificare i valori nell’anteprima del destinatario.</p>
                                    <div class="row">
                                        {#each Array(approved.parameter_count) as _, i}
                                            <div class="col-sm-6 mb-2">
                                                <label for={'position-' + i}>Variabile {i + 1}</label>
                                                <select id={'position-' + i} class="form-control" value={mapped[i]}
                                                    on:change={event => mapPosition(i, event.currentTarget.value)}>
                                                    {#each variables as name}
                                                        <option value={name}>{variableLabels[name]?.[0] || name}</option>
                                                    {/each}
                                                </select>
                                            </div>
                                        {/each}
                                    </div>
                                {:else}
                                    <p class="text-muted mb-0">Il modello è interamente fisso. Per scrivere liberamente scegli l’apertura manuale.</p>
                                {/if}
                            {:else}
                                <p class="text-muted mt-2 mb-0">Con l’apertura manuale completi l’invio nell’app WhatsApp.</p>
                            {/if}
                        </div>
                    {/if}
                    <div class="form-group">
                        <label for="message-template-body">Testo del modello</label>
                        <textarea id="message-template-body" class="form-control form-control-solid" rows="5" maxlength="10000"
                            bind:value={draft.body} bind:this={bodyInput} on:focus={() => inputField = 'body'}
                            readonly={fixed} aria-invalid={fieldError === 'body'} aria-describedby={fixed ? undefined : 'message-template-variables'} required></textarea>
                        {#if !fixed}
                            <div class="form-text text-muted mt-3" id="message-template-variables">
                                Inserisci una variabile {inputField === 'subject' ? 'nell’oggetto' : 'nel testo'}
                                <div class="variable-list mt-2">
                                    {#each variables as name}
                                        <button type="button" class="btn btn-sm btn-light-primary text-left"
                                            on:click={() => insertVariable(name)} title={'{{' + name + '}}'}>
                                            <strong>{variableLabels[name]?.[0] || name}</strong>
                                            <small class="d-block">{variableLabels[name]?.[1] || name}</small>
                                        </button>
                                    {/each}
                                </div>
                            </div>
                        {/if}
                    </div>
                    <div class="checkbox-list mb-5">
                        <label class="checkbox">
                            <input type="checkbox" bind:checked={draft.enabled}
                                on:change={event => { if (!event.currentTarget.checked) draft.is_default = false; }} />
                            <span></span> Attivo
                        </label>
                        <label class="checkbox">
                            <input type="checkbox" bind:checked={draft.is_default} disabled={!draft.enabled} />
                            <span></span> Predefinito per questo canale e lingua
                        </label>
                        {#if previousDefault}
                            <small class="form-text text-muted">Sostituirà «{previousDefault.name}» come predefinito.</small>
                        {/if}
                    </div>
                    {#if sample}
                        <div class="border rounded p-4 mb-5" aria-live="polite">
                            <h4 class="font-size-h6">Anteprima di esempio</h4>
                            {#if sample.subject}<p class="font-weight-bold mb-2">{sample.subject}</p>{/if}
                            <p class="preview-copy mb-0">{sample.body}</p>
                        </div>
                    {/if}
                    <div class="d-flex flex-wrap align-items-center justify-content-between">
                        <div class="d-flex flex-wrap">
                            <button type="submit" value="save" class="btn btn-primary font-weight-bold mr-2 mb-2">Salva modello</button>
                            <button type="submit" value="sample" class="btn btn-light-primary font-weight-bold mr-2 mb-2">Mostra esempio</button>
                            <button type="button" class="btn btn-light mb-2" on:click={cancel}>Annulla</button>
                        </div>
                        {#if draft.id}
                            <button type="button" class="btn btn-light-danger font-weight-bold mb-2" on:click={remove}>Elimina modello</button>
                        {/if}
                    </div>
                </fieldset>
            </form>
        {:else if rows.length}
            <div class="table-responsive">
                <table class="table mb-0">
                    <thead><tr><th scope="col">Modello</th><th scope="col">Canale</th><th scope="col">Lingua</th><th scope="col">Stato</th>
                        {#if canEdit || canSend}<th scope="col" class="text-right">Azioni</th>{/if}
                    </tr></thead>
                    <tbody>
                        {#each rows as row (row.id)}
                            <tr>
                                <th scope="row" class="align-middle">{row.name}</th>
                                <td class="align-middle">{messageChannels[row.channel]}
                                    <small class="d-block text-muted">{row.channel === 'whatsapp' ? row.whatsapp_template || 'Manuale' : row.channel === 'sms' ? 'Solo testo' : 'Email diretta'}</small>
                                </td>
                                <td class="align-middle">{row.locale}</td>
                                <td class="align-middle">{row.is_default ? 'Predefinito' : row.enabled ? 'Attivo' : 'Disattivato'}</td>
                                {#if canEdit || canSend}
                                    <td class="align-middle text-right">
                                        {#if canSend && row.enabled}
                                            <button type="button" class="btn btn-sm btn-primary my-1" aria-label={'Usa ' + row.name + ' ' + messageChannels[row.channel]}
                                                on:click={() => activeTemplate = row}>Usa</button>
                                        {/if}
                                        {#if canEdit}
                                            <button type="button" class="btn btn-sm btn-light-primary" aria-label={'Modifica ' + row.name + ' ' + messageChannels[row.channel]}
                                                on:click={() => edit(row)}>Modifica</button>
                                        {/if}
                                    </td>
                                {/if}
                            </tr>
                        {/each}
                    </tbody>
                </table>
            </div>
        {:else}
            <p class="text-muted mb-0">Nessun modello di messaggio.</p>
        {/if}
    </div>
</section>

{#if activeTemplate}
    <TemplateRecipient template={activeTemplate} on:close={() => activeTemplate = null} />
{/if}

<style>
    .provider-options {
        padding: 1rem;
        background: var(--light, #f3f6f9);
        border-radius: .5rem;
    }

    .variable-list {
        display: flex;
        flex-wrap: wrap;
        gap: .5rem;
    }
    .preview-copy {
        white-space: pre-wrap;
        overflow-wrap: anywhere;
    }
</style>
