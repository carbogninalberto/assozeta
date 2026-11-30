// Implementation contracts only. User-facing prose is maintained in Bakney/manuale MDX.
// Public form Anagrafica re-reviewed: the overview claims are unchanged; only tax code
// validation and the "no Italian tax code" option changed.
import {editorialDescriptors, referenceDescriptors} from './evidence-contracts.mjs';
const reviewed = {
  "UI/src/App.svelte": "03b7e1382c2dbee5ffc18e0175c2fff4873c5f72948e4325ade0397954dd5b6a",
  "UI/src/components/Header.svelte": "0273165f624534e66e53888c62f7f405f5efd0f1cd85bc65664ffb214f88e972",
  "UI/src/routes.js": "65c76943b3751fb41201069b7c74d16ef31ca9fc28c86f45c2081fd3fe8876b4",
  "UI/src/components/Sidebar.svelte": "261e159d3c922f77a6ab19e5b04cdbdeae4ca09c70f1c0abbf4815b8a51be571",
  "UI/src/routes/manuale/Manuale.svelte": "e6981a17b7bef6bf32a798f5d469d9acdfa78ea9eff9b8bb081e649f51138b7d",
  "UI/src/routes/manuale/ManualContent.svelte": "b3d31df4c3d47770c335078e7edd89026b423e2ccdd160b767cb3f8d885e84c8",
  "UI/src/routes/manuale/manualPresentation.js": "c52433eb377246d5e3a05093b78af3b8c1197ab0751b062e7644835c99cf63f4",
  "BE/application/manuale/views.py": "8a4488bcb6b2faa28cb025910b26dbda527440e2054ff6e49be7c28ca12d233d",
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
  "UI/src/components/modals/ShareModuleSubscriptionLink.svelte": "999bf9e16be7b8389a0181cd7f5c45f383dcb9c690925b653b9bf7d3333261ea",
  "UI/src/routes/association/Members/subscription/share/link-share-header.svelte": "384f60f3b95d3d1acaecf7ede4d2d01d9d29763740a31c84d0c87994a1a30246",
  "UI/src/routes/subscribe/Subscribe.svelte": "0f641909fcb888ca034290f6f781e8ff459851ab9731d9f091322edb790a4502",
  "UI/src/routes/subscribe/wizard/Step0.svelte": "6219f8340109f6637059137a679d7e73d272b95a61893a0e2aa2f58d071064a9",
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
  "UI/src/routes/profile/sections/Settings.svelte": "179d468f2f29f59162d9b722a0e4ee376cad5a633e6d53cbafd55b84594fac7f",
  "UI/src/routes/association/archive/TemplatesList.svelte": "2fb5b32a1326a36787f24bca61ad8a456f420c90742d8da30938fa3d72d6f173",
  "UI/src/routes/association/archive/detail/partials/template-form.svelte": "83348b084cf65b145bbd366c0f388abe6cdb8156064e07708346dc72d6141cad",
  "UI/src/routes/association/Members/detail/sections/Cloud.svelte": "dc79dccd5dd5c90a20903493c5483d8cb84eab327f33fc7ee3f47512e46d8896",
  "UI/src/routes/association/archive/modals/GenerateFromTemplateModal.svelte": "d68a581779ef24b65f2ed0afa0de99ee880079d1b7a6cab218f05b5dfa064c81",
  "BE/application/views/archive_views.py": "4507583ea5811c7a0287ea0e83456f6a5b1707efe38bb950cedb23a0efcfae96",
  "BE/docmanager/views/printing_views.py": "2986b9d21dbbc85f46d779880e692f700f421136d597a41f16d9cf6f64343e26"
};
const contracts = [
  ["UI/src/App.svelte","{:else if isManualPage}",20],
  ["UI/src/components/Header.svelte","{#if $role !== 'athlete' && $manualEnabled}",19],
  ["UI/src/routes.js","'/manuale':",13],
  ["UI/src/components/Sidebar.svelte","{#if $manualEnabled}",18],
  ["UI/src/routes/manuale/Manuale.svelte","async function load()",40],
  ["UI/src/routes/manuale/ManualContent.svelte","part.kind === 'cards'",22],
  ["UI/src/routes/manuale/manualPresentation.js","export function manualLinkUrl(",22],
  ["BE/application/manuale/views.py","def manual_sections(",65],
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
    "path": "docs/introduzione.mdx",
    "id": "cosa-desideri-approfondire",
    "title": "Cosa desideri approfondire?",
    "status": "pending",
    "reason": "Editorial draft metadata only; implementation and workflow proof remain required.",
    "contracts": [0,1,2,3,4,5,6,7]
  },
  {
    "path": "docs/introduzione.mdx",
    "id": "manuale",
    "title": "Manuale",
    "status": "pending",
    "reason": "Editorial draft metadata only; implementation and workflow proof remain required.",
    "contracts": [0,1,2,3,4,5,6,7]
  },
  {
    "path": "docs/introduzione.mdx",
    "id": "per-iniziare",
    "title": "Per iniziare",
    "status": "pending",
    "reason": "The initial registration-template setup requires its passed real workflow before procedural publication.",
    "contracts": [0,1,2,3,4,5,6,7,8,9,10,11,12,13,14,15,16,17,18,19,20,21,22,23,24,25,26,27,28,29,30,31,32,33,34,35,36,37,38,39,40,41,42,43,44,45]
  }
];
export function overviewEditorialContracts() {
    return editorialDescriptors("docs/manuale/overview-recipes.mjs", sections, contracts, reviewed);
}
const references = [
  {
    "path": "docs/introduzione.mdx",
    "title": "Cosa desideri approfondire?",
    "id": "cosa-desideri-approfondire",
    "screenshots": [],
    "status": "verified",
    "reason": "",
    "kind": "code-reference",
    "intent": "manual.overview",
    "contracts": [0,1,2,3,4,5,6,7]
  },
  {
    "path": "docs/introduzione.mdx",
    "title": "Manuale",
    "id": "manuale",
    "screenshots": [],
    "status": "verified",
    "reason": "",
    "kind": "code-reference",
    "intent": "manual.overview",
    "contracts": [0,1,2,3,4,5,6,7]
  },
  {
    "path": "docs/introduzione.mdx",
    "title": "Per iniziare",
    "id": "per-iniziare",
    "status": "pending",
    "reason": "The initial registration-template setup requires its passed real workflow before procedural publication.",
    "screenshots": [],
    "kind": "workflow",
    "authored": true,
    "intent": "registration.forms.initial-setup",
    "contracts": [0,1,2,3,4,5,6,7,8,9,10,11,12,13,14,15,16,17,18,19,20,21,22,23,24,25,26,27,28,29,30,31,32,33,34,35,36,37,38,39,40,41,42,43,44,45]
  }
];
export function overviewReferencePages(source) {
    return referenceDescriptors(references, contracts, reviewed, source);
}
