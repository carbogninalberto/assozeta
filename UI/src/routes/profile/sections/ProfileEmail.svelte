<script>
    import {onMount, tick} from 'svelte';
    import {toast} from 'svelte-sonner';
    import {userData} from 'store/stores.js';
    import {apiFetch} from 'utils/ApiMiddleware.js';
    import {readImpersonation} from 'utils/impersonation.js';
    import InstanceDialog from './InstanceDialog.svelte';

    userData.useLocalStorage();
    const impersonating = !!readImpersonation();
    const api = __bakney.env.API;
    let state;
    let open = false;
    let busy = false;
    let resend = false;
    let email = '';
    let password = '';
    let otp = '';
    let code = '';
    let error = '';
    let info = '';
    let time = Date.now();
    let form;
    let warning = '';

    $: expired = state?.expired || (state?.expires_at && state.expires_at * 1000 <= time);
    $: pending = !expired && state?.pending_email;
    $: countdown = Math.max(0, Math.ceil(((state?.can_resend_at || 0) * 1000 - time) / 1000));
    $: action = pending ? (resend ? 'resend' : 'confirm') : 'request';

    function clearSecrets() {
        password = otp = code = '';
    }

    function close() {
        open = resend = false;
        clearSecrets();
        email = error = info = '';
    }

    async function focusFirst() {
        await tick();
        form?.querySelector('input:not([readonly])')?.focus();
    }

    async function request(data = null) {
        if (busy || impersonating) return;
        busy = true;
        error = info = '';
        try {
            const result = await apiFetch(api.PROFILE.EMAIL, {
                skipForbidden: true,
                ...(data ? {method: 'POST', body: JSON.stringify(data)} : {method: 'GET'}),
            });
            const answer = result.response;
            if (typeof answer?.email === 'string') {
                state = answer;
                time = Date.now();
                if ($userData.email !== answer.email) userData.set({...$userData, email: answer.email});
            }
            if (result.error) {
                error = answer?.detail || 'Operazione non riuscita. Riprova.';
                return;
            }
            resend = false;
            if (data?.action === 'confirm') {
                close();
                warning = answer.notice_sent === false
                    ? 'Email aggiornata. Non è stato possibile avvisare il vecchio indirizzo.'
                    : '';
                toast.success('Email aggiornata. Usa il nuovo indirizzo al prossimo accesso.');
            } else if (data?.action === 'cancel') {
                close();
                toast.success('Richiesta di cambio email annullata.');
            } else if (data) {
                info = 'Codice inviato. Controlla anche la cartella spam.';
            }
        } catch {
            error = 'Impossibile verificare l’esito. Controlla la connessione e aggiorna lo stato.';
        } finally {
            busy = false;
            clearSecrets();
            if (open) await focusFirst();
        }
    }

    async function show() {
        open = true;
        resend = false;
        await request();
    }

    async function setupPassword() {
        busy = true;
        info = error = '';
        try {
            const result = await apiFetch(api.OAUTH2.RESET, {
                method: 'POST', body: JSON.stringify({email: state.email}),
            });
            if (result.error) throw new Error();
            info = 'Controlla la posta al tuo indirizzo attuale. Dopo aver impostato la password, riapri questa finestra.';
        } catch {
            error = 'Impossibile inviare il link. Riprova più tardi.';
        } finally {
            busy = false;
        }
    }

    function submit() {
        if (action === 'confirm') return request({action, code});
        return request({
            action, current_password: password,
            ...(action === 'request' ? {email: email.trim()} : {}),
            ...(state.two_fa ? {otp} : {}),
        });
    }

    onMount(() => {
        if (impersonating) return;
        request();
        const timer = setInterval(() => {
            if (state?.pending_email || open) time = Date.now();
        }, 1000);
        return () => clearInterval(timer);
    });
</script>

