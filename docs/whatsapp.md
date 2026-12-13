# WhatsApp Business notifications

Django and Go subscribe to the same user notification flow. A successful payment or subscription notification can enqueue one delivery to the notified user's international phone number. The instance owner selects which events send WhatsApp messages. Configure only recipients and events for which the sender has permission to send WhatsApp notifications.

## Enable from the app

1. As the self-hosted instance owner, open **Profilo → Istanza → Impostazioni → Integrazioni → WhatsApp Business**. Leave delivery off. Enter the two resource IDs and the three credentials below. **Salva WhatsApp Business** encrypts saved credentials with the instance secret key. Reloading shows which secrets are present. Leave a field blank to keep its value or choose its removal switch to clear it. If someone else has changed the settings, reload before editing again.
2. **Verifica WhatsApp Business** checks sender access. **Aggiorna modelli Meta** reads translations from the configured WABA. Neither operation sends a message. If the first check succeeds but the list fails, check the WABA ID and the token’s management permission. Renew expired tokens. A connected sender can have both events set to **Nessun invio**.
3. Copy the webhook URL and register the verification token in Meta. Subscribe to `messages`. The app secret authenticates receipt signatures. A successful sender check alone cannot establish that Meta can reach the callback.
4. To submit a utility template, open **Proponi un modello a Meta**, enter its name, exact locale, text and synthetic examples. Review with **Controlla proposta** and confirm with **Invia a Meta**. Refresh the list after review. Only approved translations with a text body and zero to ten consecutive positional parameters are selectable. Other components, named variables and unsupported formats are explained in the list. [Meta template reference](https://developers.facebook.com/docs/graph-api/reference/whats-app-business-account/message_templates/)
5. Enable and save the sender. For an explicit test, select an approved translation, fill in a controlled test number with its country code and review the values under **Prepara prova**. Confirm with **Invia prova**. Refresh the results with **Aggiorna consegne**. The test recipient is masked. Confirm callback delivery separately using the test receipt time.
6. Only opt in to an event when its actual recipient has agreed to receive the notification. A static translation sends its fixed text. A single parameter receives the notification body. Free text requires the recipient’s active service window. Otherwise use an approved translation. [WhatsApp Business Messaging Policy](https://business.whatsapp.com/policy)

| Event | Number used |
| --- | --- |
| Manual payment approval | Account recording the payment, even if the description names an associate |
| Online payment notification | User attached to the payment |
| Subscription or renewal | User receiving the subscription notification. A quick renewal notifies the account recording it. A transfer notifies the account receiving the subscription. |
| Personal message | International number on the selected associate’s record, reviewed by the operator |

Turning off the integration pauses queued sends. Signed callbacks can still arrive. **Ripristina valori del server** replaces instance overrides with deployment defaults after confirmation. Check those defaults before resetting, since they may enable delivery. Graph API version and base URL always come from the deployment.

## Personal messages

For the primary association, open **Comunicazioni → Configurazioni → Modelli di messaggio**. The instance owner controls the sender. Operators need the respective configuration, messaging and contact permissions. Choose WhatsApp and link a local template to an approved translation. Fixed text stays fixed. With one position, the rendered local text fills that position. With multiple positions, map each to a variable, for example `customer_name`, `date` and `time`. Preview an example, save, then choose **Usa** and select an associate. The same composer opens from **Invia messaggio** in the associate’s details.

Review the destination and final values before **Invia ora**. **Verifica esito** checks the same submission. If a number, translation or sender changed, discard the preview and review a new one. With an unavailable connector, **Prepara WhatsApp** creates a link. The operator must open WhatsApp and send there. This action records no provider delivery.

## Find the values in Meta

Select the app and the WhatsApp use case in the [Meta App Dashboard](https://developers.facebook.com/apps/). The [official setup guide](https://developers.facebook.com/documentation/business-messaging/whatsapp/get-started) covers connecting a business account, choosing a test sender and verifying the recipient.

| Owner setting | Where the value comes from |
| --- | --- |
| Phone number ID and business account ID | Select the sender in **WhatsApp → API Setup**. Copy the two resource IDs for that sender. |
| Access token | Use the temporary API Setup token for a first test. For automation, assign the app and WABA to a system user, generate a token for that app with `whatsapp_business_messaging` and `whatsapp_business_management`, and plan for its expiry. [Business Settings](https://business.facebook.com/latest/settings) |
| Meta app secret | Open the same app’s **App settings → Basic** and reveal its app secret. [Meta app secret guide](https://developers.facebook.com/docs/graph-api/guides/secure-requests/) |
| Webhook verification token | Generate a private value. Save it here and enter the identical value with the displayed public HTTPS callback URL in Meta’s WhatsApp webhook configuration. Subscribe to the `messages` field and ensure the app is subscribed to the sender’s WABA. [WABA subscriptions](https://developers.facebook.com/docs/graph-api/reference/whats-app-business-account/subscribed_apps/) |
| Template name and language | In WhatsApp Manager’s message templates, open an approved translation for the same WABA. Refresh the catalog in the app to select it with its exact locale. |

The Italian walkthrough is in the user manual under **Impostazioni → Introduzione**. For a recipient-side check, use the explicit test send and open the chat on the test device. The provider message ID marks acceptance. The delivered and read callbacks record subsequent progress when available.

## Deployment settings

| Setting | Value |
| --- | --- |
| WHATSAPP_PHONE_NUMBER_ID | Sender phone number ID from Meta |
| WHATSAPP_BUSINESS_ACCOUNT_ID | WhatsApp Business Account (WABA) owning the approved templates |
| WHATSAPP_ACCESS_TOKEN | System user token with messaging and template management permissions |
| WHATSAPP_API_VERSION | Graph version, default `v23.0` |
| WHATSAPP_API_BASE_URL | Default `https://graph.facebook.com`. Use a local HTTP server for tests |
| WHATSAPP_WEBHOOK_VERIFY_TOKEN | Private token shared with Meta for endpoint verification |
| WHATSAPP_APP_SECRET | Meta app secret for verifying POST signatures |
| WHATSAPP_NOTIFICATION_ROUTES | JSON object mapping notification types to delivery formats. Default `{}` disables automation |

This environment setting sends a parameterized payment receipt and a static subscription confirmation.

```dotenv
WHATSAPP_NOTIFICATION_ROUTES={"payment":"payment_receipt/en_US/message","subscription":"membership_confirmed/it"}
```

A route of `text` sends the existing notification body inside the customer service window. Use `name/language` for a static approved template or `name/language/message` for a single positional body parameter containing the notification text. Both backends snapshot these choices on enqueue. A missing or invalid international number produces a failed audit row. Templates and sender settings belong to the deployment's WABA.

## Provider contract

| Operation | Contract |
| --- | --- |
| SendText(recipient, body, reference) | POST a text message to the configured phone ID. Return the provider message ID |
| Template send | POST a template with the exact locale and ordered text parameters. Meta enforces approval and parameter compatibility. Return the provider message ID |
| RegisterTemplate(definition) | Submit a Meta template definition to the WABA for review. Return Meta's registration result |
| ListTemplates() / GetTemplate(name, language) | Read approved templates across cursor pages. Get returns one exact approved translation or a not-found error |
| VerifyWebhook(mode, token, challenge) | Return the challenge as plain text only for a matching subscribe request |
| ParseStatusCallback(rawBody, signature) | Verify HMAC-SHA256 on raw bytes, filter by configured sender and WABA, extract status, provider timestamp, reference and error details |

Subscribe the Meta app to the WABA's messages webhooks at the public backend route `/communications/whatsapp/webhook` (include the deployment's API prefix). GET handles verification and POST handles batched callbacks. Both implementations send the local delivery UUID as `biz_opaque_callback_data` for correlation.

## Operations

Install the schema upgrade before switching runtime. Django Beat schedules a check every ten seconds. The Go worker polls the same PostgreSQL queue. The active runtime owns delivery. Database locks and the recorded delivery attempt protect queued work during a handoff. HTTP 429 and server errors can retry after 30 and 60 seconds, up to three attempts. A network timeout or invalid acknowledgement can mean the provider already accepted the message. Explicit sends show an uncertain result. Check signed receipts and reconcile ambiguous work before trying again.

Use `python manage.py whatsapp_templates list`, `get NAME LANGUAGE`, or `register < definition.json` in the Django API container. In the Go image use `/app/whatsapp-templates` with the same arguments. The Go command reads the saved instance settings when `DBHOST` is configured, and otherwise uses the environment sender. Register accepts a JSON object with name, language, category and components. List includes only approved translations, so pending registrations become selectable after Meta approves them. [Meta template reference](https://developers.facebook.com/docs/graph-api/reference/whats-app-business-account/message_templates/)

Use the instance screen for recent event and test status. For database diagnostics, these queries include private contact data. Keep results local and redact them before sharing.

```sql
SELECT id, event_type, recipient, template_name, template_language, provider_message_id,
       status, attempts, error_code, error_message, created_at, updated_at, next_attempt_at
FROM communications_whatsappdelivery ORDER BY created_at DESC LIMIT 50;

SELECT delivery_id, provider_message_id, status, occurred_at, error_code, error_message
FROM communications_whatsappreceipt ORDER BY occurred_at DESC LIMIT 50;
```

The delivery moves from queued to sent when Meta accepts the request. Signed callbacks record sent, delivered, read or failed. Replayed statuses create one receipt per delivery, provider message ID and status. Read and delivered take precedence over failure, and failure takes precedence over sent, so late callbacks cannot undo confirmed delivery. Errors are logged by local ID and code. Keep tokens in the deployment secret environment.

## Local QA

Use a disposable installation with synthetic users. See [runtime selection](../selfhost/RUNTIME.md) for a packaged installation. Browser query parameters cannot select a backend. The integration checks use separate local origins with a shared schema and one outbox owner. [Fixture instructions and results](verification/whatsapp-message-email.md) cover the local Meta and SMTP doubles.

```sh
./run_tests.sh --no-coverage instance/tests/test_whatsapp_operations.py communications/tests/test_whatsapp.py communications/tests/test_composer_whatsapp.py
cd BE_GO
go test ./internal/whatsapp
# Point ASSOZETA_WHATSAPP_TEST_DSN at a disposable, Django-migrated PostgreSQL database.
go test ./internal/service -run '^TestWhatsAppNotificationDelivery$' -v
```
