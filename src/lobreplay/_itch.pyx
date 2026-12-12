# cython: language_level=3
from libc.stdint cimport int64_t, uint8_t, uint16_t, uint32_t, uint64_t

cdef inline uint64_t _be(const uint8_t* p, int n) noexcept nogil:
    cdef uint64_t v = 0
    cdef int i
    for i in range(n):
        v = (v << 8) | p[i]
    return v


def parse_chunk(const uint8_t[::1] buf, Py_ssize_t pos, const uint8_t[::1] want,
                int64_t[::1] ts, uint8_t[::1] kind, uint16_t[::1] loc,
                uint64_t[::1] ref, uint64_t[::1] ref2, uint32_t[::1] shares,
                uint32_t[::1] price, uint8_t[::1] side, uint8_t[::1] aux):
    """Scan length-prefixed ITCH 5.0 messages in buf from pos.

    Keeps S and R always, and A F E C X D U P H for locates with want[locate] != 0.
    Returns (next_pos, rows_written, messages_seen). Stops when the output is full
    or the buffer ends mid-message.
    """
    cdef Py_ssize_t n = buf.shape[0]
    cdef Py_ssize_t cap = ts.shape[0]
    cdef Py_ssize_t rows = 0
    cdef Py_ssize_t seen = 0
    cdef Py_ssize_t L
    cdef const uint8_t* m
    cdef uint8_t t
    cdef uint16_t lc
    cdef bint keep
    with nogil:
        while pos + 2 <= n and rows < cap:
            L = (<Py_ssize_t>buf[pos] << 8) | buf[pos + 1]
            if pos + 2 + L > n:
                break
            m = &buf[pos + 2]
            pos += 2 + L
            seen += 1
            if L < 11:
                continue
            t = m[0]
            lc = <uint16_t>_be(m + 1, 2)
            keep = False
            if t == 83 or t == 82:
                keep = True
            elif want[lc] != 0 and (t == 65 or t == 70 or t == 69 or t == 67 or t == 88
                                    or t == 68 or t == 85 or t == 80 or t == 72):
                keep = True
            if not keep:
                continue
            ts[rows] = <int64_t>_be(m + 5, 6)
            kind[rows] = t
            loc[rows] = lc
            ref[rows] = 0
            ref2[rows] = 0
            shares[rows] = 0
            price[rows] = 0
            side[rows] = 0
            aux[rows] = 0
            if t == 65 or t == 70:
                ref[rows] = _be(m + 11, 8)
                side[rows] = m[19]
                shares[rows] = <uint32_t>_be(m + 20, 4)
                price[rows] = <uint32_t>_be(m + 32, 4)
            elif t == 69:
                ref[rows] = _be(m + 11, 8)
                shares[rows] = <uint32_t>_be(m + 19, 4)
                ref2[rows] = _be(m + 23, 8)
            elif t == 67:
                ref[rows] = _be(m + 11, 8)
                shares[rows] = <uint32_t>_be(m + 19, 4)
                ref2[rows] = _be(m + 23, 8)
                aux[rows] = m[31]
                price[rows] = <uint32_t>_be(m + 32, 4)
            elif t == 88:
                ref[rows] = _be(m + 11, 8)
                shares[rows] = <uint32_t>_be(m + 19, 4)
            elif t == 68:
                ref[rows] = _be(m + 11, 8)
            elif t == 85:
                ref[rows] = _be(m + 11, 8)
                ref2[rows] = _be(m + 19, 8)
                shares[rows] = <uint32_t>_be(m + 27, 4)
                price[rows] = <uint32_t>_be(m + 31, 4)
            elif t == 80:
                ref[rows] = _be(m + 11, 8)
                side[rows] = m[19]
                shares[rows] = <uint32_t>_be(m + 20, 4)
                price[rows] = <uint32_t>_be(m + 32, 4)
                ref2[rows] = _be(m + 36, 8)
            elif t == 72:
                ref[rows] = _be(m + 11, 8)
                aux[rows] = m[19]
            elif t == 83:
                aux[rows] = m[11]
            elif t == 82:
                ref[rows] = _be(m + 11, 8)
            rows += 1
    return pos, rows, seen
