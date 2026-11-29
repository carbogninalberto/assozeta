package service

import (
	"context"
	"encoding/json"
	"errors"
	"log/slog"
	"math/big"
	"strings"
	"time"

	"github.com/carbogninalberto/assozeta/BE_GO/internal/celery"
	"github.com/carbogninalberto/assozeta/BE_GO/internal/domain"
	"github.com/carbogninalberto/assozeta/BE_GO/internal/dto"
	"github.com/carbogninalberto/assozeta/BE_GO/internal/pystr"
	"github.com/carbogninalberto/assozeta/BE_GO/internal/stripeapi"
)

var (
	// ErrStripePaymentNotFound is stripe_pay's NotFound('payment not found').
	ErrStripePaymentNotFound = errors.New("payment not found")
	// ErrStripeOffline is the 409 {'error': 'Online payments are not configured.'}.
	ErrStripeOffline = errors.New("online payments are not configured")
	// ErrStripeNoPayments is multiple-pay's 400 {'data': {'msg': 'no payments provided.'}}.
	ErrStripeNoPayments = errors.New("no payments provided")
	// ErrStripePaymentsBody is multiple-pay's 400 for a body that is not an object.
	ErrStripePaymentsBody = errors.New("the request body must be an object")
	// ErrStripePaymentsNotList is multiple-pay's 400 for a payments value that is not a list.
	ErrStripePaymentsNotList = errors.New("payments must be a list of payment ids")
	// ErrStripeInvalidPaymentID is multiple-pay's 400 for an item that names no payment id.
	ErrStripeInvalidPaymentID = errors.New("invalid payment id")
	// ErrStripeNoPaymentsFound is multiple-pay's 400 when none of the listed payments exists.
	ErrStripeNoPaymentsFound = errors.New("no payments found")
	// ErrStripeWebhookUnconfigured is the webhook's 503.
	ErrStripeWebhookUnconfigured = errors.New("stripe webhook is not configured")
	// ErrStripeWebhookRejected is the webhook's empty 400.
	ErrStripeWebhookRejected = errors.New("stripe webhook rejected")
)

// StripeEnvironmentKeys are the STRIPE_* settings effective_integration('stripe')
// falls back to when the instance has no stored override.
type StripeEnvironmentKeys struct {
	PublicKey, SecretKey, WebhookSecret string
}

// StripeRoutes ports stripe_pay, stripe_multiple_pay and stripe_webhook
// (BE/application/views/stripe_views.py) with mark_payment_as_paid for
// payments that already have an invoice.
type StripeRoutes struct {
	store        domain.StripeRoutesStore
	config       domain.SocialConfigurationReader
	availability *StripeAvailability
	env          StripeEnvironmentKeys
	secrets      []string
	client       *stripeapi.Client
	now          func() time.Time
	log          *slog.Logger
	// paid, notifier and publisher run mark_payment_as_paid's invoice flow;
	// bypassToken is DOCUMENT_BYPASS_TOKEN (the task's token without a request).
	paid        domain.PaymentPaidFlowStore
	notifier    *SubscriptionNotifier
	publisher   celery.Publisher
	bypassToken string
}

func NewStripeRoutes(store domain.StripeRoutesStore, config domain.SocialConfigurationReader, env StripeEnvironmentKeys, secretKey string,
	client *stripeapi.Client, now func() time.Time) *StripeRoutes {
	availability := NewStripeAvailability(config, StripeEnvironment{PublicKey: env.PublicKey != "", Secret: env.SecretKey != "",
		Webhook: env.PublicKey != "" || env.SecretKey != "" || env.WebhookSecret != ""}, secretKey)
	return &StripeRoutes{store: store, config: config, availability: availability, env: env, secrets: []string{secretKey}, client: client,
		now: now, log: slog.Default()}
}

// WithPaidFlow lets mark_payment_as_paid create the invoice of an unpaid
// payment, publish print_document_invoice and notify payment.user.
func (s *StripeRoutes) WithPaidFlow(store domain.PaymentPaidFlowStore, notifier *SubscriptionNotifier, publisher celery.Publisher,
	bypassToken string) *StripeRoutes {
	s.paid, s.notifier, s.publisher, s.bypassToken = store, notifier, publisher, bypassToken
	return s
}

// StripeRequest carries the request values the views read.
type StripeRequest struct {
	GroupHeader string
	Audit       domain.LoginAuditContext
	// Authorization is request.headers.get('authorization') (the invoice task's token).
	Authorization *string
}

func (s *StripeRoutes) at() time.Time { return s.now().UTC().Truncate(time.Microsecond) }

// The stripe views' measured edges (stripe-routes.txt): the payment's own load
// in the view, auditlog's refetch of the stored row before the UPDATE, and the
// audit index resolver's reload. mark_payment_as_paid loads the row again
// inside its transaction at the view's own edge.
var (
	stripePayJSONEdges         = paymentJSONEdges{Load: 9935, Save: 9933, Index: 9925}
	stripeMultiplePayJSONEdges = paymentJSONEdges{Load: 9932, Save: 9932, Index: 9926}
	stripeWebhookJSONEdges     = paymentJSONEdges{Load: 9936, Save: 9934, Index: 9926}
)

