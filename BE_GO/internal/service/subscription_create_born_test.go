package service

import (
	"context"
	"encoding/json"
	"errors"
	"testing"
	"time"

	"github.com/carbogninalberto/assozeta/BE_GO/internal/domain"
	"github.com/carbogninalberto/assozeta/BE_GO/internal/dto"
	"github.com/google/uuid"
)

// TestSubscriptionCreateBornDateAnyJSON drives create_subscription's first
// step, _associate_born_date, for every JSON type: a missing, null or blank
// birth date is the 'required' field error, a text dateutil does not read is
// the DD/MM/YYYY format error (both 400, never the 500 page), and a text
// dateutil reads reaches the next key read.
func TestSubscriptionCreateBornDateAnyJSON(t *testing.T) {
	creates := &SubscriptionCreates{now: func() time.Time { return time.Date(2026, 11, 12, 0, 0, 0, 0, time.UTC) }}
	nextKey := dto.PythonStringRepr("new_user_account")
	required, format := dto.PaymentCategoryValidationRequired, dto.SubscriptionCreateDateFormat
	cases := []struct {
		name  string
		value any
		// code: the born_date field error; empty: dateutil reads the text and create_subscription continues.
		code    string
		missing bool
	}{
		{name: "float", value: json.Number("25.5")},
		{name: "float with a zero fraction", value: json.Number("2000.0"), code: format},
		{name: "list", value: []any{"01/01/2000"}, code: format},
		{name: "dict", value: domain.RequestObject{{Name: "d", Value: "01/01/2000"}}, code: format},
		{name: "true", value: true, code: format},
		{name: "text", value: "non una data", code: format},
		{name: "none", value: nil, code: required},
		{name: "empty", value: "", code: required},
		{name: "blank", value: " \t", code: required},
		{name: "missing", missing: true, code: required},
		{name: "integer", value: json.Number("19900315")},
	}
	for _, test := range cases {
		t.Run(test.name, func(t *testing.T) {
			associate := domain.RequestObject{{Name: "born_date", Value: test.value}}
			if test.missing {
				associate = domain.RequestObject{{Name: "first_name", Value: "Rita"}}
			}
			data := domain.RequestObject{{Name: "associate_data", Value: associate}}
			_, err := creates.createSubscription(context.Background(), nil, domain.ResolvedIdentity{}, data, SubscriptionCreateRequest{})
			if test.code == "" {
				var failure *domain.SubscriptionCreateFailure
				if !errors.As(err, &failure) || failure.Text != nextKey {
					t.Fatalf("error %v, want the next key error %q", err, nextKey)
				}
				return
			}
			var invalid *domain.SubscriptionCreateInvalid
			if !errors.As(err, &invalid) {
				t.Fatalf("error %v is not the 400 field error", err)
			}
			if codes := invalid.Fields["born_date"]; len(codes) != 1 || codes[0] != test.code {
				t.Fatalf("born_date codes %v, want [%s]", invalid.Fields, test.code)
			}
		})
	}
}

// TestSubscriptionCreateMinorWithoutTutor covers _require_minor_tutor: only the
// single subscription of subscription/add asks for it, and is_minor follows
// DRF's true values.
func TestSubscriptionCreateMinorWithoutTutor(t *testing.T) {
	creates := &SubscriptionCreates{now: func() time.Time { return time.Date(2026, 11, 12, 0, 0, 0, 0, time.UTC) }}
	nextKey := dto.PythonStringRepr("new_user_account")
	named := domain.RequestObject{{Name: "first_name", Value: "Mario"}, {Name: "last_name", Value: "Rossi"}}
	cases := []struct {
		name    string
		minor   any
		tutor   any
		require bool
		refused bool
	}{
		{name: "minor without tutor", minor: true, require: true, refused: true},
		{name: "minor as text", minor: "true", require: true, refused: true},
		{name: "minor as one", minor: json.Number("1"), require: true, refused: true},
		{name: "blank tutor name", minor: true, require: true, refused: true,
			tutor: domain.RequestObject{{Name: "first_name", Value: " "}, {Name: "last_name", Value: "Rossi"}}},
		{name: "tutor without last name", minor: true, require: true, refused: true,
			tutor: domain.RequestObject{{Name: "first_name", Value: "Mario"}}},
		{name: "named tutor", minor: true, tutor: named, require: true},
		{name: "adult", minor: false, require: true},
		{name: "minor flag text false", minor: "false", require: true},
		{name: "not asked", minor: true},
	}
	for _, test := range cases {
		t.Run(test.name, func(t *testing.T) {
			data := domain.RequestObject{
				{Name: "associate_data", Value: domain.RequestObject{{Name: "born_date", Value: "01/01/2015"}, {Name: "is_minor", Value: test.minor}}},
			}
			if test.tutor != nil {
				data = append(data, domain.RequestField{Name: "associate_tutor_data", Value: test.tutor})
			}
			_, err := creates.createSubscription(context.Background(), nil, domain.ResolvedIdentity{}, data,
				SubscriptionCreateRequest{RequireMinorTutor: test.require})
			var invalid *domain.SubscriptionCreateInvalid
			if test.refused {
				if !errors.As(err, &invalid) || len(invalid.Fields["associate_tutor_data"]) != 1 ||
					invalid.Fields["associate_tutor_data"][0] != dto.SubscriptionCreateMinorTutor {
					t.Fatalf("error %v, want the tutor field error", err)
				}
				return
			}
			if errors.As(err, &invalid) {
				t.Fatalf("unexpected field error %v", invalid.Fields)
			}
			if test.tutor == nil {
				var failure *domain.SubscriptionCreateFailure
				if !errors.As(err, &failure) || failure.Text != nextKey {
					t.Fatalf("error %v, want the next key error %q", err, nextKey)
				}
			}
		})
	}
}

