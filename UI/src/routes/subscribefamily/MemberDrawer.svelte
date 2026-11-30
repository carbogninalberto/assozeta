<script>
    import BasicDrawer from 'components/drawer/basic-drawer.svelte';
    import {createEventDispatcher, onMount, tick} from 'svelte';
    import {FloppyDisk} from 'phosphor-svelte';
    import FamilyMemberDetails from './wizard/family/FamilyMemberDetails.svelte';
    import {cloneMember, isMemberDirty, memberSnapshot} from 'utils/familyMemberDraft.js';

    const dispatch = createEventDispatcher();

    export let athlete;
    export let title = '';
    export let wizardData;

    // The form edits a copy: "Salva" hands it back, closing drops it.
    let draft = cloneMember(athlete);
    let snapshot = memberSnapshot(draft);
    let isOpen = true;

    onMount(async () => {
        // Inputs normalise their values on first render: that is not an edit.
        await tick();
        snapshot = memberSnapshot(draft);
    });

    function discard() {
        isOpen = false;
        dispatch('cancel');
    }

    function confirmDiscard() {
        if (!isMemberDirty(snapshot, draft)) return true;
        swal.fire({
            text: 'Hai modifiche non salvate. Vuoi chiudere senza salvarle?',
            icon: 'warning',
            showCancelButton: true,
            confirmButtonText: 'Chiudi senza salvare',
            cancelButtonText: 'Continua a modificare',
            reverseButtons: true,
        }).then(result => {
            if (result.isConfirmed) discard();
        });
        return false;
    }

    function save() {
        isOpen = false;
        dispatch('save', draft);
    }
</script>

<BasicDrawer bind:isOpen {title} beforeClose={confirmDiscard} on:close={() => dispatch('cancel')} width="70vw">
    <svelte:fragment slot="content">
        <FamilyMemberDetails bind:athlete={draft} bind:wizardData />
        <div class="member-drawer-actions d-flex justify-content-end align-items-center border-top px-8 py-4">
            <button
                type="button"
                class="btn btn-light font-weight-bolder mr-3"
                on:click={() => confirmDiscard() && discard()}>
                Annulla
            </button>
            <button type="button" class="btn btn-primary font-weight-bolder d-flex align-items-center" on:click={save}>
                <FloppyDisk size={18} weight="bold" class="mr-2" />
                Salva
            </button>
        </div>
    </svelte:fragment>
</BasicDrawer>

<style>
    .member-drawer-actions {
        position: sticky;
        bottom: 0;
        z-index: 1;
        background-color: var(--bg-surface);
    }
</style>
