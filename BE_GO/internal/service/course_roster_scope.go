package service

import (
	"slices"

	"github.com/carbogninalberto/assozeta/BE_GO/internal/domain"
	"github.com/carbogninalberto/assozeta/BE_GO/internal/dto"
)

// The course roster's member and payment fields follow the permissions of
// the routes that own that data (course_views.course_roster_scope).
const (
	courseRosterPeoplePermission   = "association.members.read"
	courseRosterPaymentsPermission = "bookeeping.payments.read"
)

// courseRosterPaymentFields are the roster fields that describe what was
// paid or is due.
var courseRosterPaymentFields = []string{"paid", "multi_payments", "multiple_quote", "one_fee_payment", "installments",
	"membership_fee", "membership_payments"}

// collaboratorHolds reports whether the identity may read data a collaborator
// permission guards: owners, administrators and FULL collaborators hold every
// permission; other collaborators only their stored grants.
func collaboratorHolds(identity domain.ResolvedIdentity, permission string) (bool, error) {
	if !identity.Collaborator {
		return true, nil
	}
	if identity.Effective == nil {
		return false, nil
	}
	if identity.Effective.CollaboratorRole == domain.CollaboratorFull {
		return true, nil
	}
	grants, err := persistedGrants(identity.Effective.Permissions)
	if err != nil {
		return false, err
	}
	return slices.Contains(grants, permission), nil
}

// courseRosterScope is what a caller may read of a course subscription item.
type courseRosterScope struct{ people, payments bool }

func courseRosterScopeFor(identity domain.ResolvedIdentity) (courseRosterScope, error) {
	people, err := collaboratorHolds(identity, courseRosterPeoplePermission)
	if err != nil {
		return courseRosterScope{}, err
	}
	payments, err := collaboratorHolds(identity, courseRosterPaymentsPermission)
	if err != nil {
		return courseRosterScope{}, err
	}
	return courseRosterScope{people: people, payments: payments}, nil
}

// apply drops the member details (the athlete keeps id and name) and the
// medical label without the members permission, and the payment fields
// without the payments permission.
func (scope courseRosterScope) apply(item map[string]any) {
	if !scope.people {
		delete(item, "medical_label")
		if subscription, ok := item["subscription"].(map[string]any); ok {
			minimal := map[string]any{}
			if associate, ok := subscription["associate"].(dto.InconsistencyAssociate); ok {
				minimal = map[string]any{"associate_id": associate.ID, "first_name": associate.FirstName, "last_name": associate.LastName}
			}
			subscription["associate"] = minimal
		}
	}
	if !scope.payments {
		for _, name := range courseRosterPaymentFields {
			delete(item, name)
		}
	}
}
