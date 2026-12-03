package domain

import (
	"context"
	"errors"
	"time"

	"github.com/carbogninalberto/assozeta/BE_GO/internal/refusal"
)

var (
	// ErrSubscriptionCreateServer is an exception Django raises (the 500 page).
	ErrSubscriptionCreateServer = errors.New("subscription create server error")
	// ErrSubscriptionCreateUnreachable is a state no request or stored row
	// produces (each site names the decoder or constraint that rules it out).
	ErrSubscriptionCreateUnreachable = refusal.AppState("subscription create: unreachable state")
	// ErrSubscriptionCreateDuplicate is DuplicateSubscriptionError (409).
	ErrSubscriptionCreateDuplicate = errors.New("subscription already exists")
)

// SubscriptionCreateInvalid is a 400 whose body is rendered by the handler:
// Fields (serializer.errors codes) or Detail (a ValidationError dict, as is).
type SubscriptionCreateInvalid struct {
	Fields map[string][]string
	Detail map[string]string
}

func (e *SubscriptionCreateInvalid) Error() string { return "invalid subscription data" }

// SubscriptionCreateRaised is a Python exception create_subscription raises
// whose str() the port reconstructs. It still matches
// ErrSubscriptionCreateServer, so subscription/add keeps answering the 500
// page while subscription/renew answers 400 {"status": "error", "msg": Text}.
type SubscriptionCreateRaised struct{ Text string }

func (e *SubscriptionCreateRaised) Error() string { return "subscription create raised: " + e.Text }

func (e *SubscriptionCreateRaised) Is(target error) bool {
	return target == ErrSubscriptionCreateServer
}

// SubscriptionCreateRejected is DRF's ValidationError(<text>): the body is the
// JSON array of the messages the exception carries (list(ValidationError)).
type SubscriptionCreateRejected struct{ Messages []string }

func (e *SubscriptionCreateRejected) Error() string { return "subscription create rejected" }

// SubscriptionCreateSettings are the association and its owner's settings
// create_subscription reads (the owner is request.user for owners and
// collaborators, so both settings sources are the same row).
type SubscriptionCreateSettings struct {
	AssociationID            string  `db:"sport_association_id"`
	OwnerID                  string  `db:"user_id"`
	QuotesEnabled            bool    `db:"enable_quotes_management"`
	SubscriptionFee          string  `db:"subscription_fee"`
	MembershipFee            *string `db:"membership_fee"`
	MultipleSubscriptionFee  bool    `db:"multiple_subscription_fee"`
	MultipleMembershipFee    bool    `db:"multiple_membership_fee"`
	SubscriptionPlans        []byte  `db:"subscription_fee_plans"`
	MembershipPlans          []byte  `db:"membership_fee_plans"`
	StartDay                 int     `db:"subscription_start_day"`
	StartMonth               int     `db:"subscription_start_month"`
	CustomEnd                bool    `db:"custom_end_date"`
	EndDay                   int     `db:"subscription_end_day"`
	EndMonth                 int     `db:"subscription_end_month"`
	SubscriptionDuration     int     `db:"subscription_duration"`
	MembershipDuration       int     `db:"membership_duration"`
	MembershipStartingNumber int64   `db:"membership_starting_number"`
	DefaultMembershipType    *string `db:"default_membership_type"`
	ShowZeroPayments         bool    `db:"show_zero_payments"`
	DefaultPaymentCategory   *string `db:"default_payment_category_id"`
	// DefaultCoursesCategory is default_payment_category_courses (the quick re-subscription).
	DefaultCoursesCategory *string `db:"default_payment_category_courses_id"`
	Denomination           *string `db:"denomination"`
	OwnerEmail             string  `db:"owner_email"`
}

// SubscriptionCreateMember is a user create_subscription continues with
// (request.user, or the new member's account).
type SubscriptionCreateMember struct {
	ID         string `db:"user_id"`
	Role       int    `db:"role"`
	StartDay   int    `db:"subscription_start_day"`
	StartMonth int    `db:"subscription_start_month"`
	CustomEnd  bool   `db:"custom_end_date"`
	EndDay     int    `db:"subscription_end_day"`
	EndMonth   int    `db:"subscription_end_month"`
}

// SubscriptionCreateNewUser is UserSerializer.save()'s account (create_user,
// then the generated username and set_password, saved again).
type SubscriptionCreateNewUser struct {
	ID, TokenUsername, Username, Email, PasswordHash, FirstName, LastName string
	Phone                                                                 *string
	Role                                                                  int
	Joined                                                                time.Time
}

// SubscriptionQuickCertificate is the certificate of one of an associate's subscriptions.
type SubscriptionQuickCertificate struct {
	ID         string     `db:"medical_id"`
	Expiration *time.Time `db:"expiration_date"`
}

// SubscriptionCreateExisting is the first subscription subscription_exists finds.
type SubscriptionCreateExisting struct {
	ID          string     `db:"subscription_id"`
	Start       *time.Time `db:"start_date"`
	End         *time.Time `db:"end_date"`
	AssociateID *string    `db:"associate_id"`
	TaxCode     *string    `db:"tax_code"`
}

