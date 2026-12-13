# WhatsApp, personalized messages and account email verification

Tested on 12 December 2026 against the working tree based on `ea61c601`. All people, addresses, resource IDs and numbers in this report are test fixtures. PostgreSQL, Redis, both HTTP backends, the production UI build and the delivery worker ran locally. A local Cloud API double and SMTP catcher recorded the requests. No real account, inbox or phone was used.

## What changed

| Who and where | Problem at the baseline | Result checked |
| --- | --- | --- |
| Instance owner opening **Istanza → Impostazioni → Integrazioni** | Checking the sender required enabling the integration. A successful sender check said nothing about routing. Entering template names and locales by hand could leave unusable routes. | Saved and checked a disabled sender with no events. Loaded translations, submitted a proposal for review, opted in to two events, confirmed a test send, disabled, re-enabled and reset the integration. The first send required explicit confirmation. |
| Operator opening **Comunicazioni → Messaggi** or an associate | Templates were hard to find. Even with event delivery active, the composer could only open WhatsApp externally. | Opened **Modelli di messaggio**, linked an approved translation, selected Giulia, changed one parameter in the preview and sent once. With the connector disabled, the same recipient and edited text were available in the manual link. |
| Account holder opening **Informazioni Account** | The email was read-only and the screen directed the user to support. | Requested **Cambia email**, refreshed the page and confirmed from the other backend. The old login worked while pending. After confirmation the new login worked, the old one failed and the old address received an alert. Reusing the code failed. |

### Browser evidence

These captures show the [saved sender and event rules](whatsapp-message-email/whatsapp-settings.png), [recipient and edited time](whatsapp-message-email/whatsapp-confirmation.png) and [mobile verification dialog](whatsapp-message-email/email-verification-mobile.png). Chromium ran at 1280 × 950 and 390 × 844. The run covered the Italian menus, keyboard input, reload and browser back. The fixtures blocked off-origin browser requests, including WhatsApp links.

### Delivery and access

The local Cloud API received exactly four sends. Saving, checking access, reading templates, opening previews and preparing the manual link generated no send.

| Action | Test number | Translation | Values at the API boundary |
| --- | --- | --- | --- |
| Explicit sender test | +393330000001 | `ricevuta/it` | `prova` |
| Personal reminder | +393331234567 | `promemoria/it` | `Giulia Rossi`, `2026-12-15`, `19:30` in order. The initial time was `18:15`. |
| Quick subscription renewal | +393330000001 | `conferma/it` | Static approved text |
| Manual payment approval | +393330000001 | `ricevuta/it` | `Pagamento di € 100,00 per l'iscrizione all'associazione sportiva. Pagamento dell'associato Giulia Rossi.` |

The operator received the renewal and payment notifications even though the payment text named Giulia. **Only the personal reminder went to Giulia**. A wrongly signed read receipt returned HTTP 403. Go accepted a signed delivery receipt, Django received the duplicate, and Go received a late sent event. The UI still showed **Messaggio consegnato**.

Both backends preserved the edited email content and whitespace in SMTP. Concurrent submission of one preview generated one email. The runs also checked discard, manual WhatsApp URL encoding, unavailable SMS, disabled and archived templates, and cross-association access. A limited collaborator could read templates and their own email settings. Access to instance WhatsApp administration and the recipient's contact data returned HTTP 403.

### Runtime and identity

Two origins served the same UI artifact. Each forwarded `/api` to a different process. The suite checked each process's `/healthz` response, including the Django language variation header. Both used the same migrated database, secrets and Redis.

On the disposable installation, the database handoff functions closed admission and changed worker ownership while data was pending. Generation 5 (Django) became 6 (Go) after issuing the email code. Go confirmed the change. Ownership returned to Django at generation 7. A queued composer delivery then crossed to Go at generation 8 and reached the double once. A separate request issued by Go was confirmed through Django. The browser test can also run with one fixed queue owner. The handoff was coordinated separately from that script.

The account tests cover a configured second factor, passwordless social accounts, impersonation, legacy shared addresses, usernames identical to the former address, concurrent requests, attempt limits, expiry, cancellation, resend, mail failure and replay. Recovery tests rejected a pre-change reset token, issued no reset to the old address and successfully changed the password using a reset for the new address. Two accounts racing to confirm the same address produced one success and one conflict.

## Test results

The Django runs overlap. Each row reports its own results.

