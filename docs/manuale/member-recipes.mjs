// Implementation contracts only. User-facing prose is maintained in Bakney/manuale MDX.
// Add-member re-reviewed for the tax code: steps, generated code, signature, documents,
// summary and save are unchanged; step 2 rejects an invalid tax code with a message under
// the field and offers the "no Italian tax code" option.
import {editorialDescriptors, referenceDescriptors} from './evidence-contracts.mjs';
const reviewed = {
  "UI/src/components/Sidebar.svelte": "261e159d3c922f77a6ab19e5b04cdbdeae4ca09c70f1c0abbf4815b8a51be571",
  "UI/src/routes.js": "65c76943b3751fb41201069b7c74d16ef31ca9fc28c86f45c2081fd3fe8876b4",
  "UI/src/utils/Permissions.js": "bf5966b4e5f67d53a7e59e84433e144bfeb5cbbea8a1842f13c10376f8405644",
  "UI/src/utils/enumUtils.js": "75b14f5fad15f456e7ad15ae691978698c5ef973bfb1ead9105c48fe815dd811",
  "UI/src/routes/association/Members/MembersList.svelte": "3e2e8fb0c9700f7196ee5a31f679c61165470a658f6ec22a153962597a2bda83",
  "UI/src/routes/association/Members/add/AddMember.svelte": "5bc111d7386079a1467a38c7941a00d85a748f509cc771ae0107cba72725f82a",
  "UI/src/routes/association/Members/add/sections/Section1.svelte": "f4c6741669d9daeea510dc527de7609a7d8b77b131b5294f89c469140e16d7ca",
  "UI/src/routes/association/Members/add/sections/Section2.svelte": "be8543dcc3e00e9d4edd9451cc6eebcdebb2cd60910f5ef432d961f9358ffb92",
  "UI/src/components/buttons/GenerateTaxCodeButton.svelte": "33f82155959bcf75680bc409ebffec15f4400f39e62f803e864d3111dcf580c0",
  "UI/src/routes/association/Members/add/sections/Section3.svelte": "432de3a3765b310628f44046a3848f7a14ba8c066670d5530474bdf09993e323",
  "UI/src/components/signature/SmoothSignature.svelte": "c451cf360e2c9bc68340407e1169ce3b6f91d07ae364932e7fe5253c354e4ff6",
  "UI/src/routes/association/Members/add/sections/Section4.svelte": "645c70a5c555ba94b378df755549fa8455d6e4ee64fbb1cb108a3ffad3da5863",
  "UI/src/routes/association/Members/add/sections/Section6.svelte": "97c429b3fe14f919e8c877251eb7bd9d794afdf0da88b61c74758ddace4d5a46",
  "BE/application/views/subscriptions_views.py": "882a1bfcb33989a44c0105fc719779c103fa8d8d828c9772362615afff06ce8d",
  "BE/application/utils/subscriptions_utils.py": "734ec0bd6402e80294908f7180eb2c17cadcf168a65fa3c635a9d704b29cfa7b",
  "BE/application/serializers/subscriptions_serializers.py": "19b0a153b95d3d82599820ce3d41ecc4e9ab73e335a7924c389203b1a3ee4904",
  "BE/application/models/subscriptions_models.py": "348705bf0908ccd489167eb26c4975dc51ddfd77d82d7699f7cc1dbf69c17c7c",
  "BE/application/permissions_registry.py": "d6f30e78c76ea081c5c16331ae0f53b6e9051a04dc8faee2e263c81366e28a9b",
  "UI/src/components/buttons/ApproveButton.svelte": "4531bd12ab2764ec6069c516c8797660122deea749f26516ea0851dad58f4f0f",
  "UI/src/routes/accounting/payment/PaymentList.svelte": "af2fa84c061ce9d1432055c00e8e4fd50c1fee04d94e621e50129fa39a034ea1",
  "BE/application/views/payment_views.py": "7d63fd98c253499dbb7d2be9026f1fd2921f89518e7aa854713e29642d88afae",
  "BE/application/signals.py": "a14dd1d21a83573a8d2da26ca6da76c2c090d6bc419b51d593a7ead1012d2ff1"
};
const contracts = [
  ["UI/src/components/Sidebar.svelte","<span class=\"menu-text\">Organizzazione</span>",50],
  ["UI/src/routes.js","'/members/add':",18],
  ["UI/src/utils/Permissions.js","export const canPerformAction",30],
  ["UI/src/utils/enumUtils.js","export const MembersListType",18],
  ["UI/src/routes/association/Members/MembersList.svelte","canPerformAction('association.members.create')",12],
  ["UI/src/routes/association/Members/add/AddMember.svelte","newUserAccount.set({",55],
  ["UI/src/routes/association/Members/add/AddMember.svelte","text: 'Hai inserito i dati corretti?",33],
  ["UI/src/routes/association/Members/add/sections/Section1.svelte","Informazioni del Profilo",257],
  ["UI/src/routes/association/Members/add/sections/Section2.svelte","Inserisci le informazioni dell'Associato",182],
  ["UI/src/components/buttons/GenerateTaxCodeButton.svelte","async function calculateTaxCode()",29],
  ["UI/src/routes/association/Members/add/sections/Section3.svelte","Firma del documento",65],
  ["UI/src/components/signature/SmoothSignature.svelte","toDataURL(",20],
  ["UI/src/routes/association/Members/add/sections/Section4.svelte","Certificato Medico",63],
  ["UI/src/routes/association/Members/add/sections/Section6.svelte","Controlla le Informazioni",260],
  ["BE/application/views/subscriptions_views.py","def subscription_add(request):",46],
  ["BE/application/views/subscriptions_views.py","def subscription_calculate_tax_code(request):",35],
  ["BE/application/utils/subscriptions_utils.py","def _create_subscription_impl(",520],
  ["BE/application/serializers/subscriptions_serializers.py","class SubscriptionOptimizedSerializer(",220],
  ["BE/application/models/subscriptions_models.py","class Subscription(",65],
  ["BE/application/permissions_registry.py","'subscription/add'",10],
  ["UI/src/routes.js","'/members/list':",18],
  ["UI/src/routes/association/Members/MembersList.svelte","const statusTextDictionary =",9],
  ["UI/src/routes/association/Members/MembersList.svelte","let disableApproval =",35],
  ["UI/src/routes/association/Members/MembersList.svelte","window.acceptSubscription =",66],
  ["UI/src/components/buttons/ApproveButton.svelte","export let disabled =",31],
  ["UI/src/routes/accounting/payment/PaymentList.svelte","window.markAsPaid =",111],
  ["BE/application/views/subscriptions_views.py","def subscription_approve(request, uid):",39],
  ["BE/application/views/payment_views.py","def payment_list(",69],
  ["BE/application/signals.py","def subscription_approved_callback(",11],
  ["BE/application/permissions_registry.py","'subscription/*/approve'",8]
];
const sections = [
  {
    "path": "faq/come-si-crea-un-socio.mdx",
    "id": "creare-un-socio-socio-tesserato-o-tesserato",
    "title": "Creare un socio, socio tesserato o tesserato",
    "status": "pending",
    "reason": "Editorial draft metadata only; implementation and workflow proof remain required.",
    "contracts": [0,1,2,3,4,5,6,7,8,9,10,11,12,13,14,15,16,17,18,19]
  },
  {
    "path": "docs/libro-soci.mdx",
    "id": "aggiungi-un-socio",
    "title": "Aggiungi un Socio",
    "status": "pending",
    "reason": "Editorial draft metadata only; implementation and workflow proof remain required.",
    "contracts": [0,1,2,3,4,5,6,7,8,9,10,11,12,13,14,15,16,17,18,19]
  },
  {
    "path": "docs/libro-soci.mdx",
    "id": "1-informazioni-profilo",
    "title": "1. Informazioni Profilo",
    "status": "pending",
    "reason": "Editorial draft metadata only; implementation and workflow proof remain required.",
    "contracts": [0,1,2,3,4,5,6,7,8,9,10,11,12,13,14,15,16,17,18,19]
  },
  {
    "path": "docs/libro-soci.mdx",
    "id": "2-informazioni-anagrafiche",
    "title": "2. Informazioni Anagrafiche",
    "status": "pending",
    "reason": "Editorial draft metadata only; implementation and workflow proof remain required.",
    "contracts": [0,1,2,3,4,5,6,7,8,9,10,11,12,13,14,15,16,17,18,19]
  },
  {
    "path": "docs/libro-soci.mdx",
    "id": "3-firma-del-documento",
    "title": "3. Firma del Documento",
    "status": "pending",
    "reason": "Editorial draft metadata only; implementation and workflow proof remain required.",
    "contracts": [0,1,2,3,4,5,6,7,8,9,10,11,12,13,14,15,16,17,18,19]
  },
  {
    "path": "docs/libro-soci.mdx",
    "id": "4-certificato-medico",
    "title": "4. Certificato Medico",
    "status": "pending",
    "reason": "Editorial draft metadata only; implementation and workflow proof remain required.",
    "contracts": [0,1,2,3,4,5,6,7,8,9,10,11,12,13,14,15,16,17,18,19]
  },
  {
    "path": "docs/libro-soci.mdx",
    "id": "5-riepilogo-e-creazione",
    "title": "5. Riepilogo e Creazione",
    "status": "pending",
    "reason": "Editorial draft metadata only; implementation and workflow proof remain required.",
    "contracts": [0,1,2,3,4,5,6,7,8,9,10,11,12,13,14,15,16,17,18,19]
  },
  {
    "path": "faq/come-calcolare-generare-codici-fiscali.mdx",
    "id": "come-funziona",
    "title": "Come funziona",
    "status": "pending",
    "reason": "Editorial draft metadata only; implementation and workflow proof remain required.",
    "contracts": [0,1,2,3,4,5,6,7,8,9,10,11,12,13,14,15,16,17,18,19]
  },
  {
    "path": "docs/libro-soci.mdx",
    "id": "ciclo-di-vita-dell-iscrizione",
    "title": "Ciclo di vita dell'iscrizione",
    "status": "pending",
    "reason": "Editorial draft metadata only; implementation and workflow proof remain required.",
    "contracts": [0,20,2,21,22,23,24,25,26,18,17,27,28,29]
  }
];
export function memberEditorialContracts() {
    return editorialDescriptors("docs/manuale/member-recipes.mjs", sections, contracts, reviewed);
}