// stripe_multiple_pay loads each listed payment three times before its save:
// the serializer (to_representation), the loop's get(payment_id=...) and
// mark_payment_as_paid's lock. The serializer runs first, so it is the binding
// load of the route (stripeMultiplePayJSONEdges.Load); the later two edges are
// higher.
const (
	stripeMultiplePayRenderEdge = 9932
	stripeMultiplePayLookupEdge = 9934
)

func stripeQuery(identity domain.ResolvedIdentity, group *string) domain.StripePaymentQuery {
	return domain.StripePaymentQuery{Scope: paymentStateScope(identity), Group: group}
}

// stripeAuditContext is auditlog's actor: the authenticated user, none for anonymous requests.
func stripeAuditContext(identity domain.ResolvedIdentity, audit domain.LoginAuditContext) domain.LoginAuditContext {
	if identity.Actor == nil {
		audit.ActorID, audit.ActorEmail, audit.AdditionalData = nil, nil, nil
		return audit
	}
	return paymentCategoryAuditContext(identity, audit)
}

// ---------------------------------------------------------------------------
// Integration settings (BE/application/utils/stripe_utils.py)
// ---------------------------------------------------------------------------

var errStripeImproperlyConfigured = errors.New("stripe integration credential cannot be decrypted")

// effective is effective_integration('stripe') with decrypt=True.
func (s *StripeRoutes) effective(ctx context.Context) (map[string]any, error) {
	row, err := s.config.SocialConfiguration(ctx)
	if err != nil {
		return nil, err
	}
	if row != nil && row.SelfHosted {
		integrations, err := socialJSON(row.Integrations)
		if err != nil {
			return nil, err
		}
		if dto.PythonTruthy(integrations) {
			all, ok := integrations.(map[string]any)
			if !ok {
				return nil, ErrSocialConfiguration
			}
			if record, present := all["stripe"]; present {
				fields, ok := record.(map[string]any)
				if !ok {
					return nil, ErrSocialConfiguration
				}
				if value, present := fields["settings"]; present && value != nil {
					settings, ok := value.(map[string]any)
					if !ok {
						return nil, ErrSocialConfiguration
					}
					values := map[string]any{}
					for key, item := range settings {
						values[key] = item
					}
					for _, key := range []string{"secret_key", "webhook_secret"} {
						item := values[key]
						if !dto.PythonTruthy(item) {
							values[key] = ""
							continue
						}
						text, ok := item.(string)
						if !ok {
							return nil, ErrSocialConfiguration
						}
						plain, err := DecryptIntegrationSecret(text, s.secrets)
						if err != nil {
							return nil, errStripeImproperlyConfigured
						}
						values[key] = plain
					}
					return values, nil
				}
			}
		}
	}
	env := s.env
	return map[string]any{"public_key": env.PublicKey, "secret_key": env.SecretKey, "webhook_secret": env.WebhookSecret,
		"enabled": env.PublicKey != "" || env.SecretKey != "" || env.WebhookSecret != ""}, nil
}

// enabledValue is value[key] if value['enabled'] else ” (a missing key is a KeyError).
func enabledValue(values map[string]any, key string) (any, error) {
	enabled, present := values["enabled"]
	if !present {
		return nil, ErrSocialConfiguration
	}
	if !dto.PythonTruthy(enabled) {
		return "", nil
	}
	value, present := values[key]
	if !present {
		return nil, ErrSocialConfiguration
	}
	return value, nil
}

// requestKey is stripe_request_options()['api_key']: an empty key raises ImproperlyConfigured.
func (s *StripeRoutes) requestKey(ctx context.Context) (string, error) {
	values, err := s.effective(ctx)
	if err != nil {
		return "", err
	}
	value, err := enabledValue(values, "secret_key")
	if err != nil {
		return "", err
	}
	key, ok := value.(string)
	if !ok || key == "" {
		// A non-string stored key or a disabled/blank one never reaches the SDK.
		return "", domain.ErrStripeServer
	}
	return key, nil
}

// session opens the SDK state of this request lazily (the key is read at each call in Django;
// one request reads the same configuration).
func (s *StripeRoutes) session(ctx context.Context, current **stripeapi.Session) (*stripeapi.Session, error) {
	key, err := s.requestKey(ctx)
	if err != nil {
		return nil, err
	}
	if *current == nil {
		*current = s.client.Session(key)
	}
	return *current, nil
}

// online is online_payments_available(payment.sport_association).
func (s *StripeRoutes) online(ctx context.Context, payment *domain.StripePayment) (bool, error) {
	if !payment.HasAssociation || payment.OwnerOnline == nil {
		return false, domain.ErrStripeServer
	}
	if !*payment.OwnerOnline {
		return false, nil
	}
	return s.availability.DirectCredentialsConfigured(ctx)
}

// ---------------------------------------------------------------------------
// Values
// ---------------------------------------------------------------------------

