package dto

import (
	"strings"
	"testing"
	"time"

	"github.com/carbogninalberto/assozeta/BE_GO/internal/domain"
)

// TestCourseSubscriptionMedicalLabelStates pins the certificate rule shared with
// the member list and the dashboard: valid through the expiration day, flagged as
// expiring within MedicalExpiringDays, expired from the day after.
func TestCourseSubscriptionMedicalLabelStates(t *testing.T) {
	now := time.Date(2026, 11, 29, 10, 0, 0, 0, time.UTC)
	born := time.Date(1990, 1, 1, 0, 0, 0, 0, time.UTC)
	id, competitive := "medical", false
	label := func(expiration time.Time) string {
		return CourseSubscriptionMedicalLabel(domain.CourseSubscriptionPerson{
			CreationDate: now, MedicalID: &id, MedicalExpiration: &expiration, MedicalCompetitive: &competitive,
			Associate: &domain.InconsistencyAssociate{BornDate: &born},
		}, now)
	}
	cases := []struct {
		expiration time.Time
		color      string
		text       string
	}{
		{now, "text-warning", "0 giorni rimanenti"},
		{now.AddDate(0, 0, 10), "text-warning", "10 giorni rimanenti"},
		{now.AddDate(0, 0, MedicalExpiringDays), "text-warning", "30 giorni rimanenti"},
		{now.AddDate(0, 0, MedicalExpiringDays+1), "text-success", "31 giorni rimanenti"},
		{now.AddDate(0, 0, -1), "text-danger", "Scaduto da 1 giorno"},
	}
	for _, test := range cases {
		got := label(test.expiration)
		if !strings.HasPrefix(got, `<span class="`+test.color+` `) || !strings.Contains(got, test.text) {
			t.Errorf("expiration %s: label %q, want %s with %q", test.expiration.Format("2006-01-02"), got, test.color, test.text)
		}
	}
}
