package service

import (
	"context"
	"encoding/json"
	"errors"
	"testing"

	"github.com/carbogninalberto/assozeta/BE_GO/internal/domain"
)

// stripeNoRowsStore finds none of the listed payments.
type stripeNoRowsStore struct{ stripeEdgesStore }

func (s *stripeNoRowsStore) PaymentIDs(context.Context, []string, bool, domain.StripePaymentQuery) ([]string, error) {
	return nil, nil
}

// A malformed multiple-pay request answers 400 with its reason, never the 500
// page, and reaches neither a transaction nor Stripe.
func TestStripeMultiplePayRejectsMalformedRequests(t *testing.T) {
	payments := func(value any) domain.RequestObject {
		return domain.RequestObject{{Name: "payments", Value: value}}
	}
	for _, test := range []struct {
		name string
		body any
		want error
	}{
		{name: "list body", body: []any{stripeEdgesID}, want: ErrStripePaymentsBody},
		{name: "missing", body: domain.RequestObject{}, want: ErrStripeNoPayments},
		{name: "null", body: payments(nil), want: ErrStripeNoPayments},
		{name: "empty list", body: payments([]any{}), want: ErrStripeNoPayments},
		{name: "zero", body: payments(json.Number("0")), want: ErrStripeNoPayments},
		{name: "only null ids", body: payments([]any{domain.RequestObject{{Name: "payment_id", Value: nil}}}), want: ErrStripeNoPayments},
		{name: "null item", body: payments([]any{nil}), want: ErrStripeInvalidPaymentID},
		{name: "number", body: payments(json.Number("3")), want: ErrStripePaymentsNotList},
		{name: "string", body: payments("abc"), want: ErrStripePaymentsNotList},
		{name: "object", body: payments(domain.RequestObject{{Name: "payment_id", Value: stripeEdgesID}}), want: ErrStripePaymentsNotList},
		{name: "malformed id", body: payments([]any{"not-a-uuid"}), want: ErrStripeInvalidPaymentID},
		{name: "object without id", body: payments([]any{domain.RequestObject{{Name: "sport_association", Value: "x"}}}),
			want: ErrStripeInvalidPaymentID},
		{name: "float id", body: payments([]any{domain.RequestObject{{Name: "payment_id", Value: json.Number("1.5")}}}),
			want: ErrStripeInvalidPaymentID},
		{name: "object then number", body: payments([]any{domain.RequestObject{{Name: "payment_id", Value: stripeEdgesID}}, json.Number("5")}),
			want: ErrStripeInvalidPaymentID},
	} {
		tx := &stripeEdgesTx{row: stripeEdgesPayment(1)}
		store := &stripeEdgesStore{tx: tx, row: tx.row}
		_, err := stripeEdgesRoutes(store).MultiplePay(context.Background(), domain.ResolvedIdentity{}, StripeRequest{}, test.body)
		if !errors.Is(err, test.want) {
			t.Fatalf("%s: err=%v, want %v", test.name, err, test.want)
		}
		if tx.commits != 0 || tx.rollbacks != 0 {
			t.Fatalf("%s: commits=%d rollbacks=%d, want no transaction", test.name, tx.commits, tx.rollbacks)
		}
	}
}

func TestStripeMultiplePayUnknownIDsAnswerNoPaymentsFound(t *testing.T) {
	tx := &stripeEdgesTx{row: stripeEdgesPayment(1)}
	store := &stripeNoRowsStore{stripeEdgesStore{tx: tx, row: tx.row}}
	routes := NewStripeRoutes(store, stripeEdgesConfig{}, StripeEnvironmentKeys{}, "", nil, nil)
	body := domain.RequestObject{{Name: "payments", Value: []any{stripeEdgesID}}}
	_, err := routes.MultiplePay(context.Background(), domain.ResolvedIdentity{}, StripeRequest{}, body)
	if !errors.Is(err, ErrStripeNoPaymentsFound) {
		t.Fatalf("err=%v, want %v", err, ErrStripeNoPaymentsFound)
	}
	if tx.commits != 0 || tx.rollbacks != 0 {
		t.Fatalf("commits=%d rollbacks=%d, want no transaction", tx.commits, tx.rollbacks)
	}
}