// cents is int(amount * 100) for a Decimal amount (truncated toward zero).
func cents(amounts ...string) (int64, error) {
	total := new(big.Rat)
	for _, amount := range amounts {
		value, ok := new(big.Rat).SetString(amount)
		if !ok {
			return 0, domain.ErrStripeServer
		}
		total.Add(total, value)
	}
	total.Mul(total, big.NewRat(100, 1))
	quotient := new(big.Int).Quo(total.Num(), total.Denom())
	if !quotient.IsInt64() {
		// Payment.amount is numeric(9, 2) (payment_models.py: max_digits=9): one payment is at most 99999999999 cents, and a body under the size limit cannot list the ~92 million payments an overflow needs.
		return 0, domain.ErrStripeUnreachable
	}
	return quotient.Int64(), nil
}

// attribute is StripeObject attribute access: a missing key is an AttributeError.
func attribute(object stripeapi.Object, name string) (any, error) {
	value, present := object.Lookup(name)
	if !present {
		return nil, domain.ErrStripeServer
	}
	return value, nil
}

func succeeded(object stripeapi.Object) (bool, error) {
	status, err := attribute(object, "status")
	if err != nil {
		return false, err
	}
	return status == "succeeded", nil
}

// equalsInt is Python's value == n for a decoded JSON value.
func equalsInt(value any, n int64) bool {
	switch v := value.(type) {
	case json.Number:
		parsed, ok := new(big.Float).SetPrec(2048).SetString(string(v))
		return ok && parsed.Cmp(new(big.Float).SetInt64(n)) == 0
	case bool:
		return (v && n == 1) || (!v && n == 0)
	}
	return false
}

// clientSecret is payment_intent.client_secret or None.
func clientSecret(object stripeapi.Object) (any, error) {
	value, err := attribute(object, "client_secret")
	if err != nil {
		return nil, err
	}
	if !dto.PythonTruthy(value) {
		return nil, nil
	}
	return json.RawMessage(dto.PythonJSONDumps(value)), nil
}

// stripeID is payment_intent.stripe_id (getattr(self, 'id')) as the nullable
// text the CharField stores: a missing key is the AttributeError (the 500
// page), null is saved as None, and every other value as its str(). A reply's
// nested objects are StripeObjects, so an object id is StripeObject.__str__
// (json.dumps(sort_keys=True, indent=2)) and a list id is Python's list repr
// with each object's StripeObject.__repr__.
func stripeID(object stripeapi.Object) (*string, error) {
	value, present := object.Lookup("id")
	if !present {
		return nil, domain.ErrStripeServer
	}
	switch v := value.(type) {
	case nil:
		return nil, nil
	case string:
		return &v, nil
	case bool, json.Number:
		text := dto.PythonStr(v)
		return &text, nil
	case domain.RequestObject:
		// StripeObject.__str__: json.dumps(sort_keys=True, indent=2).
		text := string(dto.PythonJSONDumpsSortedIndent(v, 2))
		return &text, nil
	case []any:
		// repr(list): nested objects use StripeObject.__repr__.
		text := stripeRepr(v)
		return &text, nil
	}
	return nil, domain.ErrStripeServer
}

// stripeRepr is repr() of an id value: a dict is a StripeObject (the class
// stripe-python builds for a nested object) and a list keeps its items' reprs.
func stripeRepr(value any) string {
	switch v := value.(type) {
	case domain.RequestObject:
		return stripeObjectRepr(v)
	case []any:
		var out strings.Builder
		out.WriteByte('[')
		for i, item := range v {
			if i > 0 {
				out.WriteString(", ")
			}
			out.WriteString(stripeRepr(item))
		}
		out.WriteByte(']')
		return out.String()
	}
	return dto.PythonRepr(value)
}

// stripeObjectRepr is StripeObject.__repr__ with the fixed placeholder address
// (owner decision X18): the class convert_to_stripe_object picks for the
// object's "object" string, that string and "id=<id>" when they are strings,
// then StripeObject.__str__'s JSON.
func stripeObjectRepr(object domain.RequestObject) string {
	parts := []string{"StripeObject"}
	if kind, ok := lookupString(object, "object"); ok {
		if class, known := stripeObjectClasses[kind]; known {
			parts[0] = class
		}
		parts = append(parts, kind)
	}
	if id, ok := lookupString(object, "id"); ok {
		parts = append(parts, "id="+id)
	}
	return "<" + strings.Join(parts, " ") + " at " + pystr.ObjectAddress + "> JSON: " + string(dto.PythonJSONDumpsSortedIndent(object, 2))
}

// lookupString is self.get(key) when it is a str.
func lookupString(object domain.RequestObject, key string) (string, bool) {
	value, _ := object.Lookup(key)
	text, ok := value.(string)
	return text, ok
}

// pythonText is f'{value}' for a nullable text column.
func pythonText(value *string) string {
	if value == nil {
		return "None"
	}
	return *value
}

// prefix is value[:3] (code points); None is a TypeError.
func prefix(value *string) (string, error) {
	if value == nil {
		return "", domain.ErrStripeServer
	}
	runes := []rune(*value)
	if len(runes) > 3 {
		runes = runes[:3]
	}
	return string(runes), nil
}

