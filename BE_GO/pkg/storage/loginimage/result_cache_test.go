package loginimage

import (
	"context"
	"errors"
	"os"
	"path/filepath"
	"strings"
	"testing"
	"time"
)

func TestResultCacheBoundsAndOriginalFlag(t *testing.T) {
	c := newResultCache(2, 8)
	a, b, d := cacheKey("a", squareBound(200)), cacheKey("b", squareBound(200)), cacheKey("d", squareBound(200))
	if cacheKey("a", squareBound(512)) == a {
		t.Fatal("target size missing from key")
	}
	c.put(a, "a", "jpeg-a")
	c.put(b, "b", "b")
	if got, ok := c.get(b, "b"); !ok || got != "b" || c.order.Front().Value.(*resultEntry).value != "" {
		t.Fatal("kept original must be a flag, not a copy")
	}
	c.put(d, "d", strings.Repeat("x", 9))
	if _, ok := c.get(d, "d"); ok {
		t.Fatal("oversized result cached")
	}
	if got, ok := c.get(a, "a"); !ok || got != "jpeg-a" {
		t.Fatal("cached result lost")
	}
	c.put(d, "d", "jpeg-d") // evicts b, the least recently used
	if _, ok := c.get(b, "b"); ok || c.order.Len() != 2 {
		t.Fatal("cache exceeded its entry bound")
	}
}

func TestImageProcessorReusesResultButKeepsAdmission(t *testing.T) {
	path := filepath.Join(t.TempDir(), "codec")
	if err := os.WriteFile(path, []byte("removed executable"), 0700); err != nil {
		t.Fatal(err)
	}
	l := imageProcessorTestLimits()
	p, err := NewProcessor(path, l)
	if err != nil {
		t.Fatal(err)
	}
	if err := os.Remove(path); err != nil {
		t.Fatal(err)
	}
	value := imageURI(gifTestFile(1, 1, []byte{73}))
	if got, err := p.CompressLoginImage(context.Background(), value); got != "" || !errors.Is(err, ErrJPEGCodecUnavailable) {
		t.Fatal("missing codec hidden", err)
	}
	if p.results.order.Len() != 0 {
		t.Fatal("failed result cached")
	}
	cached := jpegDataPrefix + "AAAA"
	p.results.put(cacheKey(value, squareBound(200)), value, cached)
	if got, err := p.CompressLoginImage(context.Background(), value); err != nil || got != cached {
		t.Fatal("cached result not reused", err)
	}
	if got, err := p.CompressProfileImage(context.Background(), value); got != "" || !errors.Is(err, ErrJPEGCodecUnavailable) {
		t.Fatal("another target size reused the login result", err)
	}
	for i := 0; i < cap(p.slots); i++ {
		p.slots <- struct{}{}
	}
	ctx, cancel := context.WithTimeout(context.Background(), 20*time.Millisecond)
	defer cancel()
	if got, err := p.CompressLoginImage(ctx, value); got != "" || !errors.Is(err, context.DeadlineExceeded) {
		t.Fatal("cached result bypassed shared admission", err)
	}
	for i := 0; i < cap(p.slots); i++ {
		<-p.slots
	}
}
