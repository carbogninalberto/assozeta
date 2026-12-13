package service

import (
	"context"
	"encoding/base64"
	"strings"
	"testing"
	"time"

	"github.com/carbogninalberto/assozeta/BE_GO/internal/domain"
)

type paymentExportFakeStore struct {
	payments      []domain.PaymentExportRow
	filter        domain.PaymentReadsFilter
	coursesFilter domain.PaymentReadsFilter
}

func (s *paymentExportFakeStore) ScopedAssociation(context.Context, string, *string) (*domain.PaymentExportAssociation, error) {
	name := "Associazione"
	return &domain.PaymentExportAssociation{ID: "assoc-1", Denomination: &name}, nil
}

func (s *paymentExportFakeStore) Payments(_ context.Context, filter domain.PaymentReadsFilter) ([]domain.PaymentExportRow, error) {
	s.filter = filter
	return s.payments, nil
}

func (s *paymentExportFakeStore) Courses(_ context.Context, filter domain.PaymentReadsFilter) (map[string]domain.PaymentExportCourse, error) {
	s.coursesFilter = filter
	return map[string]domain.PaymentExportCourse{}, nil
}

func (s *paymentExportFakeStore) Transfers(context.Context, string, time.Time, time.Time) ([]domain.PaymentExportTransfer, error) {
	return nil, nil
}

func (s *paymentExportFakeStore) Balances(context.Context, []string, time.Time, *string) (map[string]string, error) {
	return map[string]string{}, nil
}

func (s *paymentExportFakeStore) CategoryNames(context.Context, string) (map[string]string, error) {
	return map[string]string{"cat-1": "Quote"}, nil
}

func paymentExportFile(t *testing.T, result any) (string, string) {
	t.Helper()
	outer, ok := result.(domain.RequestObject)
	if !ok {
		t.Fatalf("result is %T", result)
	}
	data, _ := outer.Lookup("data")
	object := data.(domain.RequestObject)
	file, _ := object.Lookup("file")
	kind, _ := object.Lookup("type")
	raw, err := base64.StdEncoding.DecodeString(file.(string))
	if err != nil {
		t.Fatal(err)
	}
	return kind.(string), string(raw)
}

// The CSV export renders the same rows the xlsx export accepts: meta entries
// without a payment_category_id (or a meta stored as JSON text) are skipped
// instead of failing the whole export.
func TestPaymentExportCSVToleratesMetaWithoutCategoryID(t *testing.T) {
	text := func(value string) *string { return &value }
	created := time.Date(2026, 11, 1, 9, 0, 0, 0, time.UTC)
	store := &paymentExportFakeStore{payments: []domain.PaymentExportRow{
		{ID: "p1", Type: "cash", Amount: "10.00", CreationDate: created, Description: text("Uno"),
			MetaCategories: text(`[{"amount": 2, "subject": 0}, {"payment_category_id": "cat-1", "amount": 3}]`)},
		{ID: "p2", Type: "cash", Amount: "4.00", CreationDate: created, Description: text("Due"),
			MetaCategories: text(`"[{\"payment_category_id\": \"cat-1\"}]"`)},
	}}
	export := NewPaymentExport(store, func() time.Time { return created })
	for _, mode := range []string{"csv", "xlsx"} {
		request := PaymentReadsRequest{
			Identity: domain.ResolvedIdentity{ScopeUser: &domain.Account{ID: "user-1", Role: domain.RoleAssociation}},
			Query:    domain.RequestObject{{Name: "m", Value: mode}},
		}
		result, err := export.Export(context.Background(), request)
		if err != nil {
			t.Fatalf("m=%s: %v", mode, err)
		}
		kind, file := paymentExportFile(t, result)
		if kind != mode {
			t.Fatalf("m=%s: type %q", mode, kind)
		}
		if mode == "csv" {
			lines := strings.Split(strings.TrimRight(file, "\r\n"), "\r\n")
			if len(lines) != 3 {
				t.Fatalf("csv lines = %d: %q", len(lines), file)
			}
			if !strings.Contains(lines[1], ",Quote,") && !strings.Contains(lines[2], ",Quote,") {
				t.Fatalf("csv does not name the meta category: %q", file)
			}
		}
		if store.filter.AssociationID != "assoc-1" || store.coursesFilter.AssociationID != "assoc-1" {
			t.Fatalf("m=%s: export not scoped to the association: payments %+v, courses %+v", mode, store.filter, store.coursesFilter)
		}
	}
}
