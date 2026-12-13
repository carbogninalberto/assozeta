# Goal prompt for WhatsApp, custom messages and account email changes

Work in the Assozeta repository. Reproduce and fix the problems configuring WhatsApp Business and personalized messages, connect the two workflows, and let people change their own sign-in and recovery email. Deliver working Italian UI, Django and Go implementations, tests and documentation. Continue through implementation and verification after the audit.

An administrator starting from an empty installation should be able to connect a sender, see which events will send to whom, and verify the result from the app. An association operator should be able to create a template, preview it for a specific person and understand exactly how it will be sent. An account holder should be able to change email without contacting support or losing access.

## Use subagents

Spawn three subagents to work in parallel. Give each responsibility for reproducing problems, implementing its part end to end and writing regression tests.

1. **WhatsApp** owns instance settings, Meta integration, event routing, delivery and receipts.
2. **Custom messages** owns association templates, the composer, rendering and channel selection.
3. **Account email** owns profile UI, identity checks, verification mail and sign-in and recovery behavior.

As lead, inspect the working tree and preserve existing changes. Agree on the interface between the composer and the connector before either agent edits it. Assign one writer to shared routes, migrations, permissions and generated inventories. Integrate the changes, have the agents cross-review the boundaries, and personally verify the combined workflows. Resolve findings before declaring completion.

## Reproduce the current behavior

Use BAK-135 (WhatsApp Business, commit `12f610fc`) and BAK-136 (custom templates and editable previews, commit `cd8a656e`) as the baseline. Start from normal navigation with synthetic data. Record each failure with the role, steps, expected result and actual UI or API result. Check these observations against the current checkout.

| Area | Starting evidence |
| --- | --- |
| Connector | In `UI/src/routes/profile/sections/`, `InstanceIntegration.svelte` requires enabling and saving before verification. `WhatsAppFields.svelte` asks for exact template names and locales and turns malformed route JSON into an empty map. The probes in `BE/instance/integration_probe.py` and `BE_GO/internal/instanceprobe/probes.go` check the sender ID. This can pass with no events enabled. |
| Delivery | `BE/communications/whatsapp.py` and `BE_GO/internal/whatsapp/delivery.go` route notification text to the notified user's phone. Trace manual payments, online payments and subscriptions separately. For example, the manual payment path in `BE/application/views/payment_views.py` passes `request.user`, who may differ from the associate named in the message. |
| Templates | `MessageTemplates.svelte` manages local association templates. `OutgoingMessage.svelte` is launched from the associate detail page. Only email is wired for direct submission in `BE/communications/message_template_views.py` and `BE_GO/cmd/server/communications_send_email.go`. WhatsApp uses a manual `wa.me` link. The direct WhatsApp unit tests inject a delivery adapter. |
| Account | `Account.svelte` disables the email field and refers users to support. The ordinary updates in `BE/application/views/profile_views.py` and `BE_GO/internal/service/profile_update.go` do not change the account email. Login and password reset handle legacy accounts that share an address. |

Use this example to test the connection between the two features. Enable a payment route with a test sender. Create an Italian WhatsApp template containing `Ciao {{customer_name}}, ti aspettiamo il {{date}} alle {{time}}.` Open **Invia messaggio** for Giulia Rossi and fill in the date and time. Today the preview can return `can_send=false` and `can_open_whatsapp=true` even while a payment queues a WhatsApp delivery. After the fix, demonstrate an eligible direct send with a matching approved translation, then disable the connector and demonstrate the manual fallback. Check the recipient and edited time in both cases.

## 1. Make WhatsApp Business configurable and testable

- Keep credentials in **Profilo → Istanza → Impostazioni → Integrazioni → WhatsApp Business**. Link to it from communication settings for authorized users. Explain who can configure it to other users. Preserve instance administrator checks on the server and keep credentials out of association APIs.
- Guide the administrator through sender and WhatsApp Business Account (WABA) IDs, access token, app secret, webhook verification token, callback URL and event selection. Explain where to get each value and how to fix each validation error. Make the callback URL copyable. Support saving and testing setup with automatic delivery off.
- Show whether values come from the deployment or saved instance settings. Preserve encrypted, write-only secrets, replacement and explicit clearing, revision conflict handling, cancel, disable and confirmed reset. Keep existing routes, including unknown event keys. Surface invalid legacy values before a save can silently erase or rewrite them.
- Reuse the existing provider clients behind the template commands. Let authorized users submit a template for Meta review with explicit confirmation, see its review status, and refresh approved translations from the configured WABA in the UI. Handle pagination, empty results, missing permissions and stale selections. Show the actual text, exact Meta locale and supported parameters. Block incompatible choices with a reason. Verify current provider rules against official Meta documentation.
- For **Pagamenti** and **Abbonamenti**, show the trigger, actual recipient rule, delivery mode and sample output. Support off, eligible text, static approved templates and compatible parameterized templates. Make “connected, no automatic sends” visible. Preserve recipient intent and require explicit opt-in for any new automatic behavior. Never silently redirect messages to a different person.
- Separate credential checks, template access, webhook status and delivery results. Add an explicit test send to a confirmed test number with a preview. Saving and checking connectivity must never send a message. Show actionable results for queued, provider-accepted, delivered, read, failed and uncertain outcomes without exposing secrets or another association's data. Preserve signed callback validation, bounded retries for transient errors and isolation of delivery failures from the triggering payment or subscription.

## 2. Make personalized messages usable with the connector

