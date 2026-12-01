package repository

import (
	"context"
	"fmt"
	"slices"
	"strings"
	"time"
	"unicode/utf8"

	"github.com/carbogninalberto/assozeta/BE_GO/internal/domain"
	"github.com/jmoiron/sqlx"
)

type Personas struct{ db *sqlx.DB }

func NewPersonas(db *sqlx.DB) *Personas { return &Personas{db: db} }

var _ domain.PersonasStore = (*Personas)(nil)

func (r *Personas) OwnerAssociation(ctx context.Context, owner string) (string, error) {
	// User.sport_association: SportAssociation.objects (live) by user, never scoped.
	return paymentCategoryAssociation(ctx, r.db, owner, nil, false)
}

func personaColumns(alias string) string {
	columns := []string{"associate_id", "user_id", "sport_association_id", "picture_path", "first_name", "last_name", "sex",
		"tax_code", "born_date", "born_city", "address_city", "address", "address_cap", "nationality", "nationality_residence",
		"email", "phone", "phone_2", "phone_3", "phone_4", "phone_label", "phone_2_label", "phone_3_label", "phone_4_label",
		"is_minor", "disabled", "draft", "group_id", "deleted", "family_id", "family_role", "id_number", "creation_date",
		"migrated", "notes"}
	for i, column := range columns {
		columns[i] = alias + "." + column
	}
	return strings.Join(columns, ", ")
}

// personaSearchFields are get_controlled_searchable_fields(Associate): every
// concrete non-relation field as Django's icontains operand (`field::text`; a
// timestamptz renders in the connection's UTC zone). personaTutorSearchFields
// are its tutors__{first_name,last_name,tax_code,email,phone} lookups.
var personaSearchFields = []string{"a.associate_id::text", "a.picture_path::text", "a.first_name::text", "a.last_name::text",
	"a.sex::text", "a.tax_code::text", "a.born_date::text", "a.born_city::text", "a.address_city::text", "a.address::text",
	"a.address_cap::text", "a.nationality::text", "a.nationality_residence::text", "a.email::text", "a.phone::text",
	"a.phone_2::text", "a.phone_3::text", "a.phone_4::text", "a.phone_label::text", "a.phone_2_label::text",
	"a.phone_3_label::text", "a.phone_4_label::text", "a.is_minor::text", "a.disabled::text", "a.draft::text",
	"a.deleted::text", "a.family_role::text", "a.id_number::text", personaCreationText, "a.migrated::text", "a.notes::text"}

var personaTutorSearchFields = []string{"t5.first_name::text", "t5.last_name::text", "t5.tax_code::text", "t5.email::text",
	"t5.phone::text"}

const personaCreationText = "((a.creation_date AT TIME ZONE 'UTC')::text || '+00')"

// Fields whose name contains 'date' or 'created' take the date variations.
var personaDateFields = []string{"a.born_date::text", personaCreationText}

// personaSearchText is the expression of the associate_search_trgm_idx trigram
// index (application migration 0433): the search fields other than the date
// fields (whose text depends on DateStyle, so they cannot be indexed) joined
// by U+001F and upper-cased. UPPER works character by character and no search
// pattern contains U+001F (words are \w+ runs, date variations digits and
// . / -), so the text matches a pattern exactly when one of the fields does.
var personaSearchText = func() string {
	parts := []string{}
	for _, field := range personaSearchFields {
		if !slices.Contains(personaDateFields, field) {
			parts = append(parts, "COALESCE("+field+", '')")
		}
	}
	return "UPPER(" + strings.Join(parts, ` || E'\x1f' || `) + ")"
}()

// personaDateWord reports whether a search word can match the ISO text of a
// date field: upper-cased, that text holds only digits, - : . + and space and
// the letters of BC and (-)infinity, and its digit runs are at most 7 long
// (years up to 5874897). Any other ASCII character rules a word out; other
// characters are kept conservatively.
func personaDateWord(word string) bool {
	digits := true
	for _, r := range word {
		switch {
		case r >= '0' && r <= '9':
		case r < utf8.RuneSelf && !strings.ContainsRune("bcinftyBCINFTY", r):
			return false
		default:
			digits = false
		}
	}
	return !digits || len(word) <= 7
}

