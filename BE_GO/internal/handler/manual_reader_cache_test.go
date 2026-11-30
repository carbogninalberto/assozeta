package handler

import (
	"bytes"
	"compress/gzip"
	"io"
	"net/http"
	"net/http/httptest"
	"reflect"
	"strings"
	"testing"

	"github.com/carbogninalberto/assozeta/BE_GO/internal/dto"
	"github.com/labstack/echo/v4"
)

func manualSectionsFixture(key, text string) *dto.ManualSections {
	return &dto.ManualSections{Status: "verified", Message: "", CacheKey: key, Results: []any{
		map[string]any{"id": "docs/a#one", "title": "Uno <b> & due", "text": strings.Repeat(text+" ", 200), "score": nil},
	}}
}

func serveManualSections(t *testing.T, h *ManualReaderHandler, value *dto.ManualSections, accept, query string) (*httptest.ResponseRecorder, []byte) {
	t.Helper()
	e := echo.New()
	e.GET("/manuale/sections", func(c echo.Context) error { return h.writeSections(c, value) }, ManualResponseEncoding())
	r := httptest.NewRequest(http.MethodGet, "/manuale/sections"+query, nil)
	r.Header.Set("Accept-Encoding", accept)
	w := httptest.NewRecorder()
	e.ServeHTTP(w, r)
	body := w.Body.Bytes()
	if w.Header().Get("Content-Encoding") == "gzip" {
		reader, err := gzip.NewReader(bytes.NewReader(body))
		if err != nil {
			t.Fatal(err)
		}
		if body, err = io.ReadAll(reader); err != nil {
			t.Fatal(err)
		}
	}
	return w, body
}

// The cached path must be indistinguishable from the c.JSON path it replaces.
func TestManualSectionsCacheMatchesUncachedResponse(t *testing.T) {
	for _, accept := range []string{"gzip, deflate, br", "identity"} {
		for _, query := range []string{"", "?pretty"} {
			plain, want := serveManualSections(t, &ManualReaderHandler{}, manualSectionsFixture("", "testo"), accept, query)
			h := &ManualReaderHandler{}
			for round := 0; round < 2; round++ {
				cached, got := serveManualSections(t, h, manualSectionsFixture("corpus", "testo"), accept, query)
				if cached.Code != plain.Code || !bytes.Equal(got, want) {
					t.Fatalf("%s%s round %d: body differs", accept, query, round)
				}
				for _, name := range []string{"Content-Type", "Content-Encoding", "Content-Length", "Vary"} {
					// gzip lengths differ by the randomized filename padding.
					if name == "Content-Length" && plain.Header().Get("Content-Encoding") == "gzip" {
						continue
					}
					if !reflect.DeepEqual(cached.Header().Values(name), plain.Header().Values(name)) {
						t.Fatalf("%s%s round %d: %s %v != %v", accept, query, round, name, cached.Header().Values(name), plain.Header().Values(name))
					}
				}
			}
		}
	}
}

func TestManualSectionsCacheReusesBytesPerKey(t *testing.T) {
	h := &ManualReaderHandler{}
	_, first := serveManualSections(t, h, manualSectionsFixture("corpus-1", "primo"), "gzip", "")
	// Same key: the encoded bytes are reused, not re-encoded from the new value.
	if _, again := serveManualSections(t, h, manualSectionsFixture("corpus-1", "cambiato"), "gzip", ""); !bytes.Equal(again, first) {
		t.Fatal("cache miss for identical key")
	}
	if _, other := serveManualSections(t, h, manualSectionsFixture("corpus-2", "secondo"), "identity", ""); bytes.Equal(other, first) || !bytes.Contains(other, []byte("secondo")) {
		t.Fatal("different key served cached bytes")
	}
	if _, uncached := serveManualSections(t, h, manualSectionsFixture("", "ricerca"), "gzip", ""); !bytes.Contains(uncached, []byte("ricerca")) {
		t.Fatal("uncacheable response served cached bytes")
	}
	for i := 0; i < 10; i++ {
		serveManualSections(t, h, manualSectionsFixture(strings.Repeat("k", i+3), "altro"), "gzip", "")
	}
	if len(h.sections.entries) != manualSectionsCacheSize {
		t.Fatal("cache is unbounded", len(h.sections.entries))
	}
}
