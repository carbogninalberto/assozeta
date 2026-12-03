// Implementation contracts only. User-facing prose is maintained in Bakney/manuale MDX.
import {editorialDescriptors, referenceDescriptors} from './evidence-contracts.mjs';
const reviewed = {
  "UI/src/components/Sidebar.svelte": "261e159d3c922f77a6ab19e5b04cdbdeae4ca09c70f1c0abbf4815b8a51be571",
  "UI/src/routes.js": "65c76943b3751fb41201069b7c74d16ef31ca9fc28c86f45c2081fd3fe8876b4",
  "UI/src/utils/Permissions.js": "bf5966b4e5f67d53a7e59e84433e144bfeb5cbbea8a1842f13c10376f8405644",
  "UI/src/routes/association/Members/MembersList.svelte": "3e2e8fb0c9700f7196ee5a31f679c61165470a658f6ec22a153962597a2bda83",
  "UI/src/routes/association/Members/detail/DetailDrawer.svelte": "27863e56e04a266fa1184d72397972b66de35c1e9d097fc9bab29dfe0b493f18",
  "UI/src/routes/association/Members/detail/Detail.svelte": "f7b31cc364221cb6c1acff533dec9ea286a926bbc0fc6a70075e4b5593874bb6",
  "UI/src/routes/association/Members/detail/sections/Info.svelte": "720d401c86e498d7efdba75321ce399fe2788033cf453690b3c6bf6869d5cff7",
  "BE/application/views/subscriptions_views.py": "882a1bfcb33989a44c0105fc719779c103fa8d8d828c9772362615afff06ce8d",
  "BE/application/services/subscription_service.py": "dabb1369f276602e5f95694843c61c94e63b947133b908d3edcb7d77fec01d82",
  "BE/application/serializers/subscriptions_serializers.py": "d9c65d2c205e9b39bbc242564c1f7fb090550c3c0da09fb3364e7a983903748f",
  "BE/application/models/subscriptions_models.py": "64b1bd5c2f57d2b24cf2601bcc96b577ae00172466c0352e6e2ff08a1c5ca6ed",
  "BE/application/permissions_registry.py": "d6f30e78c76ea081c5c16331ae0f53b6e9051a04dc8faee2e263c81366e28a9b",
  "UI/src/routes/association/Members/detail/sections/Medical.svelte": "348b6e02ea17cdf8dfab79f9088dfa2b07ca61993bb737c690cdea421655f4fc",
  "UI/src/routes/association/Members/detail/sections/modals/AddMedicalCertificate.svelte": "ad2c15c11b74e10f5096658918dfb08cac1de92726dab5bfe353f58fe25bca72",
  "UI/src/routes/association/Members/detail/sections/modals/medicalCertificateUpload.js": "6921beb40609689445b90f30ae49c4b3c50fbc35176038d180cbba7a05842a5e"
};
const contracts = [
  ["UI/src/components/Sidebar.svelte","<span class=\"menu-text\">Organizzazione</span>",50],
  ["UI/src/routes.js","'/members/list':",18],
  ["UI/src/utils/Permissions.js","export const canPerformAction",30],
  ["UI/src/routes/association/Members/MembersList.svelte","let basicDrawer = new DetailDrawer({",20],
  ["UI/src/routes/association/Members/detail/DetailDrawer.svelte","<BasicDrawer",7],
  ["UI/src/routes/association/Members/detail/Detail.svelte","function switchTab(tab)",42],
  ["UI/src/routes/association/Members/detail/Detail.svelte","class=\"nav nav-tabs",122],
  ["UI/src/routes/association/Members/detail/sections/Info.svelte","function updateInfo()",93],
  ["UI/src/routes/association/Members/detail/sections/Info.svelte","subscription_number: {",12],
  ["UI/src/routes/association/Members/detail/sections/Info.svelte","canPerformAction('association.members.update')",12],
  ["UI/src/routes/association/Members/detail/sections/Info.svelte","Informazioni Iscrizione",213],
  ["BE/application/views/subscriptions_views.py","def subscription_update(request, uid):",49],
  ["BE/application/services/subscription_service.py","def update_subscription(subscription, data):",46],
  ["BE/application/serializers/subscriptions_serializers.py","class SubscriptionInfoSerializer(",43],
  ["BE/application/models/subscriptions_models.py","subscription_number =",14],
  ["BE/application/permissions_registry.py","'subscription/*/update'",14],
  ["UI/src/routes/association/Members/detail/sections/Medical.svelte","async function updateCertificateSettings(e)",23],
  ["UI/src/routes/association/Members/detail/sections/Medical.svelte","Informazioni certificato medico",151],
  ["UI/src/routes/association/Members/detail/sections/Medical.svelte","Nuovo Certificato",9],
  ["UI/src/routes/association/Members/detail/sections/modals/AddMedicalCertificate.svelte","async function handleSubmit(e)",47],
  ["UI/src/routes/association/Members/detail/sections/modals/AddMedicalCertificate.svelte","async function receiveFile(file)",50],
  ["UI/src/routes/association/Members/detail/sections/modals/AddMedicalCertificate.svelte","async function initializeDropzone(",34],
  ["UI/src/routes/association/Members/detail/sections/modals/AddMedicalCertificate.svelte","Trascina o premi per caricare",75],
  ["UI/src/routes/association/Members/detail/sections/modals/medicalCertificateUpload.js","export function validateCertificateFile(file)",9],
  ["UI/src/routes/association/Members/detail/sections/modals/medicalCertificateUpload.js","export async function uploadCertificate(",10],
  ["BE/application/services/subscription_service.py","def upload_medical_certificate(",48],
  ["BE/application/services/subscription_service.py","def attach_certificate_to_subscription(",33],
  ["BE/application/views/subscriptions_views.py","def subscription_medical_certificate_upload(",45],
  ["BE/application/views/subscriptions_views.py","def subscription_medical_certificate_set_certificate_expiration(",93],
  ["BE/application/views/subscriptions_views.py","def subscription_medical_certificate_edit(",27],
  ["BE/application/permissions_registry.py","'subscription/*/medical-certificate/upload'",5]
];
const sections = [
  {
    "path": "docs/libro-soci.mdx",
    "id": "anagrafica-smart",
    "title": "Anagrafica Smart",
    "status": "pending",
    "reason": "Editorial draft metadata only; implementation and workflow proof remain required.",
    "contracts": [0,1,2,3,4,5,6,7,8,9,10,11,12,13,14,15]
  },
  {
    "path": "tutorials/come-gestire-certificati-medici.mdx",
    "id": "dal-profilo-dell-atleta",
    "title": "Dal profilo dell'atleta",
    "status": "pending",
    "reason": "Editorial draft metadata only; implementation and workflow proof remain required.",
    "contracts": [0,1,2,3,4,5,6,7,8,9,10,11,12,13,14,15,16,17,18,19,20,21,22,23,24,25,26,27,28,29,30]
  },
  {
    "path": "tutorials/come-gestire-certificati-medici.mdx",
    "id": "impostare-la-data-di-scadenza",
    "title": "Impostare la data di scadenza",
    "status": "pending",
    "reason": "Editorial draft metadata only; implementation and workflow proof remain required.",
    "contracts": [0,1,2,3,4,5,6,7,8,9,10,11,12,13,14,15,16,17,18,19,20,21,22,23,24,25,26,27,28,29,30]
  },
  {
    "path": "tutorials/come-gestire-certificati-medici.mdx",
    "id": "tieni-traccia-dei-certificati-agonistici",
    "title": "Tieni traccia dei certificati agonistici",
    "status": "pending",
    "reason": "Editorial draft metadata only; implementation and workflow proof remain required.",
    "contracts": [0,1,2,3,4,5,6,7,8,9,10,11,12,13,14,15,16,17,18,19,20,21,22,23,24,25,26,27,28,29,30]
  },
  {
    "path": "tutorials/come-gestire-certificati-medici.mdx",
    "id": "consigli-per-una-gestione-efficiente",
    "title": "Consigli per una gestione efficiente",
    "status": "pending",
    "reason": "Editorial draft metadata only; implementation and workflow proof remain required.",
    "contracts": [0,1,2,3,4,5,6,7,8,9,10,11,12,13,14,15,16,17,18,19,20,21,22,23,24,25,26,27,28,29,30]
  }
];
export function profileEditorialContracts() {
    return editorialDescriptors("docs/manuale/profile-recipes.mjs", sections, contracts, reviewed);
}