// methodsValue decodes sport_association.stripe_available_methods (None for SQL or JSON null).
func methodsValue(raw *string) (any, error) {
	if raw == nil {
		return nil, nil
	}
	value, err := dto.ParseProfileTablesJSON([]byte(*raw))
	if err != nil {
		return nil, domain.ErrStripeServer
	}
	return value, nil
}

// ---------------------------------------------------------------------------
// mark_payment_as_paid
// ---------------------------------------------------------------------------

// stripeMarkTransaction is what mark reads and writes in its transaction.
type stripeMarkTransaction interface {
	domain.PaymentStateTransaction
	LockStripePayment(ctx context.Context, id string, group *string) (*domain.StripePayment, error)
}

// mark is mark_payment_as_paid(request or None, payment, ...): atomically the
// locked payment's first supplier invoice is marked paid now; an unpaid
// payment is saved paid now with type 'stripe' (stripeMarkPaid) and, without
// an invoice, runs the invoice flow (stripePaidFlow); after the commit the
// notification is delivered, the on-commit print_document_invoice is
// published and payment.user.user_id is read for the log (no user: an error
// after the commit).
func (s *StripeRoutes) mark(ctx context.Context, identity domain.ResolvedIdentity, request StripeRequest, payment *domain.StripePayment,
	withRequest bool) error {
	if withRequest && payment.UserID == nil && payment.AssociateID == nil {
		return domain.ErrStripeServer
	}
	var tx stripeMarkTransaction
	var err error
	if s.paid != nil && s.notifier != nil && s.publisher != nil {
		tx, err = s.paid.BeginPaymentPaidFlow(ctx)
	} else {
		tx, err = s.store.BeginStripe(ctx)
	}
	if err != nil {
		return err
	}
	defer tx.Rollback()
	row, err := tx.LockStripePayment(ctx, payment.ID, supplierGroup(request.GroupHeader))
	if err != nil {
		return err
	}
	if row == nil {
		return domain.ErrStripeServer
	}
	// mark_payment_as_paid locks the row before it writes anything.
	if err = paymentJSONLoadFailure(ctx, &row.PaymentSaveRow); err != nil {
		return err
	}
	invoice, err := tx.SupplierInvoice(ctx, row.ID)
	if err != nil {
		return err
	}
	now := s.at()
	if invoice != nil {
		changes := map[string][2]string{}
		if !invoice.Paid {
			changes["paid"] = [2]string{"False", "True"}
		}
		if before, after := courseSubscriptionAuditTime(invoice.PaymentDate), courseSubscriptionAuditTime(&now); before != after {
			changes["payment_date"] = [2]string{before, after}
		}
		if err := tx.SaveSupplierInvoice(ctx, invoice.ID, true, &now); err != nil {
			return err
		}
		if err := tx.AppendSupplierInvoiceAudit(ctx, *invoice, changes, stripeAuditContext(identity, request.Audit), now); err != nil {
			return err
		}
	}
	var notification *paymentPaidFlowNotification
	if !row.Paid {
		flow, ok := tx.(domain.PaymentPaidFlowTransaction)
		if !ok {
			return domain.ErrServerComposition
		}
		if err := stripeMarkPaid(ctx, flow, &row.PaymentSaveRow, row.PaymentDate, stripeAuditContext(identity, request.Audit), now); err != nil {
			return err
		}
		if row.InvoiceID == nil {
			if notification, err = s.stripePaidFlow(ctx, flow, identity, request, row.ID, now, withRequest, &row.PaymentSaveRow); err != nil {
				return err
			}
		}
	}
	if err := tx.Commit(); err != nil {
		return err
	}
	if err := notification.deliver(ctx, s.notifier); err != nil {
		return err
	}
	if row.UserID == nil {
		return domain.ErrStripeServer
	}
	return nil
}

// saveIntent is payment.payment_intent_id = value; payment.save() (with
// Payment.save()'s defaults) and its auditlog entry, in its own transaction.
func (s *StripeRoutes) saveIntent(ctx context.Context, identity domain.ResolvedIdentity, request StripeRequest, payment *domain.StripePayment,
	intent *string) error {
	tx, err := s.store.BeginStripe(ctx)
	if err != nil {
		return err
	}
	defer tx.Rollback()
	changes := map[string][2]string{}
	if !samePointer(payment.IntentID, intent) {
		changes["payment_intent_id"] = [2]string{pythonOptional(payment.IntentID), pythonOptional(intent)}
	}
	if err := paymentSaveDefaults(ctx, tx, &payment.PaymentSaveRow, changes); err != nil {
		return err
	}
	if err := tx.SavePaymentIntent(ctx, payment.ID, intent, payment.CategoryID, payment.Description); err != nil {
		return err
	}
	payment.IntentID = intent
	if len(changes) > 0 {
		if err := tx.AppendPaymentAudit(ctx, domain.PaymentArchiveEvent{PaymentID: payment.ID, AssociationID: payment.AssociationID,
			Changes: changes, IndexFallback: payment.IndexFallback, Context: stripeAuditContext(identity, request.Audit), At: s.at()}); err != nil {
			return err
		}
	}
	return tx.Commit()
}

