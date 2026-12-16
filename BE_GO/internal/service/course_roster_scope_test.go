package service

import (
	"context"
	"encoding/json"
	"errors"
	"reflect"
	"sort"
	"testing"
	"time"

	"github.com/carbogninalberto/assozeta/BE_GO/internal/domain"
)

// rosterTx serves one enrolled athlete with full member details.
type rosterTx struct {
	domain.CourseSubscriptionTransaction
	listed bool
}

func rosterText(value string) *string { return &value }

func (t *rosterTx) OwnerAssociation(context.Context, string) (string, error) {
	return "association", nil
}
func (t *rosterTx) Rollback() error { return nil }
func (t *rosterTx) CourseSubscriptions(context.Context, domain.CourseSubscriptionQuery) ([]domain.CourseSubscriptionRow, error) {
	t.listed = true
	return []domain.CourseSubscriptionRow{{ID: "enrolment", CourseID: "course", SubscriptionID: rosterText("subscription"),
		MembershipFee: rosterText("30.00"), Paid: true, MembershipActive: true}}, nil
}
func (t *rosterTx) People(context.Context, []string) (map[string]domain.CourseSubscriptionPerson, error) {
	born := time.Date(2015, 3, 1, 0, 0, 0, 0, time.UTC)
	return map[string]domain.CourseSubscriptionPerson{"subscription": {ID: "subscription", Associate: &domain.InconsistencyAssociate{
		ID: "associate", FirstName: rosterText("Ada"), LastName: rosterText("Neri"), TaxCode: rosterText("TAX"), Email: rosterText("mail"),
		Phone: rosterText("phone"), Address: rosterText("street"), BornDate: &born, BornCity: rosterText("city"), IsMinor: true, Sex: "F"}}}, nil
}
func (t *rosterTx) Installments(context.Context, []string, *string) ([]domain.CourseSubscriptionInstallmentItem, error) {
	return nil, nil
}
func (t *rosterTx) MembershipPayments(context.Context, []string, *string) (map[string][]domain.CourseSubscriptionPayment, error) {
	return nil, nil
}
func (t *rosterTx) Carnets(context.Context, []string) ([]domain.CourseSubscriptionCarnet, error) {
	return nil, nil
}

type rosterStore struct{ tx *rosterTx }

func (s rosterStore) BeginCourseSubscription(context.Context) (domain.CourseSubscriptionTransaction, error) {
	return s.tx, nil
}

func rosterIdentity(collaborator bool, role int, grants ...string) domain.ResolvedIdentity {
	owner := &domain.Account{ID: "owner", Role: domain.RoleAssociation}
	if !collaborator {
		return domain.ResolvedIdentity{Actor: owner, Effective: owner, ScopeUser: owner}
	}
	raw, _ := json.Marshal(grants)
	effective := &domain.Account{ID: "collaborator", Role: domain.RoleCollaborator, CollaboratorRole: role, Permissions: raw}
	return domain.ResolvedIdentity{Actor: effective, Effective: effective, ScopeUser: owner, Collaborator: true}
}

func rosterKeys(value any) []string {
	var object map[string]any
	encoded, _ := json.Marshal(value)
	_ = json.Unmarshal(encoded, &object)
	keys := make([]string, 0, len(object))
	for key := range object {
		keys = append(keys, key)
	}
	sort.Strings(keys)
	return keys
}

var courseOnlyGrants = []string{"association.courses.read", "association.courses.attendance.read", "association.courses.attendance.update"}

