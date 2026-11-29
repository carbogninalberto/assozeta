package service

import (
	"context"
	"sync"
	"testing"
	"time"

	"github.com/carbogninalberto/assozeta/BE_GO/internal/domain"
)

// stripeNumberingLedger is the association's committed invoice numbers and
// its pg_advisory_xact_lock: a transaction holds the lock until it commits.
type stripeNumberingLedger struct {
	advisory sync.Mutex
	mu       sync.Mutex
	numbers  []int64
}

// stripeNumberingTx is one mark_payment_as_paid transaction for one payment
// of a cart: it reads the committed maximum and stages its own invoice until
// the commit.
type stripeNumberingTx struct {
	*paymentPaidFlowDescriptionFake
	t       *testing.T
	ledger  *stripeNumberingLedger
	held    bool
	pending *int64
}

func (f *stripeNumberingTx) LockInvoiceNumbering(ctx context.Context, association string) error {
	f.ledger.advisory.Lock()
	f.held = true
	return nil
}

func (f *stripeNumberingTx) MaxInvoiceNumberCreated(ctx context.Context, association string, group *string, from, to time.Time) (*int64, error) {
	if !f.held {
		f.t.Error("the invoice number was read without the association's numbering lock")
	}
	f.ledger.mu.Lock()
	var latest *int64
	for _, number := range f.ledger.numbers {
		if latest == nil || number > *latest {
			value := number
			latest = &value
		}
	}
	f.ledger.mu.Unlock()
	// Widen the window between the read and the commit, as a slow statement would.
	time.Sleep(2 * time.Millisecond)
	return latest, nil
}

func (f *stripeNumberingTx) CreateInvoice(ctx context.Context, create domain.InvoiceGenerateCreate, overrides map[string]string,
	audit domain.LoginAuditContext, at time.Time) error {
	number := create.Number
	f.pending = &number
	return nil
}

func (f *stripeNumberingTx) commit() {
	f.ledger.mu.Lock()
	if f.pending != nil {
		f.ledger.numbers = append(f.ledger.numbers, *f.pending)
	}
	f.ledger.mu.Unlock()
	if f.held {
		f.held = false
		f.ledger.advisory.Unlock()
	}
}

// The webhook, the payment page and the paid check mark a cart's payments
// paid in separate transactions at the same time: every receipt still gets
// its own progressive number (they used to read the same maximum and share it).
func TestStripePaidFlowConcurrentCartNumbersAreUnique(t *testing.T) {
	const payments = 8
	ledger := &stripeNumberingLedger{numbers: []int64{89}}
	stripe := &StripeRoutes{now: func() time.Time { return time.Date(2026, 11, 28, 12, 0, 0, 0, time.UTC) }}
	start := make(chan struct{})
	errs := make(chan error, payments)
	var wg sync.WaitGroup
	for range payments {
		wg.Add(1)
		go func() {
			defer wg.Done()
			tx := &stripeNumberingTx{t: t, ledger: ledger, paymentPaidFlowDescriptionFake: &paymentPaidFlowDescriptionFake{
				stored: domain.PaymentStateRow{PaymentSaveRow: domain.PaymentSaveRow{ID: "payment", AssociationID: "association",
					CategoryID: descriptionValueText("category"), CategoryName: descriptionValueText("Categoria"),
					Description: descriptionValueText("Quota Corso")}}}}
			defer tx.commit()
			<-start
			if _, err := stripe.stripePaidFlow(context.Background(), tx, domain.ResolvedIdentity{}, StripeRequest{}, "payment",
				time.Now(), false, nil); err != nil {
				errs <- err
			}
		}()
	}
	close(start)
	wg.Wait()
	close(errs)
	for err := range errs {
		t.Fatalf("stripePaidFlow: %v", err)
	}
	seen := map[int64]bool{}
	for _, number := range ledger.numbers[1:] {
		if seen[number] {
			t.Fatalf("receipt number %d allocated twice: %v", number, ledger.numbers)
		}
		seen[number] = true
	}
	for number := int64(90); number < 90+payments; number++ {
		if !seen[number] {
			t.Fatalf("receipt numbers are not progressive: %v", ledger.numbers)
		}
	}
}
