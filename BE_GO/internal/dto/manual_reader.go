package dto

// ManualSections preserves the existing public projection and development
// preview section objects, including their nullable and nested JSON fields.
// CacheKey is set only when the response is fully determined by the sealed
// manual corpus; HTTP callers may then reuse its encoded bytes.
type ManualSections struct {
	Status   string `json:"status"`
	Results  []any  `json:"results"`
	Message  string `json:"message"`
	CacheKey string `json:"-"`
}