func TestCourseRosterListScopesFieldsByPermission(t *testing.T) {
	everything := []string{"auto_renewal", "billed_frequency", "billed_from", "billed_from_day_of_month", "billed_until", "carnets", "course",
		"course_subscription_id", "creation_date", "installments", "medical_label", "membership_active", "membership_fee", "membership_payments",
		"multi_payments", "multiple_quote", "one_fee_payment", "paid", "subscription", "type"}
	withoutPayments := []string{"auto_renewal", "billed_frequency", "billed_from", "billed_from_day_of_month", "billed_until", "carnets", "course",
		"course_subscription_id", "creation_date", "medical_label", "membership_active", "subscription", "type"}
	enrolment := []string{"auto_renewal", "billed_frequency", "billed_from", "billed_from_day_of_month", "billed_until", "carnets", "course",
		"course_subscription_id", "creation_date", "membership_active", "subscription", "type"}
	withPayments := []string{"auto_renewal", "billed_frequency", "billed_from", "billed_from_day_of_month", "billed_until", "carnets", "course",
		"course_subscription_id", "creation_date", "installments", "membership_active", "membership_fee", "membership_payments", "multi_payments",
		"multiple_quote", "one_fee_payment", "paid", "subscription", "type"}
	fullPerson := []string{"address", "address_cap", "address_city", "associate_id", "born_city", "born_date", "email", "family", "family_role",
		"first_name", "is_minor", "last_name", "phone", "sex", "sport_association", "tax_code", "user"}
	namesOnly := []string{"associate_id", "first_name", "last_name"}
	for _, test := range []struct {
		name     string
		identity domain.ResolvedIdentity
		item     []string
		person   []string
	}{
		{"owner", rosterIdentity(false, 0), everything, fullPerson},
		{"full collaborator", rosterIdentity(true, domain.CollaboratorFull), everything, fullPerson},
		{"custom course-only collaborator", rosterIdentity(true, 3, courseOnlyGrants...), enrolment, namesOnly},
		{"only-accounting collaborator", rosterIdentity(true, 2, "association.courses.read", "bookeeping.payments.read"), withPayments, namesOnly},
		{"custom members collaborator", rosterIdentity(true, 3, append(courseOnlyGrants, "association.members.read")...), withoutPayments, fullPerson},
	} {
		t.Run(test.name, func(t *testing.T) {
			service := NewCourseSubscriptions(rosterStore{&rosterTx{}}, func() time.Time { return time.Date(2026, 11, 29, 0, 0, 0, 0, time.UTC) })
			result, err := service.List(context.Background(), test.identity, CourseSubscriptionRequest{}, false)
			if err != nil {
				t.Fatal(err)
			}
			items := result["data"].([]map[string]any)
			if len(items) != 1 {
				t.Fatalf("items = %d", len(items))
			}
			if keys := rosterKeys(items[0]); !reflect.DeepEqual(keys, test.item) {
				t.Errorf("item keys = %v, want %v", keys, test.item)
			}
			subscription := items[0]["subscription"].(map[string]any)
			if keys := rosterKeys(subscription); !reflect.DeepEqual(keys, []string{"associate", "current_year", "subscription_id"}) {
				t.Errorf("subscription keys = %v", keys)
			}
			if keys := rosterKeys(subscription["associate"]); !reflect.DeepEqual(keys, test.person) {
				t.Errorf("associate keys = %v, want %v", keys, test.person)
			}
		})
	}
}

func TestCourseRosterExportNeedsMembersPermission(t *testing.T) {
	for _, test := range []struct {
		name     string
		identity domain.ResolvedIdentity
		allowed  bool
	}{
		{"owner", rosterIdentity(false, 0), true},
		{"full collaborator", rosterIdentity(true, domain.CollaboratorFull), true},
		{"custom course-only collaborator", rosterIdentity(true, 3, courseOnlyGrants...), false},
		{"only-accounting collaborator", rosterIdentity(true, 2, "association.courses.read", "bookeeping.payments.read"), false},
		{"custom members collaborator", rosterIdentity(true, 3, append(courseOnlyGrants, "association.members.read")...), true},
	} {
		t.Run(test.name, func(t *testing.T) {
			tx := &rosterTx{}
			_, err := NewCourseSubscriptions(rosterStore{tx}, time.Now).List(context.Background(), test.identity, CourseSubscriptionRequest{}, true)
			var export *CourseSubscriptionExport
			var denied *domain.PermissionDenied
			switch {
			case test.allowed && !errors.As(err, &export):
				t.Fatalf("err = %v, want the export", err)
			case !test.allowed && (!errors.As(err, &denied) || denied.Detail != "Missing permission: association.members.read"):
				t.Fatalf("err = %v, want the missing members permission", err)
			}
			if tx.listed {
				t.Error("the export refusal must come before any row is read")
			}
		})
	}
}
