<script>
    import {onMount} from 'svelte';
    import {link} from 'svelte-spa-router';
    import {FirstAidKit} from 'phosphor-svelte';
    import {apiFetch} from 'utils/ApiMiddleware.js';
    import {certificateWarnings} from 'utils/medicalCertificateStatus.js';

    // The athlete's current subscriptions whose medical certificate is missing, expired or expiring.
    let warnings = [];

    function formatDate(value) {
        const [year, month, day] = String(value).split('-');
        return `${day}/${month}/${year}`;
    }

    function message(warning) {
        if (warning.status === 'missing') return 'Certificato medico mancante';
        if (warning.status === 'expired') return `Certificato medico scaduto il ${formatDate(warning.expiration)}`;
        if (warning.days === 0) return `Il certificato medico scade oggi (${formatDate(warning.expiration)})`;
        return `Il certificato medico scade il ${formatDate(warning.expiration)}, tra ${warning.days} ${
            warning.days === 1 ? 'giorno' : 'giorni'
        }`;
    }

    onMount(async () => {
        const res = await apiFetch(__bakney.env.API.SUBSCRIPTION.LIST, {method: 'GET'});
        if (!res.error) warnings = certificateWarnings(Object.values(res.response?.data || {}));
    });
</script>

{#if warnings.length > 0}
    <div class="row mb-6">
        <div class="col-12 px-0">
            {#each warnings as warning (warning.subscription_id)}
                <div
                    role="alert"
                    class="d-flex align-items-center rounded-xl p-4 mb-2 bg-light-{warning.status === 'expiring'
                        ? 'warning'
                        : 'danger'}">
                    <FirstAidKit
                        size={28}
                        weight="duotone"
                        class="mr-3 flex-shrink-0 text-{warning.status === 'expiring' ? 'warning' : 'danger'}" />
                    <div class="d-flex flex-column flex-grow-1">
                        <span class="font-weight-boldest text-dark">{message(warning)}</span>
                        {#if warning.name}
                            <span class="text-dark-75 font-size-sm">{warning.name}</span>
                        {/if}
                    </div>
                    <a href="/subscription/list" use:link class="btn btn-sm btn-light font-weight-bolder ml-3 flex-shrink-0"
                        >{warning.status === 'missing' ? 'Carica' : 'Aggiorna'}</a>
                </div>
            {/each}
        </div>
    </div>
{/if}
