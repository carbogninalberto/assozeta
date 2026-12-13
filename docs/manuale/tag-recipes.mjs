// Implementation contracts only. User-facing prose is maintained in Bakney/manuale MDX.
import {editorialDescriptors, referenceDescriptors} from './evidence-contracts.mjs';
const reviewed = {
  "UI/src/components/Sidebar.svelte": "3c24f0a6205fb5357968596fc99ada3c18063c85b4a0eaec6a470e7c4ebd2049",
  "UI/src/routes.js": "86f19b908aa1cd2081c1e90114146f04537b5275e222c5176a07f14ee2ea6955",
  "UI/src/utils/Permissions.js": "bf5966b4e5f67d53a7e59e84433e144bfeb5cbbea8a1842f13c10376f8405644",
  "UI/src/routes/association/Members/MembersList.svelte": "3e2e8fb0c9700f7196ee5a31f679c61165470a658f6ec22a153962597a2bda83",
  "UI/src/components/tables/BKNDatatable.svelte": "a236f1526b3033905925d3354b4361907c2f3e96699efc1e59cc1e927c6b9692",
  "BE/application/views/subscriptions_views.py": "882a1bfcb33989a44c0105fc719779c103fa8d8d828c9772362615afff06ce8d",
  "BE/application/services/subscription_service.py": "dabb1369f276602e5f95694843c61c94e63b947133b908d3edcb7d77fec01d82",
  "BE/application/models/subscriptions_models.py": "64b1bd5c2f57d2b24cf2601bcc96b577ae00172466c0352e6e2ff08a1c5ca6ed",
  "BE/application/permissions_registry.py": "af2fb29bb7825559c5650e3a7107034fd3d7892327bbee179f01dd9eb2b043a9",
  "BE/application/urls.py": "d9633041f603058e20d53887b787c83a2239406a21e6dcd87acc30a59a63838c"
};
const contracts = [
  ["UI/src/components/Sidebar.svelte","<span class=\"menu-text\">Organizzazione</span>",50],
  ["UI/src/routes.js","'/members/list':",18],
  ["UI/src/utils/Permissions.js","export const canPerformAction",30],
  ["UI/src/routes/association/Members/MembersList.svelte","async function createTag()",25],
  ["UI/src/routes/association/Members/MembersList.svelte","async function assignTag()",110],
  ["UI/src/components/tables/BKNDatatable.svelte","data-row={rowIndex}",50],
  ["BE/application/views/subscriptions_views.py","def subscription_tags_add(",25],
  ["BE/application/views/subscriptions_views.py","def subscription_tags_assign(",20],
  ["BE/application/views/subscriptions_views.py","def subscription_tags_unassign(",20],
  ["BE/application/services/subscription_service.py","def create_tag(",28],
  ["BE/application/services/subscription_service.py","def assign_tag_to_subscription(",42],
  ["BE/application/services/subscription_service.py","def unassign_tag_from_subscription(",40],
  ["BE/application/models/subscriptions_models.py","class Tags(",18],
  ["BE/application/permissions_registry.py","'subscription/tags/add'",6],
  ["BE/application/urls.py","path(r'subscription/tags/list'",6]
];
const sections = [
  {
    "path": "tutorials/come-assegnare-i-tag-agli-atleti.mdx",
    "id": "indice",
    "title": "Indice",
    "status": "pending",
    "reason": "Editorial draft metadata only; implementation and workflow proof remain required.",
    "contracts": [0,1,2,3,4,5,6,7,8,9,10,11,12,13,14]
  },
  {
    "path": "tutorials/come-assegnare-i-tag-agli-atleti.mdx",
    "id": "creare-un-nuovo-tag",
    "title": "Creare un nuovo tag",
    "status": "pending",
    "reason": "Editorial draft metadata only; implementation and workflow proof remain required.",
    "contracts": [0,1,2,3,4,5,6,7,8,9,10,11,12,13,14]
  },
  {
    "path": "tutorials/come-assegnare-i-tag-agli-atleti.mdx",
    "id": "seleziona-gli-atleti",
    "title": "Seleziona gli atleti",
    "status": "pending",
    "reason": "Editorial draft metadata only; implementation and workflow proof remain required.",
    "contracts": [0,1,2,3,4,5,6,7,8,9,10,11,12,13,14]
  },
  {
    "path": "tutorials/come-assegnare-i-tag-agli-atleti.mdx",
    "id": "assegna-tag",
    "title": "Assegna Tag",
    "status": "pending",
    "reason": "Editorial draft metadata only; implementation and workflow proof remain required.",
    "contracts": [0,1,2,3,4,5,6,7,8,9,10,11,12,13,14]
  },
  {
    "path": "tutorials/come-assegnare-i-tag-agli-atleti.mdx",
    "id": "modificare-e-o-eliminare-uno-o-piu-tag",
    "title": "Modificare e/o eliminare uno o più tag",
    "status": "pending",
    "reason": "Editorial draft metadata only; implementation and workflow proof remain required.",
    "contracts": [0,1,2,3,4,5,6,7,8,9,10,11,12,13,14]
  }
];
export function tagEditorialContracts() {
    return editorialDescriptors("docs/manuale/tag-recipes.mjs", sections, contracts, reviewed);
}