// SubscriptionCreatePayment is a payment row Payment.objects.create inserts.
type SubscriptionCreatePayment struct {
	ID, AssociationID, AssociateID, UserID string
	Amount                                 string
	CategoryID, AccountID                  *string
	MetaCategories, Meta                   *string // JSON text or nil
	PaymentDate, Created                   time.Time
}

// SubscriptionCreateRow is the Subscription row Subscription.objects.create inserts.
type SubscriptionCreateRow struct {
	ID, AssociationID, AssociateID, UserID string
	Type, Role, Status                     int64
	MedicalID, PaymentID                   *string
	CustomData, AdditionalFields           *string
	Meta                                   string
	Number                                 string
	SubscriptionType                       *string
	Created                                time.Time
	PreregisteredAt                        *time.Time
	Start, End                             *CalendarDate
	// Renewal stores RenewedUser (the renewed subscription's account, possibly none) instead of UserID.
	Renewal     bool
	RenewedUser *string
}

// SubscriptionRenewalSource is the subscription a preregistration renews, with
// the account of its association.
type SubscriptionRenewalSource struct {
	UserID           *string `db:"user_id"`
	OwnerID          string  `db:"owner_id"`
	AssociateID      *string `db:"associate_id"`
	MedicalID        *string `db:"medical_id"`
	Role             int64   `db:"role"`
	Number           *string `db:"subscription_number"`
	SubscriptionType *string `db:"subscription_type"`
	CustomData       *string `db:"custom_data"`
	AdditionalFields *string `db:"additional_fields"`
}

// SubscriptionGroupedCustomData is the custom data of one earlier subscription of an account.
type SubscriptionGroupedCustomData struct {
	CustomData   string    `db:"custom_data"`
	CreationDate time.Time `db:"creation_date"`
}

// SubscriptionCreateMembership is a SubscriptionMembership row.
type SubscriptionCreateMembership struct {
	ID, SubscriptionID, AssociationID, AssociateID string
	Number                                         string
	Type                                           string
	Price                                          *string
	PaymentID                                      *string
	Created                                        time.Time
	Start, End                                     *CalendarDate
}

// SubscriptionCreateAudit is one auditlog entry. Created entries render the
// stored row (Table/Column) with Overrides; others use Changes. Row is the
// stored key when Key is a spelling of it (the text a client sent for a new
// associate): the entry keeps Key, the row is read with Row.
type SubscriptionCreateAudit struct {
	App, Model, Representation, Table, Column, Key, Row string
	Action                                              int
	Created                                             bool
	Overrides, Changes                                  map[string][2]string
	Association                                         *string
	Path                                                string
	Context                                             LoginAuditContext
	At                                                  time.Time
}

