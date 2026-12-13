# Stripe routes — implementing with HTTP and outbound-request parity

`GET stripe/info`, `POST stripe/on-boarding`, `POST stripe/complete-on-boarding`, `POST stripe/pay/<payment_id>`,
`POST stripe/multiple-pay` and `POST stripe/webhook` (`BE/application/views/stripe_views.py`, with
`BE/application/utils/stripe_utils.py` and `BE/instance/integration_configuration.py`) are implemented in Go
(`BE_GO/internal/{domain,repository,service,handler}/stripe_routes.go` and the new `BE_GO/internal/stripeapi`). All six are
in the permission registry's `EXCLUDED_ENDPOINTS` (no registry key). Django remains the execution owner.

## Stripe client (`BE_GO/internal/stripeapi`)

A hand-rolled client for the part of stripe-python 11.6.0 the views use (stripe-go is not a module dependency and is not
byte-identical: different User-Agent, client user agent and retry/telemetry behaviour).

- Base address: `STRIPE_API_BASE` (default `https://api.stripe.com`, Django's `stripe.api_base`); the key is
  `stripe_request_options()['api_key']` read per call.
- `PaymentIntent.retrieve(id)`: `GET /v1/payment_intents/<quote_plus(id)>`, no body. `PaymentIntent.create(**params)`:
  `POST /v1/payment_intents` with `_api_encode` + `urlencode` (`quote_plus`) and the SDK's `%5B`/`%5D` -> `[`/`]`
  replacement: top-level `None` dropped, lists as `key[i]`, dicts as `key[sub]` (recursively), `None` inside a list as
  `None`, bools as `True`/`False`. Every other value is `str(value)`: a float as Python's `str(float)` (`1.5`, `2.0`,
  `1e+22`, `1e-05`, `100000.0`), an integer as all its digits (also past int64), and a list nested in a list as Python's
  `str(list)` (`['sepa_debit', None, 2.0, True]`, quotes %-encoded).
- Headers: `Authorization: Bearer <key>`, `Stripe-Version: 2025-02-24.acacia`, `User-Agent: Stripe/v1 PythonBindings/11.6.0`,
  `X-Stripe-Client-User-Agent` (`json.dumps` of `bindings_version`, `lang`, `publisher`, `httplib`, `lang_version`,
  `platform`, `uname`; the last three describe the running process, as in the SDK), and on POST
  `Content-Type: application/x-www-form-urlencoded` plus a fresh uuid4 `Idempotency-Key`.
- Retries (`max_network_retries = 2`): connection/timeout errors, `Stripe-Should-Retry` (`true`/`false` wins), 409 and
  5xx; exponential backoff with jitter (0.5 s base, 5 s cap, `Retry-After` up to 60 s). A retry reuses the same headers,
  so the same idempotency key.
- Telemetry: after a final response carrying `Request-Id`, the next request sends
  `X-Stripe-Client-Telemetry: {"last_request_metrics": {"request_id": ..., "request_duration_ms": ...}}`. The SDK keeps
  this per thread, and Django (ASGI) serves each request on its own thread, so it only carries between calls of the same
  HTTP request (characterized: the first Stripe call of every case has none). Go keeps one `Session` per request.
- Responses: any status outside 2xx is an SDK error; only `InvalidRequestError` (400/404, not `idempotency_error`, not
  `rate_limit`) is distinguishable because it is the only class a view catches. Invalid JSON or a non-object resource is
  an error. Attribute access on a missing key is an `AttributeError` (500).
- `Webhook.construct_event`: UTF-8 decode (ValueError), `verify_header` (`header.split(',')`, `split('=', 2)`, Python
  `int()` of the first `t` value including whitespace, sign, underscores and Unicode digits, every `t`/`v1` item must have
  a value, HMAC-SHA256 of `"<t>.<payload>"`, `hmac.compare_digest` raising `TypeError` for a non-ASCII candidate before a
  match, 300 s tolerance), then `json.loads` (Python semantics; a non-object event is an exception the view does not
  catch).

Stripe settings are `effective_integration('stripe')`: the self-hosted instance override (secrets Fernet-decrypted with
`SECRET_KEY`, as instance administration stores them) or the `STRIPE_*` environment. `online_payments_available` reuses
`StripeAvailability`.

