<script>
    import {onDestroy, onMount} from 'svelte';
    import * as easing from 'svelte/easing';
    import {slide, scale} from 'svelte/transition';
    import ContentLoader from 'svelte-content-loader';
    import {apiFetch, replaceUID} from 'utils/ApiMiddleware';
    import {toast} from 'svelte-sonner';
    import {ArrowLeft} from 'phosphor-svelte';
    import BackButton from 'components/buttons/BackButton.svelte';
    import BasicModal from 'components/modals/BasicModal.svelte';
    import {normalizeCalendarEvents} from 'utils/eventCalendar.js';
    import {initialCalendarView, lessonDetails} from 'utils/athleteApp.js';

    const EventCalendar = window.EventCalendar;

    export let params = {};
    let ec;
    let loading = true;
    let events = [];

    let lesson = null;
    let showLesson = false;

    function initCalendar() {
        // Phones get the readable list view, opened on the month of the next lesson.
        const narrow = window.matchMedia?.('(max-width: 767px)').matches || false;
        const initial = initialCalendarView(events, {narrow, today: moment().startOf('day').toDate()});

        var calendarEl = document.getElementById('course_attendance_calendar');

        ec = EventCalendar.create(calendarEl, {
            allDaySlot: true,
            locale: 'it',
            firstDay: 1,
            headerToolbar: narrow
                ? {start: 'prev,next today', center: 'title', end: 'listMonth,dayGridMonth'}
                : {start: 'prev,next today', center: 'title', end: 'dayGridMonth,timeGridWeek,timeGridDay,listWeek'},
            buttonText: function (texts) {
                return {
                    ...texts,
                    today: 'Oggi',
                    dayGridMonth: 'mese',
                    timeGridWeek: 'settimana',
                    timeGridDay: 'giorno',
                    listWeek: 'lista',
                    listMonth: 'lista',
                };
            },
            noEventsContent: 'Nessuna lezione in questo periodo',
            nowIndicator: true,
            height: narrow ? 'auto' : '800px',
            views: {
                dayGridMonth: {
                    dayMaxEvents: true,
                },
            },

            view: initial.view,
            date: initial.date,

            editable: false,
            dayMaxEvents: true,
            events: events,

            eventClick: function (info) {
                lesson = lessonDetails(info.event);
                showLesson = true;
            },
            eventDidMount: function (info) {
                const details = lessonDetails(info.event);
                info.el.setAttribute('role', 'button');
                info.el.setAttribute('tabindex', '0');
                info.el.setAttribute('aria-label', [details.title, details.course, details.day, details.hours].filter(Boolean).join(', '));
                info.el.addEventListener('keydown', event => {
                    if (event.key !== 'Enter' && event.key !== ' ') return;
                    event.preventDefault();
                    lesson = details;
                    showLesson = true;
                });
            },
        });

        setTimeout(() => {
            loading = false;
        }, 1000);
    }

    onDestroy(() => {
        if (ec) {
            EventCalendar.destroy(ec);
            ec = null;
        }
    });

    async function fetchData() {
        const res = await apiFetch(replaceUID(__bakney.env.API.SUBSCRIPTION.CALENDAR, params.subscriptionId), {
            method: 'GET',
        });

        if (!res.error) {
            events = normalizeCalendarEvents(res.response);
        } else {
            toast.error('Qualcosa è andato storto.');
        }
    }

    onMount(async () => {
        await fetchData();
        initCalendar();
    });
</script>

<!--begin::Entry-->
<div  class="d-flex flex-column-fluid">
    <!--begin::Container-->
    <div class="container container-overlay">
        <!--begin::Card-->
        <div class="card card-custom gutter-b">
            <div class="card-header pt-4 pb-0 header-mobile-btn-back" style="padding-bottom: 0 !important;">
                <div class="card-toolbar d-flex gap-4" style="gap: .5rem;">
                    <BackButton />
                </div>
                <div class="card-toolbar">
                    <h3 class="card-title font-size-h2">Calendario</h3>
                </div>
                <div class="card-toolbar" />
            </div>
            <div class="card-body pt-4">
                <div class="row" in:slide={{duration: 250}}>
                    <div class="col-sm-12 p-0 m-0">
                        {#if loading}
                            <ContentLoader width="100%" height="500">
                                <rect x="15" y="15" rx="4" ry="4" width="100%" height="50" />
                                <rect x="15" y="50" rx="2" ry="2" width="100%" height="450" />
                            </ContentLoader>
                        {/if}
                        <p class="text-muted font-size-sm mb-3">Tocca una lezione per vedere orario, istruttore e luogo.</p>
                        <div in:slide id="course_attendance_calendar" />
                    </div>
                </div>
            </div>
        </div>
    </div>
    <!--end::Container-->
</div>
<!--end::Entry-->

{#if lesson}
    <BasicModal id="lesson-detail-modal" bind:show={showLesson} title={lesson.title} showTitle={true}
        showActionButton={false} cancelButton="Chiudi" modalSize="md" on:close={() => (lesson = null)}>
        <dl class="mb-0">
            {#if lesson.course}
                <dt class="font-weight-bold">Corso</dt>
                <dd>{lesson.course}</dd>
            {/if}
            <dt class="font-weight-bold">Quando</dt>
            <dd>{[lesson.day, lesson.hours].filter(Boolean).join(', ') || '—'}</dd>
            <dt class="font-weight-bold">Istruttore</dt>
            <dd>{lesson.instructors.length ? lesson.instructors.join(', ') : 'Non indicato'}</dd>
            <dt class="font-weight-bold">Luogo</dt>
            <dd>{lesson.locations.length ? lesson.locations.join('; ') : 'Non indicato'}</dd>
            {#if lesson.description}
                <dt class="font-weight-bold">Note</dt>
                <dd class="text-break" style="white-space: pre-line;">{lesson.description}</dd>
            {/if}
        </dl>
    </BasicModal>
{/if}

<svelte:head>
    <style>
        .nav-link {
            cursor: pointer;
        }
        .card-toolbar::-webkit-scrollbar {
            display: none;
        }
    </style>
</svelte:head>