- Make **Comunicazioni → Configurazioni → Modelli di messaggio** easy to find from **Messaggi** and the associate's **Invia messaggio** action. Provide a clear path from a saved template to a recipient preview. Respect separate read, edit, send and contact permissions. Keep existing posts, mailings and automations working.
- Explain the difference between a local reusable message and a Meta-approved translation. Show where each template is used and which channels actually support delivery before the user writes a message. Keep existing email, WhatsApp and SMS data. Clearly label unavailable delivery options.
- Preserve seeded defaults and existing customizations. Support creation, editing, enabling, disabling, archiving and at most one active default per association, channel and language. Show the resolved language and fallback. Offer click-to-insert variables with examples, field-specific errors and a sample preview using the same renderer as delivery. Preserve drafts on errors and warn before discarding edits.
- Connect eligible WhatsApp sends from the composer to the configured provider and existing outbox. Define a shared server-side capability check for the current association, recipient, template and sender. Allow an explicit link to a compatible approved translation and map supported values. Keep fixed approved text intact. Explain when free text is unavailable. Keep manual WhatsApp opening available as an explicit fallback and never record it as a provider send.
- Show the actual destination and an editable recipient preview with separate **Invia ora** and **Scarta anteprima** actions. Send exactly the confirmed text or allowed parameter edits. Record the original rendering, final content, actor and outcome without changing the saved template. Explain skipped and cancelled sends.
- Recheck permissions, contact, template and sender at submission. Require a new preview if material details changed. Prevent duplicate submissions on repeated clicks, network retries or runtime changes. Keep uncertain results visible and avoid a second send while the outcome is unresolved.

## 3. Let account holders change their email

- Replace the support-only instruction with **Cambia email** in the personal account settings. Cover association owners, collaborators, athletes and administrators, including roles with different profile navigation. Change only the authenticated person's account. Reject impersonated changes and attempts to select another user. Leave associate records, organization contacts, SMTP, reply-to and support addresses untouched.
- Require fresh authentication and configured second factors. Provide a safe path for Google or Apple accounts without a usable local password. Explain any impact on future sign-in and ensure the person retains a working sign-in method.
- Validate and normalize the proposed address consistently in both backends. Handle unchanged, invalid and already-used addresses without exposing account details. Check conflicts again at confirmation under concurrency. Preserve existing legacy accounts with shared addresses and independent usernames. Test usernames that match the old email.
- Send a short-lived, single-use verification link or code to the new address. Bind it to the account, current address and pending address. Keep the current address active until explicit confirmation. Support pending status, rate-limited resend, cancellation and expiry. Superseded or replayed confirmations must fail safely. Opening a link alone must never commit the change.
- Apply the change atomically, notify the old address, invalidate outstanding recovery links for the old address and handle active sessions consistently. Refresh cached identity or require sign-in again. Keep the ordinary profile update from bypassing verification. Audit the change without logging passwords, tokens or codes. Handle unavailable mail service and delivery failures without locking anyone out.

## Verify the integrated result

Use disposable installations, synthetic users, a local Meta stub and a mail catcher. Do not send to real recipients, modify live accounts or put secrets in logs or screenshots. Use the same shared schema and API behavior in Django and Go. Update migration counterparts, route and permission inventories, HTTP contracts and worker ownership records where affected.

1. **Fresh setup and upgrade.** Configure from the UI without shell commands, database edits or raw route JSON. Reload, edit, disable, re-enable and reset. Repeat with existing secrets, routes and templates. Test invalid IDs, expired credentials, no routes, unsupported parameters and failed webhook checks.
2. **Actual delivery.** Use distinct operator and associate phone numbers. Trigger payment and subscription events and send a personalized WhatsApp message from the real composer. Assert the exact recipient, template, locale and parameters at the stub. Check signed, repeated and out-of-order receipts, provider errors, timeout recovery and duplicate prevention. Verify manual fallback, email, discard and unavailable SMS. Include denied permissions, changed contacts and cross-association attempts.
3. **Account lifecycle.** Prove the old login still works while pending, the new address works for sign-in and recovery after confirmation, and the old address no longer grants access to the changed account. Exercise failed authentication, second factors, social sign-in, duplicate legacy addresses, races, expiry, cancellation, resend, replay and mail failure.
4. **Browser and runtime coverage.** Walk the Italian UI on desktop and mobile, including keyboard navigation, refresh and back navigation. Start from the menus. Extend `selfhost/tests/browser/message-templates-ui.mjs` and verify the effective runtime per `selfhost/RUNTIME.md`. Query parameters alone do not prove both backends ran. Check a pending verification and a queued send across a runtime switch.

Start with these checks and add coverage for the new flows. Use the Go version in `BE_GO/go.mod` and set `ASSOZETA_WHATSAPP_TEST_DSN` to a disposable migrated PostgreSQL database so the delivery test runs.

```sh
./run_tests.sh --no-coverage instance/tests/test_integrations.py communications/tests/test_whatsapp.py communications/tests/test_message_templates.py application/tests/test_profile_views.py
(cd BE_GO && go test ./internal/whatsapp ./internal/dto ./internal/service -run 'TextAndProvider|ApprovedTemplate|WebhookAuthentication|WhatsApp|NotificationChannelFailure|MessageTemplate|OutgoingMessage|ProfileUpdate|ProfileMutation|EmailChange')
(cd UI && npm test && npm run build:vite:production)
```

Update `docs/whatsapp.md`, `manuale/docs/comunicazioni.mdx` and `manuale/docs/impostazioni.mdx` with the verified steps and troubleshooting. Finish with the reproduced issues, fixes, exact test results, sanitized browser evidence and remaining limitations. Distinguish simulated provider results from live delivery.