// ---------------------------------------------------------------------------
// stripe/pay/<payment_id>
// ---------------------------------------------------------------------------

var stripeMarked = map[string]any{"data": map[string]any{"msg": "payment mark as payed.", "status": "paid"}}

// Pay follows stripe_pay.
func (s *StripeRoutes) Pay(ctx context.Context, identity domain.ResolvedIdentity, request StripeRequest, rawID string, intentQuery *string) (map[string]any, error) {
	ctx = withPaymentJSONEdges(ctx, stripePayJSONEdges)
	group := supplierGroup(request.GroupHeader)
	query := stripeQuery(identity, group)
	var stripe *stripeapi.Session
	if intentQuery != nil && *intentQuery != "" {
		payment, err := s.store.PaymentByIntent(ctx, *intentQuery, query)
		if err != nil {
			return nil, err
		}
		if payment != nil {
			if err = paymentJSONLoadFailure(ctx, &payment.PaymentSaveRow); err != nil {
				return nil, err
			}
			available, err := s.online(ctx, payment)
			if err != nil {
				return nil, err
			}
			if !available {
				return nil, ErrStripeOffline
			}
			session, err := s.session(ctx, &stripe)
			if err != nil {
				return nil, err
			}
			intent, err := session.RetrievePaymentIntent(ctx, *payment.IntentID)
			if err != nil {
				return nil, err
			}
			done, err := succeeded(intent)
			if err != nil {
				return nil, err
			}
			if done {
				metadata, err := attribute(intent, "metadata")
				if err != nil {
					return nil, err
				}
				if metadata != nil {
					if !payment.Paid {
						if err := s.mark(ctx, identity, request, payment, true); err != nil {
							return nil, err
						}
					}
					keys, ok := metadata.(domain.RequestObject)
					if !ok {
						return nil, domain.ErrStripeServer
					}
					for _, field := range keys {
						id, err := paymentInfoParseUUID(field.Name)
						if err != nil {
							return nil, domain.ErrStripeServer
						}
						row, err := s.store.PaymentByID(ctx, id.String(), query)
						if err != nil {
							return nil, err
						}
						if row != nil {
							if err = paymentJSONLoadFailure(ctx, &row.PaymentSaveRow); err != nil {
								return nil, err
							}
						}
						if row != nil && !row.Paid {
							if err := s.mark(ctx, identity, request, row, true); err != nil {
								return nil, err
							}
						}
					}
					return map[string]any{"data": map[string]any{"msg": "payment already paid."}}, nil
				}
				if !payment.Paid {
					if err := s.mark(ctx, identity, request, payment, true); err != nil {
						return nil, err
					}
					return stripeMarked, nil
				}
			}
		}
	}
	id, err := messageReadsParseUUID(rawID)
	if err != nil {
		return nil, err
	}
	payment, err := s.store.PaymentByID(ctx, id, query)
	if err != nil {
		return nil, err
	}
	if payment == nil {
		return nil, ErrStripePaymentNotFound
	}
	if err = paymentJSONLoadFailure(ctx, &payment.PaymentSaveRow); err != nil {
		return nil, err
	}
	available, err := s.online(ctx, payment)
	if err != nil {
		return nil, err
	}
	if !available {
		return nil, ErrStripeOffline
	}
	if payment.Paid {
		return stripeMarked, nil
	}
	amount, err := cents(payment.Amount)
	if err != nil {
		return nil, err
	}
	var intent stripeapi.Object
	if payment.IntentID != nil && *payment.IntentID != "" {
		session, err := s.session(ctx, &stripe)
		if err != nil {
			return nil, err
		}
		retrieved, err := session.RetrievePaymentIntent(ctx, *payment.IntentID)
		var failure *stripeapi.Error
		switch {
		case errors.As(err, &failure) && failure.InvalidRequest:
			// except InvalidRequestError: payment_intent = None
		case err != nil:
			return nil, err
		default:
			done, err := succeeded(retrieved)
			if err != nil {
				return nil, err
			}
			if done {
				if err := s.mark(ctx, identity, request, payment, true); err != nil {
					return nil, err
				}
				return stripeMarked, nil
			}
			value, err := attribute(retrieved, "amount")
			if err != nil {
				return nil, err
			}
			intent = retrieved
			if !equalsInt(value, amount) {
				intent = nil
				if err := s.saveIntent(ctx, identity, request, payment, nil); err != nil {
					return nil, err
				}
			}
		}
	}
	if intent == nil {
		if payment.AssociateID == nil || payment.UserID == nil || !payment.HasAssociation {
			return nil, domain.ErrStripeServer
		}
		methods, err := methodsValue(payment.Methods)
		if err != nil {
			return nil, err
		}
		description := "Associato: " + pythonText(payment.AssociateFirst) + " " + pythonText(payment.AssociateLast) + " - Utente: " +
			pythonText(payment.UserFirst) + " " + pythonText(payment.UserLast) + " - Pagamento di " + payment.Amount + " euro per " +
			pythonText(payment.Denomination)
		session, err := s.session(ctx, &stripe)
		if err != nil {
			return nil, err
		}
		created, err := session.CreatePaymentIntent(ctx, []stripeapi.Param{{Key: "amount", Value: amount}, {Key: "currency", Value: "eur"},
			{Key: "description", Value: description}, {Key: "payment_method_types", Value: methods}})
		if err != nil {
			return nil, err
		}
		identifier, err := stripeID(created)
		if err != nil {
			return nil, err
		}
		if err := s.saveIntent(ctx, identity, request, payment, identifier); err != nil {
			return nil, err
		}
		intent = created
	}
	secret, err := clientSecret(intent)
	if err != nil {
		return nil, err
	}
	return map[string]any{"data": map[string]any{"client_secret": secret}}, nil
}

