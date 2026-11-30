<script>
    import {replaceUID} from 'utils/ApiMiddleware.js';
    import {onMount, onDestroy} from 'svelte';
    import {Html5Qrcode} from 'html5-qrcode';
    import {apiFetch} from 'utils/ApiMiddleware';
    import Select from 'svelte-select';
    import {cameraErrorMessage} from 'utils/cameraErrors.js';

    let scanResult = '';
    let errorMessage = '';
    let html5QrCode;
    let isScanning = false;
    let cameras = [];
    let selectedCameraId = null;
    // 'starting' | 'scanning' | 'error'
    let cameraState = 'starting';
    let athletes = [];
    let athletesState = 'idle';
    let selectedAthlete = null;
    export let fullScreen = false;

    async function markAttendance(subscriptionId) {
        const res = await apiFetch(`${replaceUID(__bakney.env.API.ATTENDANCE.MARK, subscriptionId)}`, {
            method: 'POST',
        });
        if (res.status === 200) {
            // toast.success(res.response.msg || 'Presenza registrata');
            swal.fire({
                text: res.response.msg || 'Presenza registrata',
                icon: 'success',
                buttonsStyling: false,
                confirmButtonText: 'Continua',
                customClass: {
                    confirmButton: 'btn font-weight-bold btn-primary',
                },
            }).then(() => {
                startContinuousScan();
            });
        } else {
            if (res.status === 207) {
                const courses = res.response.data;
                if (courses && courses.length > 0) {
                    const courseOptions = courses.map(course => ({
                        text: `${course.course.title}`,
                        value: course.attendance_day_id,
                    }));

                    swal.fire({
                        title: 'Seleziona il corso',
                        input: 'select',
                        inputOptions: Object.fromEntries(courseOptions.map(option => [option.value, option.text])),
                        inputValue: courseOptions[0].value, // Select the first option by default
                        showCancelButton: true,
                        cancelButtonText: 'Annulla',
                        confirmButtonText: 'Conferma',
                        showLoaderOnConfirm: true,
                        buttonsStyling: false,
                        customClass: {
                            confirmButton: 'btn font-weight-bold btn-primary',
                            cancelButton: 'btn font-weight-bold btn-light text-dark',
                        },
                        reverseButtons: true,
                        allowOutsideClick: () => !swal.isLoading(),
                    }).then(result => {
                        if (result.isConfirmed) {
                            const selectedAttendanceDayId = result.value;
                            apiFetch(`${replaceUID(__bakney.env.API.ATTENDANCE.MARK, subscriptionId)}`, {
                                method: 'POST',
                                body: JSON.stringify({attendance_day_id: selectedAttendanceDayId}),
                            }).then(res => {
                                if (res.status === 200) {
                                    swal.fire({
                                        text: res.response.msg || 'Presenza registrata',
                                        icon: 'success',
                                        buttonsStyling: false,
                                        confirmButtonText: 'Continua',
                                        customClass: {
                                            confirmButton: 'btn font-weight-bold btn-light-primary',
                                        },
                                    });
                                } else {
                                    swal.fire({
                                        text: res.response.msg || 'Errore durante il salvataggio della presenza',
                                        icon: 'error',
                                        buttonsStyling: false,
                                        confirmButtonText: 'Continua',
                                        customClass: {
                                            confirmButton: 'btn font-weight-bold btn-primary',
                                        },
                                    });
                                }
                                startContinuousScan();
                            });
                        } else {
                            startContinuousScan();
                        }
                    });
                } else {
                    startContinuousScan();
                }
            } else {
                swal.fire({
                    text: res.response.msg || 'Errore durante il salvataggio della presenza',
                    icon: 'error',
                    buttonsStyling: false,
                    confirmButtonText: 'Continua',
                    customClass: {
                        confirmButton: 'btn font-weight-bold btn-primary',
                    },
                }).then(() => {
                    startContinuousScan();
                });
            }
        }
    }

    function cameraEnvironment() {
        return {
            secureContext: typeof window === 'undefined' || window.isSecureContext !== false,
            hasMediaDevices: typeof navigator !== 'undefined' && !!navigator.mediaDevices?.getUserMedia,
        };
    }

    async function fetchCameras() {
        cameraState = 'starting';
        errorMessage = '';
        const environment = cameraEnvironment();
        if (!environment.secureContext || !environment.hasMediaDevices) {
            cameraState = 'error';
            errorMessage = cameraErrorMessage(null, environment);
            return;
        }
        try {
            // html5-qrcode asks the browser for camera permission (getUserMedia) and lists the cameras.
            cameras = await Html5Qrcode.getCameras();
            if (cameras && cameras.length) {
                if (!cameras.some(camera => camera.id === selectedCameraId)) selectedCameraId = cameras[0].id;
            } else {
                cameraState = 'error';
                errorMessage = cameraErrorMessage({name: 'NO_CAMERA'});
            }
        } catch (error) {
            console.warn('Camera unavailable for the attendance scanner:', error);
            cameraState = 'error';
            errorMessage = cameraErrorMessage(error, environment);
        }
    }

    async function retryCamera() {
        await fetchCameras();
        if (selectedCameraId && cameraState !== 'error') startContinuousScan();
    }

    let athletesRequest = null;
    function loadAthletes() {
        if (athletesRequest) return athletesRequest;
        athletesRequest = apiFetch(`${__bakney.env.API.SUBSCRIPTION.LIST}?m=1`).then(res => {
            if (res.error || !res.response?.data) {
                athletesState = 'error';
                athletesRequest = null;
                return [];
            }
            athletes = Object.values(res.response.data)
                .filter(subscription => subscription?.subscription_id && subscription.associate)
                .map(subscription => ({
                    value: subscription.subscription_id,
                    label: `${subscription.associate.last_name || ''} ${subscription.associate.first_name || ''}`.trim(),
                }))
                .sort((a, b) => a.label.localeCompare(b.label));
            athletesState = 'ready';
            return athletes;
        });
        return athletesRequest;
    }

    async function searchAthletes(filterText) {
        const query = String(filterText || '').trim().toLowerCase();
        if (query.length < 2) return [];
        const list = await loadAthletes();
        return list.filter(athlete => athlete.label.toLowerCase().includes(query)).slice(0, 20);
    }

    async function manualCheckIn() {
        if (!selectedAthlete?.value) return;
        await stopContinuousScan();
        const subscriptionId = selectedAthlete.value;
        selectedAthlete = null;
        markAttendance(subscriptionId);
    }

    async function startContinuousScan() {
        if (isScanning) {
            await stopContinuousScan();
        }
        if (selectedCameraId) {
            try {
                html5QrCode = new Html5Qrcode('reader');
                isScanning = true;
                await html5QrCode.start(
                    {deviceId: {exact: selectedCameraId}},
                    {
                        fps: 10,
                        qrbox: {width: 250, height: 250},
                        aspectRatio: 1.0,
                    },
                    (decodedText, decodedResult) => {
                        stopContinuousScan();
                        scanResult = decodedText;
                        errorMessage = '';
                        markAttendance(scanResult);
                        scanResult = '';
                    },
                    error => {
                        // console.log(`QR Code scan error: ${error}`);
                    }
                );
                cameraState = 'scanning';
                errorMessage = '';
            } catch (error) {
                console.warn('Could not start the attendance QR scanner:', error);
                isScanning = false;
                cameraState = 'error';
                errorMessage = cameraErrorMessage(error, cameraEnvironment());
            }
        }
    }

    async function stopContinuousScan() {
        if (isScanning && html5QrCode) {
            try {
                await html5QrCode.stop();
                isScanning = false;
            } catch (err) {
                // console.error('Failed to stop scanning.', err);
            }
        }
    }

    onMount(async () => {
        await fetchCameras();
        if (selectedCameraId && cameraState !== 'error') {
            startContinuousScan();
        }
    });

    onDestroy(() => {
        stopContinuousScan();
    });