| Check | Result |
| --- | --- |
| Django integrations, operations, WhatsApp, composer, templates, profile, email, audit, permissions and subscription scope | 200 passed, 43 subtests passed, 12 warnings |
| Django payment, Stripe availability, login, email and messaging regression run | 122 passed, 46 subtests passed, 22 warnings |
| Django integration and probe regression run after the sender check fix | 30 passed, 29 subtests passed, 4 warnings |
| Go 1.25.12 with a disposable PostgreSQL delivery DSN | 1,236 top-level tests passed across seven packages, including the database delivery test |
| Delivery process comparisons in `TESTS/adapters/go/whatsapp_delivery_process.py` | Five scenarios passed on each runtime, including mixed outcomes, lost responses, missing credentials, disabled delivery and the batch limit |
| UI unit tests and Vite production build | 358 passed, none skipped. Build succeeded with Svelte, accessibility and chunk size warnings. |
| Chromium with the local Graph and SMTP services | Passed both origins, including the four sends above and cross-backend preview replay |
| Schema and release checks | Django migration drift check, Go business schema comparison, embedded API schema tests, catalog, release, handoff and worker inventories passed. Release inventory reported 527 verified and 23 deprecated declarations. |
| User manual | Registry, source symbol and hash checks, section bindings and authoring input validation passed |

The Django warnings include dependency and naive datetime warnings. The migration check reported the missing static directory in the test container. The tests used new databases and an upgrade from the preceding schema. Apply Django migrations `application.0435` and `communications.0017` or their Go business schema counterparts `000241` and `000242` using the installation's normal migration path.

## Repeating the browser check

1. Use a fresh, disposable self-hosted installation with a primary association, onboarding complete, and a plan that supports messaging. Start with no WhatsApp environment overrides. Use a synthetic owner at `owner@example.test` with username `OWNER`, password login, no second factor and phone `+393330000001`. Reserve `new-owner@example.test` for the change. Set up Giulia Rossi as an associate linked to an athlete, with phone `+393331234567`, email `giulia@example.org`, no active renewal and a €100 membership fee. Keep the associate UUID for the test. For the permission check, add `collab@example.test` with the same fixture password and only `association.communication.settings.read` and `association.communication.messages.create`.
2. Run `python3 selfhost/tests/browser/message_test_services.py` on the test host. Use a fresh process for each run. It holds deliveries and codes in memory. An optional `--docker-bridge` argument accepts the IP of a private test bridge for container traffic. Keep these services isolated. Set both backends' `WHATSAPP_API_BASE_URL` to the reachable test host on HTTP port 19810. Direct system and association email to the SMTP catcher on port 19811 with TLS off and synthetic credentials.
3. Serve the built UI on two local origins. Route API calls to Django on the first and Go on the second. Use the same keys, PostgreSQL and Redis. Start the authorized outbox worker. Install the dependencies in `selfhost/tests/browser` and its Playwright Chromium browser. Export `MESSAGE_TEST_PASSWORD` and `MESSAGE_TEST_RECIPIENT_ID` in the test shell. The script changes the fixture account and creates a renewal and payment, so restore the initial fixtures before repeating it.
4. Run from the repository root with the actual local origins.

```sh
MESSAGE_TEST_DJANGO_ORIGIN=http://127.0.0.1:19806 \
MESSAGE_TEST_GO_ORIGIN=http://127.0.0.1:19807 \
MESSAGE_TEST_USER=owner@example.test \
MESSAGE_TEST_COLLABORATOR=collab@example.test \
MESSAGE_TEST_FIXTURES=1 \
MESSAGE_TEST_OUTPUT=quality-reports/whatsapp-message-email \
node selfhost/tests/browser/message-templates-ui.mjs
```

For Go, set `ASSOZETA_WHATSAPP_TEST_DSN` to a disposable database with the delivery schema. The delivery tests write fixture rows. Run these checks from the repository root.

```sh
(cd BE_GO && go test -count=1 ./internal/whatsapp ./internal/apischema ./internal/dto ./internal/service ./internal/handler ./internal/repository ./cmd/server)
(cd UI && npm test && NODE_OPTIONS=--max-old-space-size=6400 npm run build:vite:production)
node docs/scripts/manuale-registry.mjs --check
```

## Boundaries

- The local services exercise request contents and callback processing. Live Meta permissions, review, public webhook reachability, handset delivery, external mail delivery and a live Stripe charge remain unverified. The ownership check used the installed database functions with separate processes. The packaged runtime switch command and deployment were outside this run.
- Direct personalized WhatsApp delivery uses the primary self-hosted association's sender. The UI supports approved text bodies with up to ten consecutive positional parameters. Automatic notifications accept a static body or one message parameter. Other personalized messages can use the manual link. See the [operator guide](../whatsapp.md).
- Email changes retain active sessions. A social-only account needs to set a local password through recovery at its current address first. Existing shared-address accounts remain usable.
- The quick renewal fixture needs a linked athlete. A separate trial with an unlinked associate returned HTTP 500 in the existing subscription flow. Direct personalized messaging was also checked for an unlinked associate.
