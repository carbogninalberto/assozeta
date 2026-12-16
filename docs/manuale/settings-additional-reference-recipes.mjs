// Profile, association and mapped-owner table mutations commit with their audit indexes;
// any index exception rolls back the mutation. Locked reads and selected columns preserve
// concurrent changes. Successful settings and registration workflows remain unchanged.
// 2FA source re-reviewed: OTP confirmation, QR setup and successful enable/disable
// remain unchanged. Any audit-index exception rolls back the selected user mutation;
// locked reads and selected columns preserve concurrent profile changes.
// Prose belongs to authored MDX; this module only records reviewed implementation evidence.
// Reviewed: the Istanza Runtime tab, the owner switch for Django or Go, its password dialog,
// the operation progress and the recovery instructions, and the maintenance page that shows them.
// Reviewed the WhatsApp sender, secret and event route fields in the owner integration form.
// Public form Anagrafica re-reviewed: mandatory email/phone settings apply unchanged; only
// tax code validation and the "no Italian tax code" option changed.
export const settingsAdditionalReviewedSources = Object.freeze({
  "UI/src/routes/profile/sections/WhatsAppTools.svelte": "454169a4f7220a69dc057d0875a6e839ea8f1a58e7a30beaa475679500a8a9b9",
  "BE/instance/whatsapp.py": "686ca36ebac8c0dc74286271173c43d123875db0eb8a42c4becdb4d7da1eb323",
  "UI/src/routes/profile/sections/ProfileEmail.svelte": "0c7281b69a6cbd25fd7c0c01ae6e677f26dff4110821effa3d13d165d34055db",
  "BE/application/views/profile_email.py": "6cabef13b0af83f0ea6e1d23e3827ebab6242a569d57536596c10f386dd52739",
  "BE/application/audit_context.py": "8609c865f5b2d5c4f818cd6b4fe6620ec9504fae2d5a2368fccb5745cbce25ff",
  "BE/application/signals.py": "a14dd1d21a83573a8d2da26ca6da76c2c090d6bc419b51d593a7ead1012d2ff1",
  "UI/src/routes/profile/ProfileMenu.svelte": "b6094be6c25c3549dad9f5e420851c5315c0b6b5bb6e939a6e8fa946f7891626",
  "UI/src/routes/profile/sections/Settings.svelte": "b9bda9cafb34189f5d5d61058442b2ac87e91e736ff3de493e27007f205165ac",
  "UI/src/routes/profile/sections/Account.svelte": "428d51561358e7ee632bbd2ba5429345d0904a3a91668ff317d283efde6d4229",
  "BE/application/views/profile_views.py": "8a630a0887cfca3223a190d12d3d339fe34828118b332b6aa40e65d8693122ef",
  "BE/application/models/user_models.py": "b66f01baed352b18dc100d0c9b9a9f0310e2899ca3abfb68a920b3301e13219d",
  "BE/application/permissions_registry.py": "af2fb29bb7825559c5650e3a7107034fd3d7892327bbee179f01dd9eb2b043a9",
  "BE/application/services/invoice_service.py": "98ba3acf0950b310fb5e47abbd8ba57cc9737b757fa461e5c2989ab18af95519",
  "BE/docmanager/views/printing_views.py": "f26db3133dbb66124bbe9d792cf768bf34bbbf7f63b30efb094cf70c49dedf43",
  "BE/application/views/payment_views.py": "bf8d28bfdd997efd54c7db8f65e6125ce1ff389f3d712c0e509fa659b1cff4fe",
  "UI/src/routes/subscribe/wizard/Step1.svelte": "3b1666dd0e77fa22ca90c468a0fc57f2882f9c4c534ec42bae1149d141dfc8b4",
  "UI/src/routes/subscribe/wizard/Step2.svelte": "871d4ff3b52672efd93b0348c3b587d355aeaa31edd60696d777e1b5db35a128",
  "UI/src/routes/subscribe/wizard/Step0.svelte": "3cb9c45233ac5871888df664ea6e6d3d060929aa76dcdaf225b0fef1c722c627",
  "BE/application/tasks.py": "bdf4474831c4a4ede3449b73f8172cd270de77b18d1f4371fed8bdd6fd059be1",
  "BE/core/celery.py": "df2fc7b696fed1f9939c3d1bd1799ad07ec9e75442c9b7c5f7ee28531a59277d",
  "BE/application/serializers/courses_serializers.py": "6b5ed962bb1aaf588e04ecffba1f6bcedd26f8a5d55c8e9a0d97430c893a1481",
  "BE/application/views/course_views.py": "edd3ec8f97f5824b40c84e5c089a9b104fc12bf4bf9fd77261c39a2d5eef1154",
  "BE/application/utils/subscriptions_utils.py": "65d4740fe4b505f7f3cc58a2bc094c4b3ea49131854f16d04d5d119d6cbb03fa",
  "UI/src/routes/profile/sections/Stripe.svelte": "75899c0eb6ed827a07b0d2ad47ea102353a25a0c575c941757a828d5c65529be",
  "UI/src/routes/profile/sections/TwoFactor.svelte": "8d736a8e170d79c8ebfc27f7ef0b349c9bb013dca8b100467d0418da6656c4f9",
  "BE/application/views/two_fa_views.py": "51b94979b66fae4afc9f65386b0f619258c061fc608b1dd29d3dc59a071cfdf3",
  "UI/src/routes/profile/sections/SelfInstance.svelte": "ee796c1019e8c4453713640cbfb9f8fd1e514d66d8ceacbbdf4e822840201576",
  "UI/src/routes/profile/sections/InstanceRuntime.svelte": "a9dd0e888538138df3dd06d838086a95b1c922e84c1c74998fc579f573967331",
  "UI/public/maintenance.html": "0e3dfe75f85e652ea693c4c2800fe3ae02e349bd996fd8b050a5802de1bd3dbe",
  "UI/src/routes/profile/sections/WhatsAppFields.svelte": "b0a903f6c2fe524d56ce577d3f218aa63e66f70f78ed2de261f90dda11d52ee5"
});
const contracts = {
  "atomic_audit_context": ["BE/application/audit_context.py", "_strict_audit_indexes = ContextVar(", 20],
  "audit_index_write": ["BE/application/signals.py", "def create_audit_log_index(", 37],
  "menu": [
    "UI/src/routes/profile/ProfileMenu.svelte",
    "const pages = profilePages;",
    12
  ],
  "settings_load": [
    "UI/src/routes/profile/sections/Settings.svelte",
    "async function fetchInfo()",
    47
  ],
  "settings_save": [
    "UI/src/routes/profile/sections/Settings.svelte",
    "async function updateSettings()",
    29
  ],
  "account_save": [
    "UI/src/routes/profile/sections/Account.svelte",
    "const updateAccountInformation = function ()",
    65
  ],
  "profile_update": [
    "BE/application/views/profile_views.py",
    "def profile_update(request):",
    179
  ],
  "settings_api": [
    "BE/application/views/profile_views.py",
    "def profile_settings(request):",
    110
  ],
  "model": [
    "BE/application/models/user_models.py",
    "enumerate_invoices =",
    70
  ],
  "permissions": [
    "BE/application/permissions_registry.py",
    "'profile/update': 'other.settings.update'",
    43
  ],
  "signature": [
    "UI/src/routes/profile/sections/Account.svelte",
    "Firma del presidente",
    111
  ],
  "print_text": [
    "UI/src/routes/profile/sections/Account.svelte",
    "Intestazione stampe",
    61
  ],
  "receipts": [
    "UI/src/routes/profile/sections/Settings.svelte",
    ">Numera Ricevute</label>",
    110
  ],
  "numbering": [
    "BE/application/services/invoice_service.py",
    "def get_next_invoice_number(",
    95
  ],
  "printed_invoice": [
    "BE/docmanager/views/printing_views.py",
    "enumerate_invoices = user.enumerate_invoices",
    14
  ],
  "hide_category": [
    "BE/docmanager/views/printing_views.py",
    "hide_category_name = invoice.sport_association.user.hide_category_name",
    23
  ],
  "dates": [
    "BE/application/views/payment_views.py",
    "if request.user.payment_date_equal_invoice_date:",
    5
  ],
  "categories": [
    "UI/src/routes/profile/sections/Settings.svelte",
    "label: 'Causale predefinita iscrizioni'",
    43
  ],
  "models": [
    "UI/src/routes/profile/sections/Account.svelte",
    "Modello Ricevute",
    174
  ],
  "extra": [
    "BE/docmanager/views/printing_views.py",
    "extra_text_invoices = invoice.sport_association.extra_text_invoices",
    18
  ],
  "card": [
    "UI/src/routes/profile/sections/Settings.svelte",
    ">Personalizza tessera</h1>",
    93
  ],
  "mandatory": [
    "UI/src/routes/profile/sections/Account.svelte",
    "Moduli d'iscrizione",
    119
  ],
  "public_fields": [
    "UI/src/routes/subscribe/wizard/Step1.svelte",
    "?.mandatory_email",
    24
  ],
  "public_signature": [
    "UI/src/routes/subscribe/wizard/Step2.svelte",
    "mandatory_signature",
    20
  ],
  "account_options": [
    "UI/src/routes/profile/sections/Settings.svelte",
    ">Modulo di iscrizione anonimo</label>",
    87
  ],
  "public_account": [
    "UI/src/routes/subscribe/wizard/Step0.svelte",
    "{#if !wizardData.sportAssociationData.user.disable_account_creation}",
    68
  ],
  "checkout": [
    "UI/src/routes/profile/sections/Account.svelte",
    ">Checkout</h5>",
    20
  ],
  "options": [
    "UI/src/routes/profile/sections/Settings.svelte",
    ">Pagamenti Online</label>",
    133
  ],
  "attendance": [
    "BE/application/tasks.py",
    "def auto_mark_attendance():",
    124
  ],
  "archive": [
    "BE/application/tasks.py",
    "def auto_archive_subscription():",
    32
  ],
  "schedules": [
    "BE/core/celery.py",
    "'auto-archive-subscription':",
    18
  ],
  "auto_paid": [
    "BE/application/views/payment_views.py",
    "def payment_add(request):",
    107
  ],
  "selected_rates": [
    "BE/application/serializers/courses_serializers.py",
    "if events:",
    80
  ],
  "rates": [
    "BE/application/views/course_views.py",
    "request.user.full_installments_plan:",
    28
  ],
  "zero_creation": [
    "BE/application/utils/subscriptions_utils.py",
    "if fee_amount > 0 or sport_association.user.show_zero_payments:",
    20
  ],
  "zero_display": [
    "BE/application/views/payment_views.py",
    "show_zero_payments = subscription.sport_association.user.show_zero_payments",
    23
  ],
  "dark": [
    "UI/src/routes/profile/sections/Settings.svelte",
    "bind:checked={settings.dark_mode}",
    20
  ],
  "stripe": [
    "UI/src/routes/profile/sections/Stripe.svelte",
    "{#if stripeConfigured}",
    54
  ],
  "stripe_methods": [
    "UI/src/routes/profile/sections/Stripe.svelte",
    "async function updateStripeMethods()",
    12
  ],
  "2fa": [
    "UI/src/routes/profile/sections/TwoFactor.svelte",
    "async function updateTwoFactors()",
    33
  ],
  "2fa_backend": [
    "BE/application/views/two_fa_views.py",
    "def two_fa_update(request):",
    58
  ],
  "instance_settings_menu": [
    "UI/src/routes/profile/sections/SelfInstance.svelte",
    "const settingsSections = [",
    2
  ],
  "whatsapp_tools": ["UI/src/routes/profile/sections/WhatsAppTools.svelte", "<section class=\"wa-tools\">", 100],
  "whatsapp_actions": ["BE/instance/whatsapp.py", "def register(provider, data):", 64],
  "account_email_form": ["UI/src/routes/profile/sections/ProfileEmail.svelte", "<InstanceDialog title=\"Cambia email\"", 70],
  "account_email_verification": ["BE/application/views/profile_email.py", "def _issue(user, change, data, now):", 120],
  "whatsapp_settings": [
    "UI/src/routes/profile/sections/WhatsAppFields.svelte",
    "<label>ID numero di telefono",
    34
  ],
  "runtime_switch": [
    "UI/src/routes/profile/sections/InstanceRuntime.svelte",
    "<Switch id=\"instance-runtime-go\"",
    3
  ],
  "runtime_confirm": [
    "UI/src/routes/profile/sections/InstanceRuntime.svelte",
    "async function confirm()",
    14
  ],
  "runtime_recovery": [
    "UI/src/routes/profile/sections/InstanceRuntime.svelte",
    "const actions = {retry:",
    1
  ],
  "runtime_maintenance_page": [
    "UI/public/maintenance.html",
    "function show(runtime)",
    10
  ]
};
export const settingsAdditionalSourceContracts = Object.freeze(Object.values(contracts));
const sections = [
    {
        "path": "docs/impostazioni.mdx",
        "title": "Introduzione",
        "id": "introduzione",
        "status": "verified",
        "reason": "Descrizione testuale controllata nelle sorgenti; non attesta una procedura eseguita.",
        "intent": "settings.introduzione",
        "contracts": [
            "menu",
            "permissions",
            "account_save",
            "settings_save",
            "instance_settings_menu",
            "runtime_switch",
            "runtime_confirm",
            "runtime_recovery",
            "runtime_maintenance_page",
            "whatsapp_settings",
            "whatsapp_tools",
            "whatsapp_actions",
            "account_email_form",
            "account_email_verification"
        ]
    },
    {
        "path": "docs/impostazioni.mdx",
        "title": "Firma del presidente e timbro",
        "id": "firma-del-presidente-e-timbro",
        "status": "pending",
        "reason": "Procedura da esercitare e fotografare con backend reale.",
        "intent": "settings.firma.del.presidente.e.timbro",
        "contracts": [
            "signature",
            "profile_update",
            "atomic_audit_context",
            "audit_index_write"
        ]
    },
    {
        "path": "docs/impostazioni.mdx",
        "title": "Intestazione e piè di pagina stampe",
        "id": "intestazione-e-pie-di-pagina-stampe",
        "status": "pending",
        "reason": "Procedura da esercitare e fotografare con backend reale.",
        "intent": "settings.intestazione.e.pie.di.pagina.stampe",
        "contracts": [
            "print_text",
            "profile_update",
            "printed_invoice",
            "atomic_audit_context",
            "audit_index_write"
        ]
    },
    {
        "path": "docs/impostazioni.mdx",
        "title": "Ricevute",
        "id": "ricevute",
        "status": "verified",
        "reason": "Descrizione testuale controllata nelle sorgenti; non attesta una procedura eseguita.",
        "intent": "settings.ricevute",
        "contracts": [
            "receipts",
            "printed_invoice",
            "models"
        ]
    },
    {
        "path": "docs/impostazioni.mdx",
        "title": "Numera ricevute",
        "id": "numera-ricevute",
        "status": "pending",
        "reason": "Procedura da esercitare e fotografare con backend reale.",
        "intent": "settings.numera.ricevute",
        "contracts": [
            "receipts",
            "numbering",
            "printed_invoice",
            "settings_api"
        ]
    },
    {
        "path": "docs/impostazioni.mdx",
        "title": "Data uguale per ricevute e pagamenti",
        "id": "data-uguale-per-ricevute-e-pagamenti",
        "status": "pending",
        "reason": "Procedura da esercitare e fotografare con backend reale.",
        "intent": "settings.data.uguale.per.ricevute.e.pagamenti",
        "contracts": [
            "receipts",
            "dates",
            "settings_api"
        ]
    },
    {
        "path": "docs/impostazioni.mdx",
        "title": "Nascondi nome causale",
        "id": "nascondi-nome-causale",
        "status": "verified",
        "reason": "Descrizione testuale controllata nelle sorgenti; non attesta una procedura eseguita.",
        "intent": "settings.nascondi.nome.causale",
        "contracts": [
            "receipts",
            "hide_category",
            "settings_api"
        ]
    },
    {
        "path": "docs/impostazioni.mdx",
        "title": "Causale predefinita",
        "id": "causale-predefinita",
        "status": "verified",
        "reason": "Descrizione testuale controllata nelle sorgenti; non attesta una procedura eseguita.",
        "intent": "settings.causale.predefinita",
        "contracts": [
            "categories",
            "settings_api",
            "model"
        ]
    },
    {
        "path": "docs/impostazioni.mdx",
        "title": "Modelli documenti",
        "id": "modelli-documenti",
        "status": "pending",
        "reason": "Procedura da esercitare e fotografare con backend reale.",
        "intent": "settings.modelli.documenti",
        "contracts": [
            "models",
            "profile_update",
            "atomic_audit_context",
            "audit_index_write"
        ]
    },
    {
        "path": "docs/impostazioni.mdx",
        "title": "Testo extra ricevute",
        "id": "testo-extra-ricevute",
        "status": "verified",
        "reason": "Descrizione testuale controllata nelle sorgenti; non attesta una procedura eseguita.",
        "intent": "settings.testo.extra.ricevute",
        "contracts": [
            "print_text",
            "extra",
            "profile_update",
            "atomic_audit_context",
            "audit_index_write"
        ]
    },
    {
        "path": "docs/impostazioni.mdx",
        "title": "Personalizza tessera",
        "id": "personalizza-tessera",
        "status": "pending",
        "reason": "Procedura da esercitare e fotografare con backend reale.",
        "intent": "settings.personalizza.tessera",
        "contracts": [
            "card",
            "settings_api"
        ]
    },
    {
        "path": "docs/impostazioni.mdx",
        "title": "Moduli d'iscrizione",
        "id": "moduli-d-iscrizione",
        "status": "pending",
        "reason": "Procedura da esercitare e fotografare con backend reale.",
        "intent": "settings.moduli.d.iscrizione",
        "contracts": [
            "mandatory",
            "public_fields",
            "public_signature",
            "profile_update",
            "atomic_audit_context",
            "audit_index_write"
        ]
    },
    {
        "path": "docs/impostazioni.mdx",
        "title": "Modulo di iscrizione anonimo",
        "id": "modulo-di-iscrizione-anonimo",
        "status": "verified",
        "reason": "Descrizione testuale controllata nelle sorgenti; non attesta una procedura eseguita.",
        "intent": "settings.modulo.di.iscrizione.anonimo",
        "contracts": [
            "account_options",
            "public_account",
            "settings_api"
        ]
    },
    {
        "path": "docs/impostazioni.mdx",
        "title": "Account obbligatorio",
        "id": "account-obbligatorio",
        "status": "verified",
        "reason": "Descrizione testuale controllata nelle sorgenti; non attesta una procedura eseguita.",
        "intent": "settings.account.obbligatorio",
        "contracts": [
            "account_options",
            "public_account",
            "settings_api"
        ]
    },
    {
        "path": "docs/impostazioni.mdx",
        "title": "Checkout",
        "id": "checkout",
        "status": "needs_external_verification",
        "reason": "Il testo può essere salvato localmente; la sua visualizzazione nel checkout richiede disponibilità dei pagamenti online e creazione di una sessione Stripe reale.",
        "intent": "settings.checkout",
        "contracts": [
            "checkout",
            "profile_update",
            "atomic_audit_context",
            "audit_index_write"
        ]
    },
    {
        "path": "docs/impostazioni.mdx",
        "title": "Altre impostazioni",
        "id": "altre-impostazioni",
        "status": "verified",
        "reason": "Descrizione testuale controllata nelle sorgenti; non attesta una procedura eseguita.",
        "intent": "settings.altre.impostazioni",
        "contracts": [
            "options",
            "settings_api",
            "schedules"
        ]
    },
    {
        "path": "docs/impostazioni.mdx",
        "title": "Pagamenti online",
        "id": "pagamenti-online",
        "status": "verified",
        "reason": "Descrizione testuale controllata nelle sorgenti; non attesta una procedura eseguita.",
        "intent": "settings.pagamenti.online",
        "contracts": [
            "options",
            "stripe",
            "settings_api"
        ]
    },
    {
        "path": "docs/impostazioni.mdx",
        "title": "Presenze automatiche",
        "id": "presenze-automatiche",
        "status": "needs_external_verification",
        "reason": "Esecuzione programmata o servizio esterno da verificare nell’installazione.",
        "intent": "settings.presenze.automatiche",
        "contracts": [
            "options",
            "attendance",
            "schedules"
        ]
    },
    {
        "path": "docs/impostazioni.mdx",
        "title": "Archiviazione automatica",
        "id": "archiviazione-automatica",
        "status": "needs_external_verification",
        "reason": "Esecuzione programmata o servizio esterno da verificare nell’installazione.",
        "intent": "settings.archiviazione.automatica",
        "contracts": [
            "options",
            "archive",
            "schedules"
        ]
    },
    {
        "path": "docs/impostazioni.mdx",
        "title": "Pagamenti segnati come pagati",
        "id": "pagamenti-segnati-come-pagati",
        "status": "verified",
        "reason": "Descrizione testuale controllata nelle sorgenti; non attesta una procedura eseguita.",
        "intent": "settings.pagamenti.segnati.come.pagati",
        "contracts": [
            "options",
            "auto_paid",
            "settings_api"
        ]
    },
    {
        "path": "docs/impostazioni.mdx",
        "title": "Piano rate completo",
        "id": "piano-rate-completo",
        "status": "verified",
        "reason": "Descrizione testuale controllata nelle sorgenti; non attesta una procedura eseguita.",
        "intent": "settings.piano.rate.completo",
        "contracts": [
            "options",
            "rates",
            "selected_rates",
            "settings_api"
        ]
    },
    {
        "path": "docs/impostazioni.mdx",
        "title": "Pagamenti di importo zero",
        "id": "pagamenti-di-importo-zero",
        "status": "verified",
        "reason": "Descrizione testuale controllata nelle sorgenti; non attesta una procedura eseguita.",
        "intent": "settings.pagamenti.di.importo.zero",
        "contracts": [
            "options",
            "zero_creation",
            "zero_display"
        ]
    },
    {
        "path": "docs/impostazioni.mdx",
        "title": "Modalità scura",
        "id": "modalita-scura",
        "status": "verified",
        "reason": "Descrizione testuale controllata nelle sorgenti; non attesta una procedura eseguita.",
        "intent": "settings.modalita.scura",
        "contracts": [
            "dark",
            "settings_load",
            "settings_api"
        ]
    },
    {
        "path": "docs/impostazioni.mdx",
        "title": "Stripe - Pagamenti online",
        "id": "stripe-pagamenti-online",
        "status": "needs_external_verification",
        "reason": "Esecuzione programmata o servizio esterno da verificare nell’installazione.",
        "intent": "settings.stripe.pagamenti.online",
        "contracts": [
            "stripe",
            "stripe_methods",
            "profile_update",
            "atomic_audit_context",
            "audit_index_write"
        ]
    },
    {
        "path": "docs/impostazioni.mdx",
        "title": "Autenticazione a due fattori (2FA)",
        "id": "autenticazione-a-due-fattori-2fa",
        "status": "verified",
        "reason": "Descrizione testuale controllata nelle sorgenti; non attesta una procedura eseguita.",
        "intent": "settings.autenticazione.a.due.fattori.2fa",
        "contracts": [
            "2fa",
            "2fa_backend",
            "menu",
            "atomic_audit_context",
            "audit_index_write"
        ]
    }
];
export const settingsAdditionalReferenceSections = Object.freeze(sections.map(({contracts, ...section}) => Object.freeze(section)));
// Draft discovery exposes the existing descriptors without invoking source verification.
export const settingsAdditionalSourceContractKeys = Object.freeze(Object.keys(contracts));
export const settingsAdditionalEditorialSections = Object.freeze(sections.map(section =>
    Object.freeze({...section, verified: false, contracts: Object.freeze([...section.contracts])})));

export function settingsAdditionalReferences(source) {
 const evidence = new Map(Object.entries(contracts).map(([key, contract]) => {
  const reference = source(...contract);
  if (!reference || reference.path !== contract[0] || reference.canonical_source_sha256 !== settingsAdditionalReviewedSources[contract[0]]) throw new Error("Settings evidence changed; review required: " + contract[0]);
  return [key, reference];
 }));
 return sections.map(({contracts, ...section}) => ({...section, evidence: contracts.map(key => evidence.get(key))}));
}
