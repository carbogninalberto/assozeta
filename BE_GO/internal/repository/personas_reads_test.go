package repository

import (
	"os"
	"strings"
	"testing"
	"unicode"

	"github.com/carbogninalberto/assozeta/BE_GO/internal/domain"
)

func withoutSpace(text string) string {
	return strings.Map(func(r rune) rune {
		if unicode.IsSpace(r) {
			return -1
		}
		return r
	}, text)
}

// The trigram index serves the search only while its expression is the one
// the query uses.
func TestPersonaSearchTextIsTheIndexExpression(t *testing.T) {
	want := withoutSpace(strings.ReplaceAll(personaSearchText, "(a.", "("))
	for _, path := range []string{"../../migrations/business/data/application.create_associate_search_index.sql",
		"../../../BE/application/migrations/0433_associate_search_trgm_idx.py"} {
		source, err := os.ReadFile(path)
		if err != nil {
			t.Fatal(err)
		}
		if !strings.Contains(withoutSpace(string(source)), "gin(("+want+")gin_trgm_ops)") {
			t.Fatalf("%s does not index personaSearchText", path)
		}
	}
}

func TestPersonaSearchWordUsesTheIndexOnlyWhenEquivalent(t *testing.T) {
	for _, test := range []struct {
		pattern        string
		dates          []string
		dated, indexed bool
	}{
		{pattern: "%rossi%", indexed: true},
		{pattern: "%forlì%", indexed: true},
		{pattern: `%a\_b%`, indexed: true},
		{pattern: "%3331234567%", indexed: true}, // longer than any digit run of a date
		{pattern: "%ab%"},                        // pg_trgm needs three characters
		{pattern: "%2010%", dated: true},
		{pattern: "%1234567%", dated: true},
		{pattern: "%city%", dated: true}, // could be in "infinity"
		{pattern: "%bc%", dated: true},
		{pattern: "%σας%", dated: true}, // non-ASCII is kept conservatively
		{pattern: "%12%", dates: []string{"%12/03/2010%"}, dated: true},
		{pattern: "%12345678%", dates: []string{"%12/03/2010%"}},
	} {
		args := personaArgs{}
		word := newPersonaSearchWord(&args, test.pattern, test.dates)
		if word.dated != test.dated || word.indexed != test.indexed || len(args) != 1+len(test.dates) {
			t.Errorf("%s: dated %v indexed %v args %d", test.pattern, word.dated, word.indexed, len(args))
		}
	}
}

func TestPersonaSearchNeedsNoJoinOrGrouping(t *testing.T) {
	search := &domain.PersonaSearch{Term: "mario rossi", Prefix: "mario rossi%", Contains: "%mario rossi%",
		Words: []string{"%mario%", "%rossi%"}, Dates: [][]string{{}, {}}, Permutations: []string{"%rossi mario%", "%mario rossi%"}}
	body, relevance, tutorsCount, args := personaQuery(domain.PersonaQuery{AssociationID: "x", Search: search}, true)
	outer := body[:strings.Index(body, "ANY(ARRAY(")]
	if strings.Contains(body, "GROUP BY") || strings.Contains(outer, "JOIN") {
		t.Fatalf("search joins or groups the associates: %s", body)
	}
	if strings.Count(outer, personaSearchText+" LIKE UPPER(") != 2 || relevance == "" || !strings.Contains(tutorsCount, "*") {
		t.Fatalf("unexpected search SQL: %s", body)
	}
	// association, group, two words, the relevance term/prefix/contains; no permutations.
	if len(args) != 7 {
		t.Fatalf("args %v", args)
	}
}