type SubscriptionCreateTransaction interface {
	SubscriptionEditTransaction
	SubscriptionRenewAssociateStore
	// SetGroup is the canonical X-Group-Id of the request (nil: no header). The
	// group-aware manager filters and created rows follow it.
	SetGroup(group *string)
	// Settings is user.sport_association (exactly one live association, else
	// nil) with its owner's settings, the association row locked.
	Settings(ctx context.Context, user string) (*SubscriptionCreateSettings, int, error)
	// custom is the custom_data['type_of_associate'] text of the check_if_subscription_exists call (icontains on custom_data); nil: no filter.
	Existing(ctx context.Context, association string, first, last, tax *string, start, end CalendarDate, custom *string) (*SubscriptionCreateExisting, error)
	FutureRenewal(ctx context.Context, association string, end CalendarDate, tax *string) (bool, error)
	Certificate(ctx context.Context, id string) (found bool, user *string, err error)
	// LinkableCertificate is _linkable_medical_certificates: the certificate by id when it
	// belongs to one of accounts, is the certificate of a subscription of the association, or
	// has no account and no subscription of another association (locked).
	LinkableCertificate(ctx context.Context, id, association string, accounts []string) (found bool, user *string, err error)
	SaveCertificateUser(ctx context.Context, id, user string) error
	// CertificateExpiration is the stored expiration_date of the certificate.
	CertificateExpiration(ctx context.Context, id string) (*time.Time, error)
	// SaveCertificate is MedicalCertificate.save() of the loaded certificate
	// with its user and, when given, a new expiration date.
	SaveCertificate(ctx context.Context, id, user string, expiration *time.Time) error
	Category(ctx context.Context, id *string, association string) (*string, error)
	DefaultBankAccount(ctx context.Context, association string) (*string, error)
	ReusablePayments(ctx context.Context, associate, association, amount string, day time.Time) ([]string, bool, error)
	// NewestReusablePayment is the newest of those rows as order_by('-creation_date').first() reads it, the database breaking a tie.
	NewestReusablePayment(ctx context.Context, associate, association, amount string, day time.Time) (*string, error)
	PaymentAmount(ctx context.Context, id string) (string, error)
	InsertPayment(ctx context.Context, row SubscriptionCreatePayment) error
	LatestNumber(ctx context.Context, association string) (*string, error)
	InsertSubscription(ctx context.Context, row SubscriptionCreateRow) error
	InsertMembership(ctx context.Context, row SubscriptionCreateMembership) error
	InsertRelation(ctx context.Context, associate, tutor string) (int64, error)
	// MarkRelationPrimary is AssociateTutorRelation.save() of get_main_tutor:
	// the first relation without a primary one becomes primary.
	MarkRelationPrimary(ctx context.Context, id int64) error
	AuditEntry(ctx context.Context, entry SubscriptionCreateAudit) error
	// QuickAssociate is Associate.objects.get(associate_id=id): a live row (nil when none).
	QuickAssociate(ctx context.Context, id string) (*SubscriptionEditAssociate, error)
	// InsertFamily is Family.objects.create(type=kind) with its create entry.
	InsertFamily(ctx context.Context, id, kind string, audit LoginAuditContext, at time.Time) error
	// InsertAssociateAttempt is Associate.objects.create(associate_id=..., ...)
	// inside transaction.atomic(): the INSERT runs in a savepoint, so a row the
	// database refuses leaves nothing behind and the psycopg2 IntegrityError text
	// (*AssociateIntegrityError) is reported for the serializer's fallbacks.
	InsertAssociateAttempt(ctx context.Context, row SubscriptionEditAssociate) error
	// ExistsStatement runs a complete statement (literals inlined) inside a savepoint and reports whether it
	// returned a row. A server error rolls the savepoint back and is returned as it is (*pgconn.PgError).
	ExistsStatement(ctx context.Context, statement string) (bool, error)
	// RenderPayment is what PaymentSerializer reads for a stored payment.
	RenderPayment(ctx context.Context, id string) (PaymentStateRender, error)
	// QuickAssociationExists is SportAssociation.objects.get(sport_association_id=id) finding a row.
	QuickAssociationExists(ctx context.Context, id string) (bool, error)
	// QuickCertificates are the certificates of Subscription.objects.filter(associate=...), one per subscription.
	QuickCertificates(ctx context.Context, associate string) ([]SubscriptionQuickCertificate, error)
	// CreatePlaceholderDocument is Document.objects.create(filename=...) with its create entry.
	CreatePlaceholderDocument(ctx context.Context, document NewDocument, actorAssociation *string, audit LoginAuditContext, at time.Time) error
	// DeletePlaceholderDocument is document.delete() of a placeholder Document the view abandons
	// (its storage write failed): the row and auditlog's delete entry.
	DeletePlaceholderDocument(ctx context.Context, document NewDocument, actorAssociation *string, audit LoginAuditContext, at time.Time) error
	// InsertPlaceholderCertificate is MedicalCertificate.objects.create(expiration_date=..., user=..., document=...).
	InsertPlaceholderCertificate(ctx context.Context, id, user, document string, expiration, created time.Time) error
	// InsertSignature is Signature.objects.create(signature=data, user=user) with its create entry.
	InsertSignature(ctx context.Context, id, user, data string, audit LoginAuditContext, at time.Time) error
	// SaveSubscriptionSignature is save(update_fields=['signature_url', 'signature_storage_key']) of the new subscription.
	SaveSubscriptionSignature(ctx context.Context, id, association string, url, key *string, audit LoginAuditContext, at time.Time) error
	// MemberByUsername is User.objects.get(username=...) (live users).
	MemberByUsername(ctx context.Context, username string) (*SubscriptionCreateMember, error)
	// MemberByEmail is User.objects.filter(email=email).first() (live users, by key).
	MemberByEmail(ctx context.Context, email string) (*SubscriptionCreateMember, error)
	// Member is the user's role and season settings.
	Member(ctx context.Context, id string) (*SubscriptionCreateMember, error)
	// GroupedCustomData are the two latest subscriptions of the user whose custom data text contains
	// 'asd-o-ssd' or 'scuola-asc' in any case, newest first.
	GroupedCustomData(ctx context.Context, user string) ([]SubscriptionGroupedCustomData, error)
	// NewestGroupedCustomData is the newest of those subscriptions as order_by('-creation_date').first()
	// reads it, the database breaking a tie.
	NewestGroupedCustomData(ctx context.Context, user string) (*SubscriptionGroupedCustomData, error)
	// RenewalSource is Subscription.objects.filter(subscription_id=id, sport_association=association).first().
	RenewalSource(ctx context.Context, id, association string) (*SubscriptionRenewalSource, error)
	// InsertNewUser writes the account with its create entry (TokenUsername) and the username update entry.
	InsertNewUser(ctx context.Context, user SubscriptionCreateNewUser, audit LoginAuditContext) error
}

type SubscriptionCreateStore interface {
	BeginSubscriptionCreate(ctx context.Context) (SubscriptionCreateTransaction, error)
}

// SubscriptionNotificationStore persists NotificationManager's broadcast rows.
type SubscriptionNotificationStore interface {
	// ValidateBroadcast is validate_broadcast's rows: the broadcast (created
	// when missing) and the user's subscription; subscribed reports a new one.
	ValidateBroadcast(ctx context.Context, user, name string, audit LoginAuditContext, at time.Time) (subscribed bool, err error)
}