// TestSubscriptionCreatePythonStrOfBornValues records the str() renderings the
// dateutil step relies on; dto.PythonStr is the one implementation.
func TestSubscriptionCreatePythonStrOfBornValues(t *testing.T) {
	cases := []struct {
		value any
		want  string
	}{
		{json.Number("25.5"), "25.5"},
		{json.Number("2000.0"), "2000.0"},
		{json.Number("1e16"), "1e+16"},
		{json.Number("19900315"), "19900315"},
		{json.Number("-0"), "0"},
		{json.Number("123456789012345678901234567890"), "123456789012345678901234567890"},
		{nil, "None"},
		{true, "True"},
		{false, "False"},
		{[]any{"01/01/2000"}, "['01/01/2000']"},
		{domain.RequestObject{{Name: "a", Value: json.Number("1")}}, "{'a': 1}"},
	}
	for _, test := range cases {
		if got := dto.PythonStr(test.value); got != test.want {
			t.Errorf("PythonStr(%v) = %q, want %q", test.value, got, test.want)
		}
	}
}

// TestSubscriptionCreateBornDateNonStringIsInvalid covers AssociateSerializer's
// DateField: strptime of a non-string raises TypeError, the same 'invalid'
// error as a text in another format. A tutor with one is skipped.
func TestSubscriptionCreateBornDateNonStringIsInvalid(t *testing.T) {
	creates := &SubscriptionCreates{}
	object := func(value any) domain.RequestObject {
		return domain.RequestObject{
			{Name: "first_name", Value: "Nina"},
			{Name: "last_name", Value: "Tutelata"},
			{Name: "sex", Value: "F"},
			{Name: "born_date", Value: value},
		}
	}
	for _, value := range []any{json.Number("25.5"), json.Number("2000.0"), true, []any{"x"},
		domain.RequestObject{{Name: "d", Value: "x"}}} {
		_, err := creates.saveAssociate(context.Background(), nil, subscriptionAudit{}, object(value), "association", nil, nil)
		var invalid *domain.SubscriptionCreateInvalid
		if !errors.As(err, &invalid) {
			t.Fatalf("born_date %v: error %v is not the invalid response", value, err)
		}
		codes := invalid.Fields["born_date"]
		if len(codes) != 1 || codes[0] != dto.SubscriptionCreateDateFormat {
			t.Fatalf("born_date %v: codes %v", value, codes)
		}
	}
	minorOf := "minor"
	if saved, err := creates.saveAssociate(context.Background(), nil, subscriptionAudit{}, object([]any{"x"}),
		"association", &minorOf, nil); saved != nil || err != nil {
		t.Fatalf("invalid tutor: saved=%v err=%v", saved, err)
	}
}

// TestSubscriptionCreateGroupPythonUUIDSpellings covers Python's
// uuid.UUID(hex=...), which payment_info already reproduces: Go's uuid.Parse
// wants the 8-4-4-4-12 grouping, while dashes may sit anywhere.
func TestSubscriptionCreateGroupPythonUUIDSpellings(t *testing.T) {
	const canonical = "a1000000-0000-4000-8000-000000714001"
	const spelled = "a1000000-0000-4000-8000-0000007-14001"
	if _, err := uuid.Parse(spelled); err == nil {
		t.Fatalf("uuid.Parse accepts %q; pick a spelling Go rejects", spelled)
	}
	stored, sent := subscriptionCreateGroup(spelled)
	if stored == nil || *stored != canonical || sent != spelled {
		t.Fatalf("stored=%v sent=%q, want %q and %q", stored, sent, canonical, spelled)
	}
}