// personaOrderColumns resolve domain.PersonaOrderFields to columns or annotations.
var personaOrderColumns = func() map[string]string {
	columns := map[string]string{"pk": "a.associate_id", "is_tutor_annotated": personaIsTutor, "tutors_count": personaTutorsCount}
	for _, name := range domain.PersonaOrderFields {
		if _, ok := columns[name]; ok {
			continue
		}
		switch name {
		case "user", "sport_association", "group", "family":
			columns[name] = "a." + name + "_id"
		default:
			columns[name] = "a." + name
		}
	}
	return columns
}()

const personaIsTutor = `EXISTS(SELECT 1 FROM application_associatetutorrelation u WHERE u.tutor_id=a.associate_id)`

// personaTutorsCount is Count('tutor_relations').
const personaTutorsCount = `(SELECT COUNT(*) FROM application_associatetutorrelation r WHERE r.associate_id=a.associate_id)`

// personaTutorRows are the tutor relations joined to their tutor t5: the
// search's second tutor join.
const personaTutorRows = ` FROM application_associatetutorrelation t4
 LEFT JOIN application_associate t5 ON t5.associate_id=t4.tutor_id`

type personaArgs []any

func (a *personaArgs) add(value any) string {
	*a = append(*a, value)
	return fmt.Sprintf("$%d", len(*a))
}

func personaLike(field, parameter string) string {
	return "UPPER(" + field + ") LIKE UPPER(" + parameter + ")"
}

// personaSearchWord is one bound search word: its pattern parameter, its date
// variation parameters, whether it can match a date field itself and whether
// the trigram index serves it.
type personaSearchWord struct {
	pattern        string
	dates          []string
	dated, indexed bool
}

