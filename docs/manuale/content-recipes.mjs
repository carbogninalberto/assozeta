// Implementation contracts only. User-facing prose is maintained in Bakney/manuale MDX.
import {editorialDescriptors, referenceDescriptors} from './evidence-contracts.mjs';
const reviewed = {
  "UI/src/components/Sidebar.svelte": "3c24f0a6205fb5357968596fc99ada3c18063c85b4a0eaec6a470e7c4ebd2049",
  "UI/src/routes.js": "86f19b908aa1cd2081c1e90114146f04537b5275e222c5176a07f14ee2ea6955",
  "UI/src/routes/association/course/CourseList.svelte": "d68233a0b121dcbf15b840ea120348b331d017b4dd7ab936da95c46f1c50ad84",
  "UI/src/routes/association/course/add/AddCourse.svelte": "c1e10ddcd4c3f258a6e3f4fe387b77a68a85b0ff74191701e169dfad2d38f4a5",
  "UI/src/routes/association/course/add/sections/Section1.svelte": "2a361067b511528047a905b9c1a871cfdfd37500ef52e84c492b8456123d47e0",
  "UI/src/routes/association/course/overview/OverviewCourse.svelte": "e04fef0db03c00a6318b5aa73f2157c5e50c3e9e805d799189fdfbf7cb062f7f",
  "BE/application/views/course_views.py": "edd3ec8f97f5824b40c84e5c089a9b104fc12bf4bf9fd77261c39a2d5eef1154",
  "BE/application/models/courses_models.py": "58b9f15cc8b2a946469685305b924aa5db38043ba6197c894bd25c9006819671",
  "BE/application/permissions_registry.py": "af2fb29bb7825559c5650e3a7107034fd3d7892327bbee179f01dd9eb2b043a9",
  "UI/src/routes/association/Members/shared/NavigationTab.svelte": "b00baefb6bd572542cf2b6d2cd74ba67b6bcd87085b923088156617374b9b432",
  "UI/src/routes/association/Members/MembersList.svelte": "3e2e8fb0c9700f7196ee5a31f679c61165470a658f6ec22a153962597a2bda83",
  "UI/src/routes/association/Members/MembersListArchive.svelte": "8426ce4abf1e1146aaf85d87a983642170548305820bbdb8590813fe666e3578",
  "UI/src/components/buttons/ArchiveButton.svelte": "1586f271e9651a1126b3f2662d32808de697c4d8b1cccd95150b6371ed32f4bb",
  "BE/application/views/subscriptions_views.py": "882a1bfcb33989a44c0105fc719779c103fa8d8d828c9772362615afff06ce8d",
  "BE/application/views/payment_views.py": "bf8d28bfdd997efd54c7db8f65e6125ce1ff389f3d712c0e509fa659b1cff4fe"
};
const contracts = [
  ["UI/src/components/Sidebar.svelte","<span class=\"menu-text\">Attività</span>",45],
  ["UI/src/routes.js","'/course/list':",19],
  ["UI/src/routes/association/course/CourseList.svelte","title: 'Aggiungi corso o abbonamento'",18],
  ["UI/src/routes/association/course/add/AddCourse.svelte","function validateForm()",41],
  ["UI/src/routes/association/course/add/AddCourse.svelte","async function createCourse()",58],
  ["UI/src/routes/association/course/add/sections/Section1.svelte","placeholder=\"Titolo Corso\"",25],
  ["UI/src/routes/association/course/add/sections/Section1.svelte","label: 'Quota attività'",22],
  ["UI/src/routes/association/course/overview/OverviewCourse.svelte","async function updateData()",40],
  ["UI/src/routes/association/course/overview/OverviewCourse.svelte","{editingInfo ? 'Annulla' : 'Modifica'}",18],
  ["BE/application/views/course_views.py","def course_add(",111],
  ["BE/application/views/course_views.py","def course_update(",93],
  ["BE/application/models/courses_models.py","class Course(",56],
  ["BE/application/permissions_registry.py","'course/add'",8],
  ["UI/src/routes.js","'/members/archive':",20],
  ["UI/src/routes/association/Members/shared/NavigationTab.svelte","title: 'Archivio'",8],
  ["UI/src/routes/association/Members/MembersList.svelte","async function archiveSelected()",64],
  ["UI/src/routes/association/Members/MembersList.svelte","window.archiveSubscription = async",60],
  ["UI/src/routes/association/Members/MembersListArchive.svelte","text: \"Vuoi spostare l'atleta nel libro soci?\"",51],
  ["UI/src/components/buttons/ArchiveButton.svelte","export let popover_text",26],
  ["BE/application/views/subscriptions_views.py","def subscription_archive(",88],
  ["BE/application/views/payment_views.py","def payment_list(",69],
  ["BE/application/permissions_registry.py","'subscription/*/archive'",8]
];
const sections = [
  {
    "path": "docs/corsi.mdx",
    "id": "creare-un-corso",
    "title": "Creare un corso",
    "status": "pending",
    "reason": "Procedura in attesa di esecuzione e revisione delle fonti.",
    "contracts": [0,1,2,3,4,5,6,7,8,9,10,11,12]
  },
  {
    "path": "docs/corsi.mdx",
    "id": "modificare-le-informazioni-del-corso",
    "title": "Modificare le informazioni del corso",
    "status": "pending",
    "reason": "Procedura in attesa di esecuzione e revisione delle fonti.",
    "contracts": [0,1,2,3,4,5,6,7,8,9,10,11,12]
  },
  {
    "path": "faq/come-archiviare-dati.mdx",
    "id": "cosa-significa-archiviare",
    "title": "Cosa significa archiviare",
    "status": "pending",
    "reason": "Procedura in attesa di esecuzione e revisione delle fonti.",
    "contracts": [13,14,15,16,17,18,19,20,21]
  },
  {
    "path": "faq/come-archiviare-dati.mdx",
    "id": "archiviazione-manuale",
    "title": "Archiviazione manuale",
    "status": "pending",
    "reason": "Procedura in attesa di esecuzione e revisione delle fonti.",
    "contracts": [13,14,15,16,17,18,19,20,21]
  },
  {
    "path": "faq/come-archiviare-dati.mdx",
    "id": "consultare-i-dati-archiviati",
    "title": "Consultare i dati archiviati",
    "status": "pending",
    "reason": "Procedura in attesa di esecuzione e revisione delle fonti.",
    "contracts": [13,14,15,16,17,18,19,20,21]
  },
  {
    "path": "faq/come-archiviare-dati.mdx",
    "id": "ripristinare-i-dati-archiviati",
    "title": "Ripristinare i dati archiviati",
    "status": "pending",
    "reason": "Procedura in attesa di esecuzione e revisione delle fonti.",
    "contracts": [13,14,15,16,17,18,19,20,21]
  },
  {
    "path": "faq/come-archiviare-dati.mdx",
    "id": "cosa-viene-archiviato",
    "title": "Cosa viene archiviato",
    "status": "pending",
    "reason": "Procedura in attesa di esecuzione e revisione delle fonti.",
    "contracts": [13,14,15,16,17,18,19,20,21]
  },
  {
    "path": "docs/archivio.mdx",
    "id": "introduzione",
    "title": "Introduzione",
    "status": "pending",
    "reason": "Procedura in attesa di esecuzione e revisione delle fonti.",
    "contracts": [13,14,15,16,17,18,19,20,21]
  },
  {
    "path": "docs/archivio.mdx",
    "id": "ripristinare-un-elemento-dall-archivio",
    "title": "Ripristinare un elemento dall'archivio",
    "status": "pending",
    "reason": "Procedura in attesa di esecuzione e revisione delle fonti.",
    "contracts": [13,14,15,16,17,18,19,20,21]
  }
];
export function contentEditorialContracts() {
    return editorialDescriptors("docs/manuale/content-recipes.mjs", sections, contracts, reviewed);
}
