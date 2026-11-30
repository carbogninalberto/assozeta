// Profile, association and mapped-owner table mutations commit with their audit indexes;
// any index exception rolls back the mutation. Locked reads and selected columns preserve
// concurrent changes. Successful settings and registration workflows remain unchanged.
// Public form Anagrafica re-reviewed: mandatory email/phone and additional fields unchanged;
// the tax code gets the "no Italian tax code" option and field-specific error messages.
// Implementation contracts only. User-facing prose is maintained in Bakney/manuale MDX.
import {editorialDescriptors, referenceDescriptors} from './evidence-contracts.mjs';
const reviewed = {
  "UI/src/components/Sidebar.svelte": "481bcbf57120ee1f7834eda0abd3338f845ce8fc8aba9b50b61b83af6307c7bb",
  "UI/src/routes.js": "86f19b908aa1cd2081c1e90114146f04537b5275e222c5176a07f14ee2ea6955",
  "UI/src/routes/association/Members/subscription/Template.svelte": "e01e73eb4435b7ea9ecf35971dd59182c4b6752fd404921e44a0770a64682903",
  "UI/src/routes/association/Members/subscription/partials/TypesModule.svelte": "f83c5113b5bf8ce41420ceafe5a8311802284cb4c9e4ca2891e94c0cca5924bd",
  "UI/src/routes/association/Members/subscription/partials/QuoteIscrizione.svelte": "c9d41719a3ec8cff5fd5d7896564d7a6c471f8904cae7d3765ceb36ae2d0351c",
  "UI/src/routes/association/Members/subscription/partials/MultipleQuotesSubscription.svelte": "bd2fb5fd7c6806d6790f4c6bd45f8da7d0d509b2914060a2dd32beedac349fe9",
  "UI/src/routes/association/Members/subscription/partials/ModuleSections.svelte": "93b6aa5457512d0c4a7180de0c495e18f77875138e0cbc64a93da15867b579d9",
  "UI/src/routes/association/Members/subscription/partials/AdditionalFields.svelte": "cb891aa575f32dcd3dde1e51c7d45dec9c2527875c96d7beb3f110b933617872",
  "UI/src/components/formBuilder/composer-sidebar.svelte": "a18c05c665ae9b954989076a54a38ba5198ac4e52265fca5ec80cdc3e819492f",
  "UI/src/components/formBuilder/composer-preview.svelte": "9ca8a42453e4dddf78eb261e731c55b008c86f052a0da0bb8dda91b745b6d829",
  "UI/src/components/formBuilder/inputs.js": "e6cebe776d4449644dcd0e63cfa2217ad57278f0de6e3becaa5a9d5152aee08e",
  "UI/src/components/formBuilder/preview-blocks/text-input.svelte": "5d6a0020e819ef413c5c3e407a664957526378312c059ca4410a659b27df6ba1",
  "UI/src/routes/association/Members/MembersBook.svelte": "e123edd1de7d765f5a9b98d9ad019940ed2de36c40df3d78d1e605205849ae7d",
  "UI/src/components/modals/ShareModuleSubscriptionLink.svelte": "144ae7eed21c3c178d0d271f80a8e0bd1d1d5fe992bc04e87b01b2ede92a819e",
  "UI/src/routes/association/Members/subscription/share/link-share-header.svelte": "274634124d8a67293beabcb4269846a6fd2fa5b4a3672bfbfcfa88971aafb0ea",
  "UI/src/routes/subscribe/Subscribe.svelte": "b13253f3974d33f514c14336c4c716127631605e4c1d7b0ebcaff226ae81de43",
  "UI/src/routes/subscribe/wizard/Step0.svelte": "3cb9c45233ac5871888df664ea6e6d3d060929aa76dcdaf225b0fef1c722c627",
  "UI/src/routes/subscribe/wizard/Step1.svelte": "3b1666dd0e77fa22ca90c468a0fc57f2882f9c4c534ec42bae1149d141dfc8b4",
  "UI/src/routes/subscribe/wizard/partials/additional-fields.svelte": "25eacb675ca1f76cf2ceae6af39126b8e32032acc6e395a414b087d838d311b3",
  "UI/src/routes/subscribe/wizard/Step2.svelte": "871d4ff3b52672efd93b0348c3b587d355aeaa31edd60696d777e1b5db35a128",
  "UI/src/utils/Permissions.js": "bf5966b4e5f67d53a7e59e84433e144bfeb5cbbea8a1842f13c10376f8405644",
  "BE/application/urls.py": "b475e7ed8c26a891854c4021d7308aefb192d2a26df8b3ee916a33f88e7cc359",
  "BE/application/views/profile_views.py": "adea11d45c4364fe508860db111f574d1e99a752bb5e792309d1a74ae6200c09",
  "BE/application/views/search_views.py": "0cc8b4378133ef496ae8d193ad0904456dc92f394f8a04aebf9a5e3d58e1e380",
  "BE/application/serializers/auth_serializers.py": "06b647dcce4c370545bdb0c61e23a5a48c3c56e2c4878b7197fb8b3d9dd62d1e",
  "BE/application/models/user_models.py": "4800cd1f7a757e9e7d5203d1ea086d58e92ac4592e43c7fa7758103071336c96",
  "BE/application/permissions_registry.py": "d6f30e78c76ea081c5c16331ae0f53b6e9051a04dc8faee2e263c81366e28a9b",
  "UI/src/routes/profile/sections/Settings.svelte": "b9bda9cafb34189f5d5d61058442b2ac87e91e736ff3de493e27007f205165ac",
  "UI/src/routes/association/archive/TemplatesList.svelte": "2fb5b32a1326a36787f24bca61ad8a456f420c90742d8da30938fa3d72d6f173",
  "UI/src/routes/association/archive/detail/partials/template-form.svelte": "83348b084cf65b145bbd366c0f388abe6cdb8156064e07708346dc72d6141cad",
  "UI/src/routes/association/Members/detail/sections/Cloud.svelte": "dc79dccd5dd5c90a20903493c5483d8cb84eab327f33fc7ee3f47512e46d8896",
  "UI/src/routes/association/archive/modals/GenerateFromTemplateModal.svelte": "d68a581779ef24b65f2ed0afa0de99ee880079d1b7a6cab218f05b5dfa064c81",
  "BE/application/views/archive_views.py": "4507583ea5811c7a0287ea0e83456f6a5b1707efe38bb950cedb23a0efcfae96",
  "BE/docmanager/views/printing_views.py": "2986b9d21dbbc85f46d779880e692f700f421136d597a41f16d9cf6f64343e26"
};
const contracts = [
  ["UI/src/components/Sidebar.svelte",">Modulo Iscrizioni",7],
  ["UI/src/routes.js","'/members/subscription/template':",20],
  ["UI/src/routes.js","'/subscribe/:sportAssociationUsername?':",8],
  ["UI/src/routes/association/Members/subscription/Template.svelte","const updateAccountInformation",96],
  ["UI/src/routes/association/Members/subscription/Template.svelte","Anteprima Modulo Iscrizioni",22],
  ["UI/src/routes/association/Members/subscription/partials/TypesModule.svelte","function updateVisibleOptions()",35],
  ["UI/src/routes/association/Members/subscription/partials/QuoteIscrizione.svelte","Associa quote iscrizione",140],
  ["UI/src/routes/association/Members/subscription/partials/MultipleQuotesSubscription.svelte","<script>",270],
  ["UI/src/routes/association/Members/subscription/partials/ModuleSections.svelte","Sezioni aggiuntive",127],
  ["UI/src/routes/association/Members/subscription/partials/AdditionalFields.svelte","<script>",45],
  ["UI/src/components/formBuilder/composer-sidebar.svelte","function pushElement(element)",45],
  ["UI/src/components/formBuilder/composer-preview.svelte","<script>",105],
  ["UI/src/components/formBuilder/inputs.js","export const InputTypes =",160],
  ["UI/src/components/formBuilder/preview-blocks/text-input.svelte","<script>",180],
  ["UI/src/routes/association/Members/MembersBook.svelte","Condividi link iscrizioni",12],
  ["UI/src/components/modals/ShareModuleSubscriptionLink.svelte","<script>",245],
  ["UI/src/routes/association/Members/subscription/share/link-share-header.svelte","<script>",62],
  ["UI/src/routes/subscribe/Subscribe.svelte","async function loadData()",45],
  ["UI/src/routes/subscribe/wizard/Step0.svelte","enabled_for?.length == 1",245],
  ["UI/src/routes/subscribe/wizard/Step1.svelte","<AdditionalFields",25],
  ["UI/src/routes/subscribe/wizard/partials/additional-fields.svelte","<script>",25],
  ["UI/src/routes/subscribe/wizard/Step2.svelte","Accetto le seguenti clausole",70],
  ["UI/src/utils/Permissions.js","export const canPerformAction",32],
  ["BE/application/urls.py","path(r'profile/update/subscription/template'",2],
  ["BE/application/views/profile_views.py","def profile_update_subscription_template(request):",140],
  ["BE/application/views/profile_views.py","def profile_info(request):",49],
  ["BE/application/views/search_views.py","def search_profile(request, username):",60],
  ["BE/application/serializers/auth_serializers.py","class SportAssociationSerializer(",68],
  ["BE/application/serializers/auth_serializers.py","class SportAssociationSearchProfileSerializer(",29],
  ["BE/application/models/user_models.py","class SportAssociation(models.Model):",100],
  ["BE/application/permissions_registry.py","'profile/update/subscription/template':",2],
  ["UI/src/routes/profile/sections/Settings.svelte",">Anno fiscale</label>",315],
  ["UI/src/routes/association/archive/TemplatesList.svelte","Modulistica",38],
  ["UI/src/routes/association/archive/detail/partials/template-form.svelte","async function create()",232],
  ["UI/src/routes/association/Members/detail/sections/Cloud.svelte","Genera da Modello",16],
  ["UI/src/routes/association/archive/modals/GenerateFromTemplateModal.svelte","async function create()",113],
  ["BE/application/views/archive_views.py","class SportAssociationModuleTemplatesViewSet(",100],
  ["BE/docmanager/views/printing_views.py","def document_template(request, uid):",58]
];
const sections = [
  {
    "path": "tutorials/come-creare-moduli-iscrizione-personalizzati.mdx",
    "id": "indice",
    "title": "Indice",
    "status": "pending",
    "reason": "L’indice comprende argomenti che richiedono prove separate.",
    "contracts": [0,1,2,3,4,5,6,7,8,9,10,11,12,13,14,15,16,17,18,19,20,21,22,23,24,25,26,27,28,29,30,31,32,33,34,35,36,37]
  },
  {
    "path": "tutorials/come-creare-moduli-iscrizione-personalizzati.mdx",
    "id": "configurare-l-anno-sportivo-l-anno-fiscale-e-le-causali-per-i-pagamenti",
    "title": "Configurare l'anno sportivo, l'anno fiscale e le causali per i pagamenti",
    "status": "pending",
    "reason": "La variante richiede una propria prova browser e controlli dello stato salvato.",
    "contracts": [0,1,2,3,4,5,6,7,8,9,10,11,12,13,14,15,16,17,18,19,20,21,22,23,24,25,26,27,28,29,30,31,32,33,34,35,36,37]
  },
  {
    "path": "tutorials/come-creare-moduli-iscrizione-personalizzati.mdx",
    "id": "causali-predefinite",
    "title": "Causali predefinite",
    "status": "pending",
    "reason": "Le causali e la loro applicazione a nuovi pagamenti non sono esercitate.",
    "contracts": [0,1,2,3,4,5,6,7,8,9,10,11,12,13,14,15,16,17,18,19,20,21,22,23,24,25,26,27,28,29,30,31,32,33,34,35,36,37]
  },
  {
    "path": "tutorials/come-creare-moduli-iscrizione-personalizzati.mdx",
    "id": "durata-di-iscrizioni-e-tesseramenti",
    "title": "Durata di iscrizioni e Tesseramenti",
    "status": "pending",
    "reason": "La variante richiede una propria prova browser e controlli dello stato salvato.",
    "contracts": [0,1,2,3,4,5,6,7,8,9,10,11,12,13,14,15,16,17,18,19,20,21,22,23,24,25,26,27,28,29,30,31,32,33,34,35,36,37]
  },
  {
    "path": "tutorials/come-creare-moduli-iscrizione-personalizzati.mdx",
    "id": "configurare-il-modulo-d-iscrizione",
    "title": "Configurare il modulo d'iscrizione",
    "status": "pending",
    "reason": "Richiede la prova browser reale di questa sezione.",
    "contracts": [0,1,2,3,4,5,6,7,8,9,10,11,12,13,14,15,16,17,18,19,20,21,22,23,24,25,26,27,28,29,30,31,32,33,34,35,36,37]
  },
  {
    "path": "tutorials/come-creare-moduli-iscrizione-personalizzati.mdx",
    "id": "cosa-scegliere-per-le-iscrizioni",
    "title": "Cosa scegliere per le iscrizioni?",
    "status": "pending",
    "reason": "Richiede la prova browser reale di questa sezione.",
    "contracts": [0,1,2,3,4,5,6,7,8,9,10,11,12,13,14,15,16,17,18,19,20,21,22,23,24,25,26,27,28,29,30,31,32,33,34,35,36,37]
  },
  {
    "path": "tutorials/come-creare-moduli-iscrizione-personalizzati.mdx",
    "id": "impostare-le-quote",
    "title": "Impostare le quote",
    "status": "pending",
    "reason": "Richiede la prova browser reale di questa sezione.",
    "contracts": [0,1,2,3,4,5,6,7,8,9,10,11,12,13,14,15,16,17,18,19,20,21,22,23,24,25,26,27,28,29,30,31,32,33,34,35,36,37]
  },
  {
    "path": "tutorials/come-creare-moduli-iscrizione-personalizzati.mdx",
    "id": "impostare-quote-multiple",
    "title": "Impostare quote multiple",
    "status": "pending",
    "reason": "Non sono creati piani multipli, quote parziali o pagamenti successivi.",
    "contracts": [0,1,2,3,4,5,6,7,8,9,10,11,12,13,14,15,16,17,18,19,20,21,22,23,24,25,26,27,28,29,30,31,32,33,34,35,36,37]
  },
  {
    "path": "tutorials/come-creare-moduli-iscrizione-personalizzati.mdx",
    "id": "visualizzare-un-anteprima-del-modulo-d-iscrizione-digitale",
    "title": "Visualizzare un'anteprima del modulo d'iscrizione digitale",
    "status": "pending",
    "reason": "Richiede la prova browser reale di questa sezione.",
    "contracts": [0,1,2,3,4,5,6,7,8,9,10,11,12,13,14,15,16,17,18,19,20,21,22,23,24,25,26,27,28,29,30,31,32,33,34,35,36,37]
  },
  {
    "path": "tutorials/come-creare-moduli-iscrizione-personalizzati.mdx",
    "id": "personalizzare-il-modulo-d-iscrizione",
    "title": "Personalizzare il modulo d'iscrizione",
    "status": "pending",
    "reason": "Richiede la prova browser reale di questa sezione.",
    "contracts": [0,1,2,3,4,5,6,7,8,9,10,11,12,13,14,15,16,17,18,19,20,21,22,23,24,25,26,27,28,29,30,31,32,33,34,35,36,37]
  },
  {
    "path": "tutorials/come-creare-moduli-iscrizione-personalizzati.mdx",
    "id": "sezioni-del-modulo-d-iscrizione",
    "title": "Sezioni del modulo d'iscrizione",
    "status": "pending",
    "reason": "Richiede la prova browser reale di questa sezione.",
    "contracts": [0,1,2,3,4,5,6,7,8,9,10,11,12,13,14,15,16,17,18,19,20,21,22,23,24,25,26,27,28,29,30,31,32,33,34,35,36,37]
  },
  {
    "path": "tutorials/come-creare-moduli-iscrizione-personalizzati.mdx",
    "id": "campi-aggiuntivi",
    "title": "Campi aggiuntivi",
    "status": "pending",
    "reason": "Richiede la prova browser reale di questa sezione.",
    "contracts": [0,1,2,3,4,5,6,7,8,9,10,11,12,13,14,15,16,17,18,19,20,21,22,23,24,25,26,27,28,29,30,31,32,33,34,35,36,37]
  },
  {
    "path": "tutorials/come-creare-moduli-iscrizione-personalizzati.mdx",
    "id": "creare-un-modulo-completamente-personalizzato",
    "title": "Creare un modulo completamente personalizzato",
    "status": "pending",
    "reason": "Manca una prova browser e PDF dedicata ai modelli dell’Archivio.",
    "contracts": [0,1,2,3,4,5,6,7,8,9,10,11,12,13,14,15,16,17,18,19,20,21,22,23,24,25,26,27,28,29,30,31,32,33,34,35,36,37]
  },
  {
    "path": "tutorials/come-creare-moduli-iscrizione-personalizzati.mdx",
    "id": "come-assegnare-un-modulo-personalizzato",
    "title": "Come assegnare un modulo personalizzato?",
    "status": "pending",
    "reason": "Generazione del PDF, contenuto finale e associazione alla persona non dimostrati.",
    "contracts": [0,1,2,3,4,5,6,7,8,9,10,11,12,13,14,15,16,17,18,19,20,21,22,23,24,25,26,27,28,29,30,31,32,33,34,35,36,37]
  },
  {
    "path": "tutorials/come-creare-moduli-iscrizione-personalizzati.mdx",
    "id": "conclusione",
    "title": "Conclusione",
    "status": "pending",
    "reason": "Il riepilogo comprende varianti ancora da verificare.",
    "contracts": [0,1,2,3,4,5,6,7,8,9,10,11,12,13,14,15,16,17,18,19,20,21,22,23,24,25,26,27,28,29,30,31,32,33,34,35,36,37]
  },
  {
    "path": "faq/come-condividere-il-link-iscrizioni.mdx",
    "id": "condividere-il-link-per-le-iscrizioni",
    "title": "Condividere il link per le iscrizioni",
    "status": "pending",
    "reason": "Richiede la prova browser reale di questa sezione.",
    "contracts": [0,1,2,3,4,5,6,7,8,9,10,11,12,13,14,15,16,17,18,19,20,21,22,23,24,25,26,27,28,29,30,31,32,33,34,35,36,37]
  },
  {
    "path": "faq/come-condividere-il-link-iscrizioni.mdx",
    "id": "dove-trovo-il-link-di-iscrizione",
    "title": "Dove trovo il link di iscrizione?",
    "status": "pending",
    "reason": "Richiede la prova browser reale di questa sezione.",
    "contracts": [0,1,2,3,4,5,6,7,8,9,10,11,12,13,14,15,16,17,18,19,20,21,22,23,24,25,26,27,28,29,30,31,32,33,34,35,36,37]
  },
  {
    "path": "faq/come-condividere-il-link-iscrizioni.mdx",
    "id": "modalita-di-condivisione",
    "title": "Modalità di condivisione",
    "status": "pending",
    "reason": "Richiede la prova browser reale di questa sezione.",
    "contracts": [0,1,2,3,4,5,6,7,8,9,10,11,12,13,14,15,16,17,18,19,20,21,22,23,24,25,26,27,28,29,30,31,32,33,34,35,36,37]
  },
  {
    "path": "faq/come-condividere-il-link-iscrizioni.mdx",
    "id": "1-copia-il-link",
    "title": "1. Copia il link",
    "status": "pending",
    "reason": "Richiede la prova browser reale di questa sezione.",
    "contracts": [0,1,2,3,4,5,6,7,8,9,10,11,12,13,14,15,16,17,18,19,20,21,22,23,24,25,26,27,28,29,30,31,32,33,34,35,36,37]
  },
  {
    "path": "faq/come-condividere-il-link-iscrizioni.mdx",
    "id": "2-whatsapp",
    "title": "2. WhatsApp",
    "status": "needs_external_verification",
    "reason": "Servizio WhatsApp, invio e consegna non esercitati.",
    "contracts": [0,1,2,3,4,5,6,7,8,9,10,11,12,13,14,15,16,17,18,19,20,21,22,23,24,25,26,27,28,29,30,31,32,33,34,35,36,37]
  },
  {
    "path": "faq/come-condividere-il-link-iscrizioni.mdx",
    "id": "3-email",
    "title": "3. Email",
    "status": "needs_external_verification",
    "reason": "Client email, destinatari effettivi, invio e consegna non esercitati.",
    "contracts": [0,1,2,3,4,5,6,7,8,9,10,11,12,13,14,15,16,17,18,19,20,21,22,23,24,25,26,27,28,29,30,31,32,33,34,35,36,37]
  },
  {
    "path": "faq/come-condividere-il-link-iscrizioni.mdx",
    "id": "4-qr-code",
    "title": "4. QR Code",
    "status": "pending",
    "reason": "Mancano stampa e scansione reali; il download diretto come immagine descritto nel vecchio testo non è dimostrato.",
    "contracts": [0,1,2,3,4,5,6,7,8,9,10,11,12,13,14,15,16,17,18,19,20,21,22,23,24,25,26,27,28,29,30,31,32,33,34,35,36,37]
  },
  {
    "path": "faq/come-condividere-il-link-iscrizioni.mdx",
    "id": "cosa-vede-chi-apre-il-link",
    "title": "Cosa vede chi apre il link?",
    "status": "pending",
    "reason": "Richiede la prova browser reale di questa sezione.",
    "contracts": [0,1,2,3,4,5,6,7,8,9,10,11,12,13,14,15,16,17,18,19,20,21,22,23,24,25,26,27,28,29,30,31,32,33,34,35,36,37]
  }
];
export function registrationFormsEditorialContracts() {
    return editorialDescriptors("docs/manuale/registration-forms-recipes.mjs", sections, contracts, reviewed);
}
