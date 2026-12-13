package service

import (
	"encoding/json"
	"testing"

	"github.com/carbogninalberto/assozeta/BE_GO/internal/domain"
	"github.com/carbogninalberto/assozeta/BE_GO/internal/dto"
)

func lessonDetailsJSON(t *testing.T, event string, course *string, locations string) string {
	t.Helper()
	parsed, err := dto.ParseReferenceJSON([]byte(event))
	if err != nil {
		t.Fatalf("parse %s: %v", event, err)
	}
	object, ok := parsed.(domain.RequestObject)
	if !ok {
		t.Fatalf("event %s is not an object", event)
	}
	venues, err := subscriptionLessonLocations(locations)
	if err != nil {
		t.Fatalf("locations %s: %v", locations, err)
	}
	encoded, err := json.Marshal(lessonPlain(subscriptionLessonDetails(object, course, venues)))
	if err != nil {
		t.Fatalf("encode: %v", err)
	}
	return string(encoded)
}

// lessonPlain turns ordered objects into maps, as the handler encodes them.
func lessonPlain(value any) any {
	switch typed := value.(type) {
	case domain.RequestObject:
		result := map[string]any{}
		for _, field := range typed {
			result[field.Name] = lessonPlain(field.Value)
		}
		return result
	case []any:
		result := make([]any, len(typed))
		for i, item := range typed {
			result[i] = lessonPlain(item)
		}
		return result
	}
	return value
}

// The athlete calendar carries the lesson notes, the instructors' names and the
// course venues; malformed props are skipped as the Django view skips them.
func TestSubscriptionLessonDetails(t *testing.T) {
	course := "Nuoto"
	cases := []struct {
		name, event, locations, want string
		course                       *string
	}{
		{"full", `{"title":"Lezione","extendedProps":{"description":"Vasca grande","instructor":[{"value":"1","label":" Ida Bianchi "},{"label":"  "},"x",{"value":"2"}]}}`,
			`[{"title":"Piscina","address":"Via Roma 1"},{"title":null,"address":null}]`,
			`{"course":"Nuoto","description":"Vasca grande","instructors":["Ida Bianchi"],"locations":[{"address":"Via Roma 1","title":"Piscina"},{"address":null,"title":null}]}`,
			&course},
		{"single instructor", `{"extendedProps":{"description":"  ","instructor":{"label":"Ugo"}}}`, `[]`,
			`{"course":"Nuoto","description":null,"instructors":["Ugo"],"locations":[]}`, &course},
		{"no props", `{"title":7,"extendedProps":null}`, ``,
			`{"course":null,"description":null,"instructors":[],"locations":[]}`, nil},
		{"wrong types", `{"extendedProps":{"description":5,"instructor":"Ugo"}}`, `[]`,
			`{"course":"Nuoto","description":null,"instructors":[],"locations":[]}`, &course},
	}
	for _, tc := range cases {
		if got := lessonDetailsJSON(t, tc.event, tc.course, tc.locations); got != tc.want {
			t.Errorf("%s:\n got %s\nwant %s", tc.name, got, tc.want)
		}
	}
}