## Behaviour

- **info / on-boarding / complete-on-boarding**: `IsAuthenticated`, then always
  `410 {'error': 'Stripe Connect onboarding is disabled for self-hosted direct Stripe.'}`; OPTIONS names
  `Stripe Info` / `Stripe On Boarding` / `Stripe Complete On Boarding` with the docstrings.
- **pay** (AllowAny): `?payment_intent_id=` (last value, truthy) looks up `.first()` payment holding that intent
  (`scoped_queryset`, live, `X-Group-Id`): online check (409), retrieve; succeeded with metadata: mark the payment (if
  unpaid) and every metadata key's payment (`.filter(payment_id=key).first()`, unpaid), answer
  `{'data': {'msg': 'payment already paid.'}}`; succeeded without metadata and unpaid: mark and answer
  `{'data': {'msg': 'payment mark as payed.', 'status': 'paid'}}`; otherwise fall through. Then `is_valid_uuid` (400
  `['badly formed hexadecimal UUID string']`, raised by the helper), the payment (`404 {'detail': 'payment not found'}`),
  online check (`409 {'error': 'Online payments are not configured.'}`), paid (200 'paid'). A stored intent is retrieved:
  succeeded marks; `InvalidRequestError` drops it; another amount (Python `!=` against `int(amount * 100)`) clears and saves
  the payment. Then `PaymentIntent.create(amount, currency='eur', description='Associato: … - Utente: … - Pagamento di
  <amount> euro per <denomination>', payment_method_types=<association methods>)` (no associate or user: 500 before the
  call) and `payment.save()`. Answer `{'data': {'client_secret': client_secret or None}}`.
- **multiple-pay** (AllowAny): `multiple_pay_ids` checks the request first and answers `400 {'data': {'msg': <reason>}}`:
  a body that is not an object (`the request body must be an object.`), a missing, null or other falsy `payments`, or a
  list of only nulls (`no payments provided.`), a `payments` value that is not a list (`payments must be a list of payment
  ids.`), an item that is not an id or an object holding a valid `payment_id` (`invalid payment id.`), and a list whose
  ids match no row in scope (`no payments found.`). A list of strings, or of objects holding a
  `payment_id`, is the ids: `PaymentSerializer` of `filter(payment_id__in=...)` (the rows are loaded and nothing else an
  object carries is read, so the association, the checkout text and the amounts come from the stored rows; a null
  `payment_id` drops out of the list). Payments are
  grouped by `sport_association`; `checkout_info` comes from the first payment's association (scoped, live); only the
  first group is processed: each payment `.get()` (missing: 500), online check (409 — after any earlier marks), the
  association's methods (default `['card', 'sepa_debit']`), a stored intent of an unpaid payment retrieved and marked when
  succeeded. Then the group's unpaid payments (still including an invoiced one just "marked") are summed into one
  PaymentIntent with `metadata[<payment_id>]=<amount>` and description `Mar-Ros-€10.00|…` (first three code points; no
  associate: 500 before the call), each saved with the intent. Zero unpaid payments still create a 0-amount intent.
- **webhook** (AllowAny): `stripe_webhook_secret()` (empty: `503 {'error': 'Stripe webhook is not configured.'}`), then
  `construct_event` (payload or signature errors: empty 400). `event['type']` (missing: 500): `charge.succeeded` marks
  every unpaid payment holding `data.object.payment_intent` (`scoped_queryset`, `X-Group-Id`; none: empty 400); any
  exception there is swallowed (empty 200). `checkout.session.completed`, `invoice.payment_succeeded`,
  `invoice.payment_failed`, `customer.subscription.updated` and other types: empty 200.