func newPersonaSearchWord(args *personaArgs, pattern string, variations []string) personaSearchWord {
	word := strings.ReplaceAll(strings.TrimSuffix(strings.TrimPrefix(pattern, "%"), "%"), `\`, "")
	bound := personaSearchWord{pattern: args.add(pattern), dated: personaDateWord(word)}
	for _, variation := range variations {
		bound.dates = append(bound.dates, args.add(variation))
	}
	// pg_trgm needs three characters; a shorter word scans the whole index.
	bound.indexed = !bound.dated && len(bound.dates) == 0 && utf8.RuneCountInString(word) >= 3
	return bound
}

// personaSearchCondition is sqlite_search's filter on a row of a (tutor: on a
// row of a joined to one tutor t5): each word in a field, or a date variation
// of it in a date field. An indexed word is matched on personaSearchText, the
// others field by field (the first matching field ends the scan); the two are
// equivalent. Date fields are skipped for a word that cannot match them.
// sqlite_search also ORs in the joined word sequences over the
// name/address/city/notes fields (search.Permutations); a field containing a
// sequence contains each of its words, so those terms never add a row.
func personaSearchCondition(words []personaSearchWord, tutor bool) string {
	conditions := make([]string, len(words))
	for i, word := range words {
		terms := []string{}
		if word.indexed {
			terms = append(terms, personaSearchText+" LIKE UPPER("+word.pattern+")")
		} else {
			for _, field := range personaSearchFields {
				if word.dated || !slices.Contains(personaDateFields, field) {
					terms = append(terms, personaLike(field, word.pattern))
				}
			}
		}
		for _, variation := range word.dates {
			for _, field := range personaDateFields {
				terms = append(terms, personaLike(field, variation))
			}
		}
		if tutor {
			for _, field := range personaTutorSearchFields {
				terms = append(terms, personaLike(field, word.pattern))
			}
		}
		conditions[i] = "(" + strings.Join(terms, " OR ") + ")"
	}
	return "(" + strings.Join(conditions, " AND ") + ")"
}

// personaTutorSource is FROM ... for the tutor relations t4 and their tutors
// t5 that can add rows. A tutor adds a row only when a word is in one of its
// fields (otherwise the row matches on its own fields), so when every word is
// indexed the tutors are looked up by their personaSearchText (a superset of
// their tutor fields) through the trigram index; otherwise every relation is
// read.
func personaTutorSource(words []personaSearchWord) string {
	text := strings.ReplaceAll(personaSearchText, "(a.", "(t5.")
	terms := make([]string, len(words))
	for i, word := range words {
		if !word.indexed {
			return personaTutorRows
		}
		terms[i] = text + " LIKE UPPER(" + word.pattern + ")"
	}
	return " FROM application_associate t5 JOIN application_associatetutorrelation t4 ON t4.tutor_id=t5.associate_id AND (" +
		strings.Join(terms, " OR ") + ")"
}

// personaQuery builds FROM ... WHERE for get_queryset, the relevance
// expression when searched and ordered by it (its parameters are bound only
// then: PostgreSQL cannot type unused parameters) and the tutors_count
// expression. Django's search joins the tutors a second time (a new
// multi-valued join after the Count annotation) and applies distinct(): a row
// matches on its own fields or together with one of its tutors, and
// tutors_count becomes relations x matching tutor rows. Both are evaluated per
// associate here, so the rows need no join and no GROUP BY.
func personaQuery(query domain.PersonaQuery, ordered bool) (string, string, string, personaArgs) {
	args := personaArgs{}
	association, group := args.add(query.AssociationID), args.add(query.GroupID)
	where := []string{"NOT a.deleted", "a.sport_association_id=" + association, "(" + group + "::uuid IS NULL OR a.group_id=" + group + "::uuid)"}
	relevance, tutorsCount := "", personaTutorsCount
	if search := query.Search; search != nil && len(search.Words) > 0 {
		words := make([]personaSearchWord, len(search.Words))
		for i, pattern := range search.Words {
			words[i] = newPersonaSearchWord(&args, pattern, search.Dates[i])
		}
		// The rows matching through a tutor are an uncorrelated set (the inner
		// a shadows the outer one), so the outer rows are still found through
		// the indexes.
		where = append(where, "("+personaSearchCondition(words, false)+"\n OR a.associate_id = ANY(ARRAY(SELECT t4.associate_id"+
			personaTutorSource(words)+"\n JOIN application_associate a ON a.associate_id=t4.associate_id WHERE "+
			personaSearchCondition(words, true)+")))")
		tutorsCount = "(" + personaTutorsCount + " * (SELECT COUNT(*)" + personaTutorRows +
			"\n WHERE t4.associate_id=a.associate_id AND " + personaSearchCondition(words, true) + "))"
	}
	if search := query.Search; search != nil && ordered && personaOrdersByRelevance(query.Order) {
		term, prefix, contains := args.add(search.Term), args.add(search.Prefix), args.add(search.Contains)
		cases := []string{}
		for _, field := range []string{"a.first_name::text", "a.last_name::text", "a.tax_code::text"} {
			cases = append(cases, "WHEN UPPER("+field+") = UPPER("+term+") THEN 10.0",
				"WHEN "+personaLike(field, prefix)+" THEN 7.0", "WHEN "+personaLike(field, contains)+" THEN 4.0")
		}
		relevance = "(CASE " + strings.Join(cases, " ") + " ELSE 1.0 END)"
	}
	for _, tutor := range query.IsTutor {
		if tutor {
			where = append(where, personaIsTutor)
		} else {
			where = append(where, "NOT "+personaIsTutor)
		}
	}
	if query.BornOnOrBefore != nil {
		where = append(where, "a.born_date <= "+args.add(query.BornOnOrBefore.Format("2006-01-02"))+"::date")
	}
	if query.BornOnOrAfter != nil {
		where = append(where, "a.born_date >= "+args.add(query.BornOnOrAfter.Format("2006-01-02"))+"::date")
	}
	if query.ID != nil {
		where = append(where, "a.associate_id="+args.add(*query.ID)+"::uuid")
	}
	return " FROM application_associate a\n WHERE " + strings.Join(where, " AND "), relevance, tutorsCount, args
}

func (r *Personas) CountPersonas(ctx context.Context, query domain.PersonaQuery) (int64, error) {
	body, _, _, args := personaQuery(query, false)
	var count int64
	err := r.db.GetContext(ctx, &count, "SELECT COUNT(*)"+body, args...)
	return count, err
}

func (r *Personas) Personas(ctx context.Context, query domain.PersonaQuery, limit, offset int64) ([]domain.PersonaListed, error) {
	body, relevance, tutorsCount, args := personaQuery(query, true)
	sql := "SELECT " + personaColumns("a") + ", " + personaIsTutor + " AS is_tutor_annotated" + body
	switch order := query.Order; {
	case order != nil && order.Random:
		sql += " ORDER BY RANDOM()"
	case order != nil:
		expression := personaOrderColumns[order.Key]
		switch order.Key {
		case "relevance":
			expression = relevance
		case "tutors_count":
			expression = tutorsCount
		}
		if expression == "" {
			return nil, fmt.Errorf("persona ordering %q is not resolvable", order.Key)
		}
		direction := " ASC"
		if order.Descending {
			direction = " DESC"
		}
		sql += " ORDER BY " + expression + direction
	case relevance != "":
		sql += " ORDER BY " + relevance + " DESC"
	}
	if limit >= 0 {
		sql += " LIMIT " + args.add(limit) + " OFFSET " + args.add(offset)
	}
	rows := []domain.PersonaListed{}
	err := r.db.SelectContext(ctx, &rows, sql, args...)
	return rows, err
}

// personaOrdersByRelevance: a search orders by -relevance unless sort[...] replaced it.
func personaOrdersByRelevance(order *domain.PersonaOrder) bool {
	return order == nil || (!order.Random && order.Key == "relevance")
}

const personaRelationsSelect = `SELECT r.associate_id AS relation_associate_id, r.is_primary AS relation_is_primary, `

func (r *Personas) Relations(ctx context.Context, associates []string) ([]domain.PersonaRelation, error) {
	rows := []domain.PersonaRelation{}
	if len(associates) == 0 {
		return rows, nil
	}
	err := r.db.SelectContext(ctx, &rows, personaRelationsSelect+personaColumns("t")+`
 FROM application_associatetutorrelation r JOIN application_associate t ON t.associate_id=r.tutor_id
 WHERE r.associate_id = ANY(string_to_array($1, ',')::uuid[])`, strings.Join(associates, ","))
	return rows, err
}

func (r *Personas) Tutors(ctx context.Context, associates []string, group *string) ([]domain.PersonaRelation, error) {
	rows := []domain.PersonaRelation{}
	if len(associates) == 0 {
		return rows, nil
	}
	err := r.db.SelectContext(ctx, &rows, personaRelationsSelect+personaColumns("t")+`
 FROM application_associatetutorrelation r JOIN application_associate t ON t.associate_id=r.tutor_id
 WHERE r.associate_id = ANY(string_to_array($1, ',')::uuid[]) AND NOT t.deleted AND ($2::uuid IS NULL OR t.group_id=$2::uuid)`,
		strings.Join(associates, ","), group)
	return rows, err
}

func (r *Personas) FamilyMembers(ctx context.Context, family, self string, group *string) ([]string, error) {
	rows := []string{}
	err := r.db.SelectContext(ctx, &rows, `SELECT associate_id FROM application_associate
 WHERE family_id=$1 AND NOT deleted AND ($3::uuid IS NULL OR group_id=$3::uuid) AND associate_id<>$2`, family, self, group)
	return rows, err
}

func (r *Personas) PersonaNames(ctx context.Context, association string, group *string) ([]domain.PersonaName, error) {
	rows := []domain.PersonaName{}
	err := r.db.SelectContext(ctx, &rows, `SELECT associate_id, first_name, last_name FROM application_associate
 WHERE sport_association_id=$1 AND NOT deleted AND ($2::uuid IS NULL OR group_id=$2::uuid)`, association, group)
	return rows, err
}

func (r *Personas) CurrentSubscriptions(ctx context.Context, association string, group *string, today time.Time) ([]domain.PersonaSubscription, error) {
	rows := []domain.PersonaSubscription{}
	err := r.db.SelectContext(ctx, &rows, `SELECT s.subscription_id, s.status_flag, s.type, s.associate_id, a.first_name, a.last_name,
 a.email, a.tax_code
 FROM application_subscription s JOIN application_associate a ON a.associate_id=s.associate_id
 WHERE NOT s.archived AND NOT a.deleted AND s.associate_id IS NOT NULL AND NOT s.deleted AND s.end_date >= $3::date
  AND s.sport_association_id=$1 AND s.start_date <= $3::date AND ($2::uuid IS NULL OR s.group_id=$2::uuid)`,
		association, group, today.Format("2006-01-02"))
	return rows, err
}

func (r *Personas) PersonaByID(ctx context.Context, id string) (*domain.PersonaListed, error) {
	rows := []domain.PersonaListed{}
	if err := r.db.SelectContext(ctx, &rows, "SELECT "+personaColumns("a")+", "+personaIsTutor+` AS is_tutor_annotated
 FROM application_associate a WHERE a.associate_id=$1`, id); err != nil {
		return nil, err
	}
	if len(rows) == 0 {
		return nil, nil
	}
	return &rows[0], nil
}
