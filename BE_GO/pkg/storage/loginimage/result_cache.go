package loginimage

import (
	"container/list"
	"crypto/sha256"
	"sync"
)

// resultCache remembers recent compress results. The pipeline is a pure function
// of (input URI, target size), and login re-encodes the same stored avatar and
// logo on every request through a codec subprocess (tens of milliseconds each).
// Only successful results are kept; errors and cancellations always recompute.
// The cache is bounded by entry count and per-entry size, so a 16 MiB input
// that keeps its original costs one flag, never a copy.
type resultCache struct {
	mu      sync.Mutex
	limit   int
	maxSize int
	order   *list.List
	entries map[resultKey]*list.Element
}

type resultKey struct {
	digest [sha256.Size]byte
	bound  sizeBound
}

type resultEntry struct {
	key      resultKey
	original bool
	value    string
}

const (
	resultCacheEntries   = 64
	resultCacheValueSize = 256 << 10
)

func newResultCache(limit, maxSize int) *resultCache {
	return &resultCache{limit: limit, maxSize: maxSize, order: list.New(), entries: map[resultKey]*list.Element{}}
}

func cacheKey(value string, bound sizeBound) resultKey {
	return resultKey{digest: sha256.Sum256([]byte(value)), bound: bound}
}

// get returns the cached output for the input the key was derived from.
func (c *resultCache) get(key resultKey, input string) (string, bool) {
	c.mu.Lock()
	defer c.mu.Unlock()
	element, ok := c.entries[key]
	if !ok {
		return "", false
	}
	c.order.MoveToFront(element)
	entry := element.Value.(*resultEntry)
	if entry.original {
		return input, true
	}
	return entry.value, true
}

func (c *resultCache) put(key resultKey, input, output string) {
	entry := &resultEntry{key: key, original: output == input}
	if !entry.original {
		if len(output) > c.maxSize {
			return
		}
		entry.value = output
	}
	c.mu.Lock()
	defer c.mu.Unlock()
	if element, ok := c.entries[key]; ok {
		element.Value = entry
		c.order.MoveToFront(element)
		return
	}
	c.entries[key] = c.order.PushFront(entry)
	for c.order.Len() > c.limit {
		oldest := c.order.Back()
		c.order.Remove(oldest)
		delete(c.entries, oldest.Value.(*resultEntry).key)
	}
}