// ---------------------------------------------------------------------------
// stripe/multiple-pay
// ---------------------------------------------------------------------------

// paymentIDLookup is UUIDField.to_python for one payment_id__in value: a str
// through uuid.UUID(hex=...), an int or bool through uuid.UUID(int=...)
// (dto.DjangoUUIDLookup); a float, list or dict is not a payment id (400).
func paymentIDLookup(value any) (string, error) {
	if text, ok := value.(string); ok {
		id, err := paymentInfoParseUUID(text)
		if err != nil {
			return "", ErrStripeInvalidPaymentID
		}
		return id.String(), nil
	}
	id, ok := dto.DjangoUUIDLookup(value)
	if !ok {
		return "", ErrStripeInvalidPaymentID
	}
	return id, nil
}

// MultiplePay follows stripe_multiple_pay. The request is checked first
// (multiple_pay_ids): a body that is not an object, a payments value that is
// not a list, an item without a valid payment id and a list naming no stored
// payment each answer 400 with their reason.
func (s *StripeRoutes) MultiplePay(ctx context.Context, identity domain.ResolvedIdentity, request StripeRequest, body any) (map[string]any, error) {
	ctx = withPaymentJSONEdges(ctx, stripeMultiplePayJSONEdges)
	data, ok := body.(domain.RequestObject)
	if !ok {
		return nil, ErrStripePaymentsBody
	}
	var payments any
	if value, present := data.Lookup("payments"); present {
		payments = value
	}
	// Missing, null, empty or another falsy value: no payment named.
	if !dto.PythonTruthy(payments) {
		return nil, ErrStripeNoPayments
	}
	list, ok := payments.([]any)
	if !ok {
		return nil, ErrStripePaymentsNotList
	}
	group := supplierGroup(request.GroupHeader)
	query := stripeQuery(identity, group)
	items := make([]domain.RequestObject, 0, len(list))
	// Payments sent as objects are only a list of ids: the stored rows are loaded and rendered either way.
	_, idsOnly := list[0].(string)
	values := []string{}
	for _, item := range list {
		raw := item
		if !idsOnly {
			object, ok := item.(domain.RequestObject)
			if !ok {
				return nil, ErrStripeInvalidPaymentID
			}
			value, present := object.Lookup("payment_id")
			if !present {
				return nil, ErrStripeInvalidPaymentID
			}
			raw = value
		}
		if raw == nil {
			// payment_id__in drops None in both modes.
			continue
		}
		text, err := paymentIDLookup(raw)
		if err != nil {
			return nil, err
		}
		values = append(values, text)
	}
	if len(values) == 0 {
		// Only nulls: nothing named.
		return nil, ErrStripeNoPayments
	}
	found, err := s.store.PaymentIDs(ctx, values, false, query)
	if err != nil {
		return nil, err
	}
	if len(found) == 0 {
		return nil, ErrStripeNoPaymentsFound
	}
	rendered := make([]any, 0, len(found))
	tx, err := s.store.BeginStripe(ctx)
	if err != nil {
		return nil, err
	}
	for _, id := range found {
		render, err := tx.RenderPayment(ctx, id, group)
		if err != nil {
			tx.Rollback()
			return nil, err
		}
		// PaymentSerializer(payments, many=True).data: the view's first load of
		// each listed row.
		loaded := &render.Payment.InvoicePartyPayment
		if err = paymentJSONTextsFailureAt(loaded.MetaPaymentCategories, loaded.Meta, loaded.Course, stripeMultiplePayRenderEdge); err != nil {
			tx.Rollback()
			return nil, err
		}
		item, err := dto.PaymentStateItem(render)
		if err != nil {
			tx.Rollback()
			return nil, err
		}
		rendered = append(rendered, item)
		// The serialized sport_association (a UUID string or null).
		var association *string
		encoded, err := json.Marshal(item["sport_association"])
		if err == nil {
			err = json.Unmarshal(encoded, &association)
		}
		if err != nil {
			tx.Rollback()
			return nil, err
		}
		var associationValue any
		if association != nil {
			associationValue = *association
		}
		items = append(items, domain.RequestObject{{Name: "payment_id", Value: id}, {Name: "sport_association", Value: associationValue}})
	}
	tx.Rollback()
	// payments_groups: the first association key's payments, in order.
	if len(items) == 0 {
		return nil, domain.ErrStripeServer
	}
	var keys []any
	for _, item := range items {
		value, present := item.Lookup("sport_association")
		if !present {
			return nil, domain.ErrStripeServer
		}
		switch value.(type) {
		case nil, string:
		default:
			// Rendered from a stored row: the serialized sport_association is
			// always a uuid string or null.
			return nil, domain.ErrStripeServer
		}
		keys = append(keys, value)
	}
	first := keys[0]
	var firstGroup []domain.RequestObject
	for index, item := range items {
		if keys[index] == first {
			firstGroup = append(firstGroup, item)
		}
	}
	var checkout any = ""
	if text, ok := first.(string); ok {
		id, err := paymentInfoParseUUID(text)
		if err != nil {
			return nil, domain.ErrStripeServer
		}
		exists, info, err := s.store.AssociationCheckout(ctx, id.String(), paymentStateScope(identity))
		if err != nil {
			return nil, err
		}
		if exists {
			checkout = info
			if info != nil {
				checkout = *info
			}
		}
	}
	var stripe *stripeapi.Session
	var methods any = []any{"card", "sepa_debit"}
	var ids []string
	err = func() error {
		for _, item := range firstGroup {
			value, present := item.Lookup("payment_id")
			if !present {
				return domain.ErrStripeServer
			}
			text, ok := value.(string)
			if !ok {
				// Rendered from a stored row: payment_id is always a uuid string.
				return domain.ErrStripeServer
			}
			id, err := paymentInfoParseUUID(text)
			if err != nil {
				return domain.ErrStripeServer
			}
			ids = append(ids, id.String())
			payment, err := s.store.PaymentByID(ctx, id.String(), query)
			if err != nil {
				return err
			}
			if payment == nil {
				return domain.ErrStripeServer
			}
			// The loop's get(payment_id=...) after the serializer.
			if err = paymentJSONTextsFailureAt(payment.MetaPaymentCategories, payment.Meta, payment.Course, stripeMultiplePayLookupEdge); err != nil {
				return err
			}
			available, err := s.online(ctx, payment)
			if err != nil {
				return err
			}
			if !available {
				return ErrStripeOffline
			}
			stored, err := methodsValue(payment.Methods)
			if err != nil {
				return err
			}
			if stored != nil {
				methods = stored
			}
			if payment.IntentID != nil && *payment.IntentID != "" && !payment.Paid {
				session, err := s.session(ctx, &stripe)
				if err != nil {
					return err
				}
				intent, err := session.RetrievePaymentIntent(ctx, *payment.IntentID)
				if err != nil {
					return err
				}
				done, err := succeeded(intent)
				if err != nil {
					return err
				}
				if done {
					// mark_payment_as_paid(...); continue
					if err := s.mark(ctx, identity, request, payment, true); err != nil {
						return err
					}
				}
			}
		}
		return nil
	}()
	if err != nil {
		return nil, err
	}
	unpaidIDs, err := s.store.PaymentIDs(ctx, ids, true, query)
	if err != nil {
		return nil, err
	}
	var unpaid []*domain.StripePayment
	var amounts []string
	metadata := domain.RequestObject{}
	description := ""
	for _, id := range unpaidIDs {
		payment, err := s.store.PaymentByID(ctx, id, query)
		if err != nil {
			return nil, err
		}
		if payment == nil {
			return nil, domain.ErrStripeServer
		}
		// The unpaid_payments queryset, loaded after the marks.
		if err = paymentJSONTextsFailureAt(payment.MetaPaymentCategories, payment.Meta, payment.Course, stripeMultiplePayLookupEdge); err != nil {
			return nil, err
		}
		unpaid = append(unpaid, payment)
		amounts = append(amounts, payment.Amount)
	}
	amount, err := cents(amounts...)
	if err != nil {
		return nil, err
	}
	for _, payment := range unpaid {
		metadata = append(metadata, domain.RequestField{Name: payment.ID, Value: payment.Amount})
		if payment.AssociateID == nil {
			return nil, domain.ErrStripeServer
		}
		first, err := prefix(payment.AssociateFirst)
		if err != nil {
			return nil, err
		}
		last, err := prefix(payment.AssociateLast)
		if err != nil {
			return nil, err
		}
		description += first + "-" + last + "-€" + payment.Amount + "|"
	}
	session, err := s.session(ctx, &stripe)
	if err != nil {
		return nil, err
	}
	intent, err := session.CreatePaymentIntent(ctx, []stripeapi.Param{{Key: "amount", Value: amount}, {Key: "currency", Value: "eur"},
		{Key: "description", Value: description}, {Key: "payment_method_types", Value: methods}, {Key: "metadata", Value: metadata}})
	if err != nil {
		return nil, err
	}
	identifier, err := stripeID(intent)
	if err != nil {
		return nil, err
	}
	for _, payment := range unpaid {
		if err := s.saveIntent(ctx, identity, request, payment, identifier); err != nil {
			return nil, err
		}
	}
	secret, err := clientSecret(intent)
	if err != nil {
		return nil, err
	}
	return map[string]any{"data": map[string]any{"client_secret": secret, "info": map[string]any{"checkout_info": checkout}},
		"payments": rendered}, nil
}