<div class="account-email">
    <span class="address" id="bkn_account_email">{state?.email || $userData.email || 'Nessun indirizzo'}</span>
    {#if !impersonating}
        <button type="button" class="btn btn-sm btn-light-primary font-weight-bold" disabled={busy} on:click={show}>
            Cambia email
        </button>
    {/if}
</div>
{#if impersonating}
    <p class="form-text text-muted">Esci dall’impersonificazione per modificare la tua email.</p>
{:else if pending}
    <p class="form-text text-muted address">In attesa di verifica per {pending}.</p>
{:else if warning}
    <p class="form-text text-warning" role="status">{warning}</p>
{:else if error && !open}
    <p class="form-text text-danger" role="alert">{error}</p>
{/if}

<InstanceDialog title="Cambia email" bind:open locked={busy} on:close={close}>
    {#if error}
        <div class="alert alert-danger" role="alert">
            {error}
            <button type="button" class="btn btn-link p-0 ml-2" disabled={busy} on:click={() => request()}>Aggiorna stato</button>
        </div>
    {/if}
    {#if info}<div class="alert alert-info" role="status">{info}</div>{/if}
    {#if !state}
        {#if busy}<p role="status">Caricamento…</p>{/if}
    {:else if !state.has_password}
        <p>Se accedi con Google o Apple, imposta prima una password. Potrai così accedere con il nuovo indirizzo anche se il profilo esterno usa ancora quello attuale.</p>
        <p>Riceverai il link su <strong>{state.email}</strong>.</p>
        <button class="btn btn-primary" type="button" disabled={busy || !!info} on:click={setupPassword}>Invia il link per impostare la password</button>
    {:else}
        <form bind:this={form} on:submit|preventDefault={submit} aria-busy={busy}>
            <fieldset disabled={busy}>
                {#if pending}
                    <p>Abbiamo inviato un codice a <strong>{pending}</strong>. Il codice scade alle
                        {new Date(state.expires_at * 1000).toLocaleTimeString('it-IT', {hour:'2-digit', minute:'2-digit'})}.</p>
                    <p>Fino alla conferma puoi continuare ad accedere con <strong>{state.email}</strong>.</p>
                {:else}
                    {#if expired}<p class="text-warning" role="status">Il codice è scaduto. Richiedine uno nuovo.</p>{/if}
                    <p>Usi <strong>{state.email}</strong> per accedere e recuperare la password. Il tuo indirizzo cambierà solo dopo la verifica.</p>
                    <p class="text-muted">Se accedi con Google o Apple, dopo la modifica usa il nuovo indirizzo e la password. Il nome utente resta invariato.</p>
                    <div class="form-group">
                        <label for="profile-new-email">Nuovo indirizzo email</label>
                        <input id="profile-new-email" class="form-control" type="email" required autocomplete="email"
                            maxlength="254" bind:value={email} />
                    </div>
                {/if}
                {#if action === 'confirm'}
                    <div class="form-group">
                        <label for="profile-email-code">Codice di verifica</label>
                        <input id="profile-email-code" class="form-control" inputmode="numeric" pattern={'[0-9]{8}'}
                            maxlength="8" autocomplete="one-time-code" placeholder="8 cifre" required bind:value={code} />
                    </div>
                {:else}
                    {#if pending}<p>Conferma la tua identità per ricevere un nuovo codice. Il precedente sarà annullato.</p>{/if}
                    <div class="form-group">
                        <label for="profile-email-password">Password attuale</label>
                        <input id="profile-email-password" class="form-control" type="password" maxlength="1024"
                            required autocomplete="current-password" bind:value={password} />
                    </div>
                    {#if state.two_fa}
                        <div class="form-group">
                            <label for="profile-email-otp">Codice di autenticazione</label>
                            <input id="profile-email-otp" class="form-control" inputmode="numeric" pattern={'[0-9]{6}'}
                                maxlength="6" required autocomplete="one-time-code" placeholder="6 cifre" bind:value={otp} />
                        </div>
                    {/if}
                {/if}
                <div class="actions">
                    <button class="btn btn-primary font-weight-bold" type="submit" disabled={action !== 'confirm' && countdown > 0}>
                        {busy ? 'Attendi…' : action === 'confirm' ? 'Conferma email' : 'Invia codice'}
                    </button>
                    {#if pending}
                        <button class="btn btn-light-primary" type="button" disabled={!resend && countdown > 0}
                            on:click={() => {resend = !resend; error = info = ''; clearSecrets(); focusFirst();}}>
                            {resend ? 'Torna alla conferma' : 'Reinvia codice'}
                        </button>
                        <button class="btn btn-link text-danger" type="button" on:click={() => request({action:'cancel'})}>Annulla richiesta</button>
                    {:else}
                        <button class="btn btn-light" type="button" on:click={close}>Annulla</button>
                    {/if}
                </div>
                {#if countdown > 0}<p class="form-text text-muted">Puoi richiedere un altro codice tra {countdown} s.</p>{/if}
            </fieldset>
        </form>
    {/if}
</InstanceDialog>

<style>
    .account-email, .actions { display: flex; align-items: center; flex-wrap: wrap; gap: .65rem; }
    .address { overflow-wrap: anywhere; min-width: 0; }
    label { font-weight: 600; }
    fieldset { min-width: 0; }
    @media (max-width: 420px) { .actions .btn { flex: 1 1 100%; } }
</style>