</script>

{#if !fullScreen && cameras.length > 1}
    <div>
        <label class="sr-only" for="attendance-scanner-camera">Fotocamera</label>
        <select
            id="attendance-scanner-camera"
            class="form-control form-control-sm form-control-solid rounded-lg mb-4 border border-light-dark"
            bind:value={selectedCameraId}
            on:change={startContinuousScan}>
            {#each cameras as camera, idx}
                <option value={camera.id}>{camera.label || `Fotocamera ${idx + 1}`}</option>
            {/each}
        </select>
    </div>
{/if}

{#if cameraState === 'starting'}
    <p class="text-center text-muted font-weight-bold" role="status">
        Avvio della fotocamera... Se il browser lo chiede, consenti l'accesso alla fotocamera.
    </p>
{/if}

{#if cameraState === 'error'}
    <div class="alert alert-custom alert-light-warning d-flex flex-column align-items-center text-center mb-4" role="alert">
        <p class="font-weight-bold mb-3">{errorMessage}</p>
        <button type="button" class="btn btn-sm btn-warning font-weight-bolder" on:click={retryCamera}>Riprova</button>
    </div>
{/if}

<div id="reader" class="rounded-xl overflow-hidden shadow-sm" class:d-none={cameraState === 'error'} />

<!-- Staff-only alternative to the camera; hidden in full-screen kiosk mode so the
     athlete list is not browsable from the check-in screen. -->
{#if !fullScreen}
    <div class="manual-check-in mt-6 w-100">
        <h2 class="font-weight-boldest font-size-h4 mb-3">Check-in manuale</h2>
        <label class="font-weight-bold" for="manual-check-in-athlete">Cerca l'atleta (almeno 2 lettere)</label>
        <div class="d-flex align-items-center" style="gap: 8px;">
            <div class="flex-grow-1" style="min-width: 0;">
                <Select
                    id="manual-check-in-athlete"
                    loadOptions={searchAthletes}
                    bind:value={selectedAthlete}
                    placeholder="Nome o cognome" />
            </div>
            <button
                type="button"
                class="btn btn-primary font-weight-bolder text-nowrap"
                disabled={!selectedAthlete?.value}
                on:click={manualCheckIn}>Registra presenza</button>
        </div>
        {#if athletesState === 'error'}
            <p class="text-danger mt-2 mb-0" role="alert">
                Non è stato possibile caricare l'elenco degli atleti. Riprova tra poco.
            </p>
        {/if}
    </div>
{/if}

<style>
    .manual-check-in {
        max-width: 500px;
        margin-left: auto;
        margin-right: auto;
    }

    #reader {
        width: 100%;
        height: 100%;
        max-width: 500px;
        max-height: 500px;
        margin: auto;
        position: relative;
    }
</style>
