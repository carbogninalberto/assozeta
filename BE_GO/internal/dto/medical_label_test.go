package dto

import (
	"testing"
	"time"
)

func TestMissingCertificateCountdown(t *testing.T) {
	day := func(year int, month time.Month, d int) time.Time {
		return time.Date(year, month, d, 0, 0, 0, 0, courseSubscriptionRome)
	}
	enrolled := day(2026, 6, 13)
	season := day(2026, 9, 1)
	for _, test := range []struct {
		born, today time.Time
		want        string
	}{
		{day(2010, 6, 13), day(2026, 9, 7), "Mancante da 86 giorni"},
		{day(2020, 11, 29), day(2026, 11, 28), "Esente per 1 giorno"},
		{day(2020, 11, 29), day(2026, 11, 29), "Mancante da 0 giorni"},
		{day(2020, 11, 29), day(2026, 11, 30), "Mancante da 1 giorno"},
		{day(2020, 2, 29), day(2026, 2, 28), "Mancante da 0 giorni"},
	} {
		got, _, _ := medicalLabel(&test.born, season, &enrolled, nil, nil, test.today)
		if got != test.want {
			t.Errorf("%s on %s: got %q, want %q", test.born, test.today, got, test.want)
		}
	}
}