- **mark_payment_as_paid**: with a request, a payment without user and associate is a 500 before anything. Atomically the
  payment is locked (`Payment.objects`, `X-Group-Id`; the scope is not applied because the view passes the Django request)
  and its first supplier invoice marked paid with `timezone.now()` (audited, indexed directly). An unpaid payment then gets
  `paid=True`, `payment_date` now and `type='stripe'` through `payment.save(update_fields=['paid', 'payment_date', 'type'])`
  (`Payment.save()` fills its defaults in memory only; auditlog records the changed update fields; Go `stripeMarkPaid`).
  A payment that already has an invoice gets nothing else. An unpaid payment without an invoice runs the paid flow (shared
  with payment-state's approve in `payment_paid_flow.go`):
  1. fees: subject 1 keeps the amount (Decimal) as membership fee and `0.0` as activity fee; with truthy
     `meta_payment_categories` the activity fee is the sum of `float(amount)` of the truthy amounts (booleans count as
     1/0, unlike approve's `float(str())`) and a positive amount's membership fee becomes `float(amount) - activity`;
     other subjects have membership `0.0` and the amount as activity fee;
  2. number: `Max('number')` of the association's live, `X-Group-Id`-aware, unarchived invoices created in the current
     balance year (start inclusive, end exclusive: the end is the day before the next start, so its last day is left out),
     `max(that or 0, starting_number_invoices) + 1`; no advisory lock;
  3. `generate_invoice_description` (reading the in-memory defaults of the first save: a payment without category or
     description gets the default category's name), `Invoice.objects.create` (raw `X-Group-Id`, created now, audited
     create with the float fees; no second save), `payment.save()` (audited `invoice` and the `Payment.save()` defaults);
  4. subject 2: the first live course subscription (`paid=True`, entry through `course.sport_association`), else the first
     live group-aware installment (`paid=True` on the installment, entry through
     `course_subscription.course.sport_association`), else the first carnet subscription (its save changes nothing);
  5. `transaction.on_commit(print_document_invoice.delay(str(invoice), token, True))` (args as a tuple): the request's
     `Authorization` (pay and multiple-pay; None when anonymous) or `DOCUMENT_BYPASS_TOKEN` (webhook, request None), and
     `send_receipt_email=True` so the payment's associate gets the receipt by email once it is printed. Go
     returns it with the notification and publishes it after the commit, after the notification;
  6. the notification text (`rata del corso <title>` for an installment, `il corso "<title>"`, `carnet <title>` or
     `carnet` when no carnet title resolves, the subscription text, else the saved description) and
     `send_notification(payment.user, ..., association_id=payment.sport_association_id)`. A payment without user raises
     there: the block rolls back and the on-commit task is discarded (nothing published).
  After the commit `payment.user.user_id` is read for the log: no user is a 500 with the supplier invoice already saved.
  Go writes `validate_broadcast`'s rows in the transaction and the Redis list and push after the commit.
- Marks run where the view calls them: pay marks the intent's payment, then each metadata key's payment fetched afresh
  (one already marked in the loop is skipped); multiple-pay marks inside the per-payment loop (a repeated id is fetched
  again and seen paid; a marked payment is no longer in the unpaid set the intent is created for); the webhook marks each unpaid payment of the queryset in order and stops at the first exception
  (200).
- Saves are `Payment.save()` (default category and description hook, audited changed fields, indexed directly, actor
  the authenticated user or none). Requests are not atomic: every save commits on its own.

## Not ported (refused before any write, 500)

- (Ported in v2-rest-a, see the end of this page: `X-Group-Id` in another spelling, float fee ties and
  `meta.subscription_data.name` values of any JSON type.)
- Amounts outside int64 cents are application state (`ErrStripeUnreachable`, the 500 page: the column is
  `numeric(9,2)`). (Long tail PR 4: a created PaymentIntent whose `id` is a list or object is stored as its `str()`,
  below.)
- A webhook body over `DATA_UPLOAD_MAX_MEMORY_SIZE` (Django's 413 handling).

Since long-tail PR 3 (agent B) cents outside int64 are application state (`ErrStripeUnreachable`): the amount column
is `numeric(9,2)`, so no request or stored row reaches the overflow. The non-canonical `X-Group-Id` helper had no
caller and is deleted. A Stripe reply whose intent `id` is not a string stays refused, and so does a webhook body
over `DATA_UPLOAD_MAX_MEMORY_SIZE`.

## Scheduled tasks (not ported, listed)

- `change_type_of_stripe_payments` (every 45 min): paid payments of type `default` with an intent from the last 10 days
  are retrieved one by one (1 s apart) and bulk-updated to type `stripe` when succeeded (no signals, no audit). The client
  makes the body straightforward; it still needs the worker registration, scheduler allowlist and a task-level stub
  harness (a tasks-db style follow-up).
- `mark_as_paid_payments_checking_stripe`: ported by tasks-db-f (worker); see tasks-db-f.md.
- `generate_coupon_if_not_exists` (every 15 min): `Coupon.create(percent_off=10.0, …)` and `PromotionCode.create` per
  association without an affiliate code, errors swallowed. Needs float encoding (`10.0`) and generic POSTs in the client
  plus the task harness.

## Evidence

`TESTS/fixtures/stripe_routes_http.json` (98 cases, generated by `TESTS/fixtures/generate_stripe_routes_http.py`). The
adapter's `service_context` runs a private Stripe stub for the whole run (Django's `stripe.api_base` and Go's
`STRIPE_API_BASE` point at it; placeholder keys only, stored encrypted in a seeded self-hosted `InstanceConfiguration`).
Every case checks the response, the complete model state (payments, invoices, supplier invoices, course subscriptions,
installments, broadcast rows, auditlog entries with index rows) and the exact outbound Stripe requests (method, path, form
body, authorization, version, user agents, idempotency key shape and reuse on retry, no `Stripe-Account`, telemetry
chaining), the `print_document_invoice` messages on the run's private Celery broker and the owner's notification (Redis
list, cache, Channels push, mirror; `payment_paid_flow.py`). Webhook signatures are computed at request time. The paid-flow
payments live in the association without seeded invoices, so their numbers do not depend on the run date.

- RED (`native-r1`): Django 87/87; Go 404 on the first case (routes unregistered). Paid flow (`red-pf1`): Django 98/98; Go
  without the paid flow wired answers 500 on `stripe-routes-webhook-charge-creates-invoice`.
- GREEN (`versioned-pf1`): 98/98 on native Django, native Go, Caddy `/api/v1` and `/api/v2`.
- Mutation (`mutation-pf1`): marking an installment's course subscription instead of the installment fails Go on
  `stripe-routes-webhook-charge-installment` (CAUGHT). Earlier (`mutation-r1`): treating only a 400 retrieve error as
  `InvalidRequestError` fails `stripe-routes-pay-missing-intent-recreates`.
- Re-verification after main 6b20715d (payment type and on-commit print; see payments-impersonation-reverify below).
- `go test ./internal/stripeapi` pins the encoding against stripe-python's output, `int()` parsing, signature
  verification and retry/telemetry headers.

### payments-impersonation-reverify (main 6b20715d)

Django now records `type='stripe'` with `paid`/`payment_date` in an `update_fields` save before anything else (so an
unpaid payment that already has an invoice is saved paid too) and publishes `print_document_invoice` in
`transaction.on_commit`. The fixture has 101 cases: the paid flow audits the update_fields save before the invoice create
and the invoice save after it; invoiced payments marked by pay, multiple-pay (which then finds nothing unpaid and creates
a zero-amount intent), the pay metadata loop and the webhook are saved paid; a payment already typed `stripe`, a `cash`
payment and a payment without category/description (defaults read by the invoice description) are added; the rolled-back
mark publishes nothing. `CommitObserver` reads, when each Celery message reaches the broker (Redis keyspace
notifications), the committed invoice and its payments' `paid`/`type` on its own connection: every print message must
find `(True, 'stripe')`. The observer is timing-based: it cannot fail a publication made after the commit, and a
publication made before it is caught when the read lands before the commit (the precommit mutation below).

- RED (`payments-impersonation-reverify-stripe-routes-red`): Django 100/100; Go fails
  `stripe-routes-pay-succeeded-marks-supplier-invoice` (`state.payment-date-now`: the invoiced payment was not saved).
- GREEN (`payments-impersonation-reverify-stripe-routes-green`, after merging codex/go-backend-parity 54165962):
  101/101 on native Django, native Go, Caddy `/api/v1` and `/api/v2`.
- Mutations: gating `stripeMarkPaid` on payments without an invoice (the previous behaviour) fails Go on
  `stripe-routes-pay-succeeded-marks-supplier-invoice` (CAUGHT, `...-stripe-routes-mutation`); publishing the print task
  inside the transaction (manual two-edit mutation, restored by hash) fails Go on
  `stripe-routes-webhook-charge-subscription-without-categories` with `celery.committed` (`...-mutation-precommit`).

## Paid flow rare inputs (v2-rest-a)

Four more webhook cases (105 in all), the Stripe side of payment-state's "Paid flow rare inputs": an upper-case
`X-Group-Id` (the invoice column stores the uuid, the create entry keeps the text as sent; `mark_payment_as_paid` does
not save the invoice again), fees on an exact two-place tie (`0.125` of `10.00`: stored `0.13` and `9.88`), and
`meta.subscription_data.name` as a float or a list (`str()`, escaped).

RED `v2resta-red-r2`: Django 105/105, Go fails `stripe-routes-webhook-charge-group-upper-case` (no invoice). GREEN
`v2resta-green-r1` (after merging `codex/go-backend-parity` `b64953a5`): 105/105 on native Django, native Go, Caddy
`/api/v1` and `/api/v2`. Mutation `v2resta-mutation-r1` (the create entry recording the stored uuid instead of the sent
text) fails `stripe-routes-webhook-charge-group-upper-case` (CAUGHT).

## Parameter encodings, id lists and created intent ids (t6x1)

The fixture has 127 cases (17 new) and Go reproduces these inputs instead of refusing them:

- `payment_method_types` (the association's stored `stripe_available_methods`, any JSON value): `_api_encode` yields
  every scalar and every list item that is not a dict, and `urlencode` writes `str(value)`. So a float is Python's
  `str(float)` (`1.5`, `1.50` -> `1.5`, `2.0`, `1e+22`, `1e-05`, `100000.0`), an integer keeps every digit (also past
  int64), and a list nested in a list is Python's `str(list)` (`['sepa_debit', None, 2.0, True]`); top-level strings are
  themselves, a top-level number or bool its `str()`, and dicts keep `key[sub]`. `dto.PythonStr` supplies the text. A
  jsonb column keeps a numeric's scale, so the fixture's `1e+22` item is read back as the integer
  `10000000000000000000000` by both backends (the float repr is pinned by the client unit test).
- multiple-pay id lists: `payment_id__in` drops `None` in both modes (ids and objects with a `payment_id`), converts a
  string with `uuid.UUID(hex=...)` and an int or bool with `uuid.UUID(int=...)` (`5` -> `...0005`, `true` -> `...0001`,
  `false` -> `...0000`); a float, list or dict, a malformed string, or a negative/oversized integer is
  `400 invalid payment id.` before any write or Stripe call. A rendered item's `sport_association`/`payment_id` is always a uuid string or null, so
  the two later branches are now a plain 500.
- webhook `charge.succeeded` `payment_intent`: `CharField.to_python` is `str(value)` for anything that is not a string or
  None, so a float is `str(float)`, a list of scalars/lists Python's `str(list)`, and an object the SDK's
  `StripeObject.__str__` (`json.dumps(obj, sort_keys=True, indent=2)`, ASCII-escaped). A list that holds an object
  anywhere reprs the nested StripeObject with its address, so it equals no stored intent and the view answers the empty
  400. `dto.PythonJSONDumpsSortedIndent` supplies the object text.
- the created PaymentIntent's `id` (`payment_intent.stripe_id` is `getattr(self, 'id')`): no `id` key is the
  AttributeError (500 before the save, in pay and multiple-pay); `null` sets the column to None (an audit entry only when
  the stored value changes); a number or bool is saved as its `str()` (`5` -> `'5'`, `true` -> `'True'`, `1.5` ->
  `'1.5'`). Since long tail PR 4 (accepted divergences X13, X18) an object `id` is saved as StripeObject's `str()`
  (sorted JSON, indent 2) and a list as its `repr()`, each object as StripeObject.__repr__ writes it (the class
  stripe-python 11.6.0 picks for its `object` string, that string, `id=<id>`) with `pystr.ObjectAddress`
  (`0x7f0000000000`); `ErrStripeNotPorted` is gone (`stripe_routes_id_test.go`).
