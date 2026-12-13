<script>
    // Stripe Connect onboarding is not available on self-hosted instances (direct Stripe keys).
    // Old onboarding/return links land on the Stripe settings page instead of a 404.
    import {onMount} from 'svelte';
    import {replace} from 'svelte-spa-router';
    import {role} from 'store/stores.js';

    onMount(() => {
        replace($role === 'association' ? '/profile?page=stripe' : '/');
    });
</script>
