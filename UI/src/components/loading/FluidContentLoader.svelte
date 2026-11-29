<script>
    // Full-width skeleton. svelte-content-loader writes width/height into the SVG viewBox,
    // so "100%" there is an invalid viewBox; draw on a fixed canvas and stretch it with CSS.
    import ContentLoader from 'svelte-content-loader';

    export let height = 130;
    export let primaryColor = '#f9f9f9';
    export let secondaryColor = '#ecebeb';

    const CANVAS_WIDTH = 400;
</script>

<div class="fluid-content-loader" style="height: {height}px;">
    {#if $$slots.default}
        <ContentLoader width={CANVAS_WIDTH} {height} preserveAspectRatio="none" {primaryColor} {secondaryColor}>
            <slot />
        </ContentLoader>
    {:else}
        <ContentLoader width={CANVAS_WIDTH} {height} preserveAspectRatio="none" {primaryColor} {secondaryColor} />
    {/if}
</div>

<style>
    .fluid-content-loader :global(svg) {
        display: block;
        width: 100%;
        height: 100%;
    }
</style>