// ---------------------------------------------------------------------------
// stripe/webhook
// ---------------------------------------------------------------------------

// WebhookSecret is stripe_webhook_secret().
func (s *StripeRoutes) WebhookSecret(ctx context.Context) (string, error) {
	values, err := s.effective(ctx)
	if err != nil {
		return "", err
	}
	value, err := enabledValue(values, "webhook_secret")
	if err != nil {
		return "", err
	}
	if !dto.PythonTruthy(value) {
		return "", ErrStripeWebhookUnconfigured
	}
	secret, ok := value.(string)
	if !ok {
		return "", domain.ErrStripeServer
	}
	return secret, nil
}

// Webhook follows stripe_webhook after the secret: construct_event, then the
// event type. charge.succeeded marks the unpaid payments holding the intent;
// its exceptions are swallowed (200).
func (s *StripeRoutes) Webhook(ctx context.Context, identity domain.ResolvedIdentity, request StripeRequest, payload []byte, signature *string) error {
	ctx = withPaymentJSONEdges(ctx, stripeWebhookJSONEdges)
	secret, err := s.WebhookSecret(ctx)
	if err != nil {
		return err
	}
	event, err := stripeapi.ConstructEvent(payload, signature, secret, s.now())
	switch {
	case errors.Is(err, stripeapi.ErrWebhookPayload), errors.Is(err, stripeapi.ErrWebhookSignature):
		return ErrStripeWebhookRejected
	case err != nil:
		return domain.ErrStripeServer
	}
	kind, present := event.Lookup("type")
	if !present {
		return domain.ErrStripeServer
	}
	if kind != "charge.succeeded" {
		// checkout.session.completed, the platform billing events and anything else: 200.
		return nil
	}
	match, ok, err := chargeIntent(event)
	if err != nil || !ok {
		return err
	}
	payments, err := s.store.PaymentsByIntent(ctx, match, stripeQuery(identity, supplierGroup(request.GroupHeader)))
	if err != nil {
		s.log.Error("stripe webhook: charge.succeeded", "error", err)
		return nil
	}
	if len(payments) == 0 {
		return ErrStripeWebhookRejected
	}
	// The view iterates the matching rows before it marks any of them; a stored
	// value past the load's edge raises inside the view's try and answers 200.
	for index := range payments {
		if err = paymentJSONLoadFailure(ctx, &payments[index].PaymentSaveRow); err != nil {
			s.log.Error("stripe webhook: charge.succeeded", "error", err)
			return nil
		}
	}
	for index := range payments {
		if payments[index].Paid {
			continue
		}
		err = s.mark(ctx, identity, request, &payments[index], false)
		if err != nil {
			// The view's except Exception: logged, the loop stops, 200.
			s.log.Error("stripe webhook: charge.succeeded", "error", err)
			return nil
		}
	}
	return nil
}

