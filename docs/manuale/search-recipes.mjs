// Implementation contracts only. User-facing prose is maintained in Bakney/manuale MDX.
import {editorialDescriptors, referenceDescriptors} from './evidence-contracts.mjs';
const reviewed = {
  "UI/src/components/Sidebar.svelte": "261e159d3c922f77a6ab19e5b04cdbdeae4ca09c70f1c0abbf4815b8a51be571",
  "UI/src/routes.js": "65c76943b3751fb41201069b7c74d16ef31ca9fc28c86f45c2081fd3fe8876b4",
  "UI/src/utils/Permissions.js": "bf5966b4e5f67d53a7e59e84433e144bfeb5cbbea8a1842f13c10376f8405644",
  "UI/src/routes/association/Members/MembersList.svelte": "3e2e8fb0c9700f7196ee5a31f679c61165470a658f6ec22a153962597a2bda83",
  "UI/src/store/stores.js": "9aaf9d9ef17cc2187bf76144fd9e8808f7fc801cbcb3bd41fdd991cc5a211ac8",
  "BE/application/views/subscriptions_views.py": "882a1bfcb33989a44c0105fc719779c103fa8d8d828c9772362615afff06ce8d",
  "BE/application/utils/subscriptions_utils.py": "734ec0bd6402e80294908f7180eb2c17cadcf168a65fa3c635a9d704b29cfa7b",
  "BE/application/models/subscriptions_models.py": "348705bf0908ccd489167eb26c4975dc51ddfd77d82d7699f7cc1dbf69c17c7c",
  "BE/application/permissions_registry.py": "d6f30e78c76ea081c5c16331ae0f53b6e9051a04dc8faee2e263c81366e28a9b"
};
const contracts = [
  ["UI/src/components/Sidebar.svelte","<span class=\"menu-text\">Organizzazione</span>",50],
  ["UI/src/routes.js","'/members/list':",18],
  ["UI/src/utils/Permissions.js","export const canPerformAction",30],
  ["UI/src/routes/association/Members/MembersList.svelte","function scheduleSearch()",12],
  ["UI/src/routes/association/Members/MembersList.svelte","bind:value={$subscriptionListFilter.generalSearch}",32],
  ["UI/src/store/stores.js","export const subscriptionListFilterDatatable",22],
  ["BE/application/views/subscriptions_views.py","def subscription_list(request):",65],
  ["BE/application/views/subscriptions_views.py","def _apply_search_filter(",46],
  ["BE/application/utils/subscriptions_utils.py","def smart_search(",24],
  ["BE/application/utils/subscriptions_utils.py","def sqlite_search(",82],
  ["BE/application/models/subscriptions_models.py","class Subscription(",65],
  ["BE/application/permissions_registry.py","('GET', 'subscription/list')",8]
];
const sections = [
  {
    "path": "docs/libro-soci.mdx",
    "id": "introduzione",
    "title": "Introduzione",
    "status": "pending",
    "reason": "Editorial draft metadata only; implementation and workflow proof remain required.",
    "contracts": [0,1,2,3,4,5,6,7,8,9,10,11]
  },
  {
    "path": "faq/come-usare-ricerca-filtri-atleti.mdx",
    "id": "la-barra-di-ricerca",
    "title": "La barra di ricerca",
    "status": "pending",
    "reason": "Editorial draft metadata only; implementation and workflow proof remain required.",
    "contracts": [0,1,2,3,4,5,6,7,8,9,10,11]
  }
];
export function searchEditorialContracts() {
    return editorialDescriptors("docs/manuale/search-recipes.mjs", sections, contracts, reviewed);
}