// chargeIntent is event['data']['object']['payment_intent'] as a lookup value;
// ok=false is an exception the view swallows (200).
func chargeIntent(event domain.RequestObject) (domain.StripeIntentMatch, bool, error) {
	data, present := event.Lookup("data")
	object, isObject := data.(domain.RequestObject)
	if !present || !isObject {
		return domain.StripeIntentMatch{}, false, nil
	}
	charge, present := object.Lookup("object")
	fields, isObject := charge.(domain.RequestObject)
	if !present || !isObject {
		return domain.StripeIntentMatch{}, false, nil
	}
	value, present := fields.Lookup("payment_intent")
	if !present {
		return domain.StripeIntentMatch{}, false, nil
	}
	switch v := value.(type) {
	case nil:
		return domain.StripeIntentMatch{Null: true}, true, nil
	case string:
		return domain.StripeIntentMatch{Value: v}, true, nil
	case bool, json.Number:
		// CharField.to_python is str(value) for anything that is not a str or None.
		return domain.StripeIntentMatch{Value: dto.PythonStr(v)}, true, nil
	case []any:
		if containsStripeObject(v) {
			// str(list) of a list holding a StripeObject embeds its memory
			// address, so the text equals no stored value.
			return domain.StripeIntentMatch{NoMatch: true}, true, nil
		}
		return domain.StripeIntentMatch{Value: dto.PythonStr(v)}, true, nil
	case domain.RequestObject:
		// The SDK's StripeObject.__str__.
		return domain.StripeIntentMatch{Value: string(dto.PythonJSONDumpsSortedIndent(v, 2))}, true, nil
	}
	return domain.StripeIntentMatch{}, false, nil
}

// containsStripeObject reports whether a decoded JSON list holds an object
// anywhere: the SDK builds each nested dict as a StripeObject, whose repr
// carries a memory address.
func containsStripeObject(list []any) bool {
	for _, item := range list {
		switch v := item.(type) {
		case domain.RequestObject:
			return true
		case []any:
			if containsStripeObject(v) {
				return true
			}
		}
	}
	return false
}
