#!/usr/bin/env python3
"""Read-only PDF object layer for structural inspection (ISO 32000).

The base image ships Poppler but no Python PDF SDK, so AcroForm inspection
walks the object graph directly. Supported layouts: classic cross-reference
tables, cross-reference streams via expanded ``/ObjStm`` streams, and
appended incremental updates where the later definition of an object wins.
Nothing here mutates a file or decodes encrypted content.
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Any
import zlib


class PdfSyntaxError(ValueError):
    """Raised when bytes cannot be read as a PDF object."""


class Name(str):
    """A PDF name object, stored without its leading slash."""

    __slots__ = ()


@dataclass(frozen=True)
class Ref:
    number: int
    generation: int = 0


_SPACE = b"\x00\t\n\x0c\r "
_DELIM = b"()<>[]{}/%"
_OBJ_HEADER = re.compile(rb"(?<![0-9])(\d{1,10})[\x00\t\n\x0c\r ]+(\d{1,5})[\x00\t\n\x0c\r ]+obj\b")
_NAME_ESCAPE = re.compile(rb"#([0-9A-Fa-f]{2})")


def _number(word: bytes):
    if not word:
        raise PdfSyntaxError("expected a number")
    try:
        return int(word)
    except ValueError:
        pass
    try:
        return float(word)
    except ValueError as exc:
        raise PdfSyntaxError(f"unexpected token {word[:16]!r}") from exc


def _decode_text(raw: bytes) -> str:
    if raw.startswith(b"\xfe\xff"):
        return raw[2:].decode("utf-16-be", "replace")
    if raw.startswith(b"\xff\xfe"):
        return raw[2:].decode("utf-16-le", "replace")
    return raw.decode("latin-1")


class _Parser:
    """Tolerant tokenizer for PDF object syntax."""

    def __init__(self, data: bytes, pos: int = 0):
        self.data, self.pos = data, pos

    def skip(self):
        data, size = self.data, len(self.data)
        while self.pos < size:
            char = data[self.pos]
            if char in _SPACE:
                self.pos += 1
            elif char == 0x25:  # % comment
                newline = data.find(b"\n", self.pos)
                self.pos = size if newline < 0 else newline + 1
            else:
                break

    def word(self):
        self.skip()
        start = self.pos
        while self.pos < len(self.data) and self.data[self.pos] not in _SPACE + _DELIM:
            self.pos += 1
        return self.data[start:self.pos]

    def parse(self):
        self.skip()
        if self.pos >= len(self.data):
            raise PdfSyntaxError("unexpected end of data")
        char = self.data[self.pos]
        pair = self.data[self.pos:self.pos + 2]
        if char == 0x2F:
            return self._name()
        if pair == b"<<":
            return self._dictionary()
        if char == 0x3C:
            return self._hex_string()
        if char == 0x28:
            return self._literal_string()
        if char == 0x5B:
            return self._array()
        if char in b"]>)":
            raise PdfSyntaxError("unexpected delimiter")
        token = self.word()
        if token == b"true":
            return True
        if token == b"false":
            return False
        if token == b"null":
            return None
        value = _number(token)
        if type(value) is int and value >= 0:
            saved = self.pos
            generation = self.word()
            if generation.isdigit() and self.word() == b"R":
                return Ref(value, int(generation))
            self.pos = saved
        return value

    def _name(self) -> Name:
        self.pos += 1
        start = self.pos
        while self.pos < len(self.data) and self.data[self.pos] not in _SPACE + _DELIM:
            self.pos += 1
        raw = self.data[start:self.pos]
        if b"#" in raw:
            raw = _NAME_ESCAPE.sub(lambda m: bytes([int(m.group(1), 16)]), raw)
        return Name(_decode_text(raw))

    def _dictionary(self) -> dict:
        self.pos += 2
        result: dict[str, Any] = {}
        for _ in range(4096):
            self.skip()
            if self.data[self.pos:self.pos + 2] == b">>":
                self.pos += 2
                return result
            if self.pos >= len(self.data):
                raise PdfSyntaxError("unterminated dictionary")
            key = self.parse()
            if not isinstance(key, Name):
                raise PdfSyntaxError("dictionary key is not a name")
            if self.pos >= len(self.data):
                raise PdfSyntaxError("unterminated dictionary")
            result[str(key)] = self.parse()
        raise PdfSyntaxError("dictionary is too large")

    def _array(self) -> list:
        self.pos += 1
        result: list = []
        for _ in range(65536):
            self.skip()
            if self.data[self.pos:self.pos + 1] == b"]":
                self.pos += 1
                return result
            if self.pos >= len(self.data):
                raise PdfSyntaxError("unterminated array")
            result.append(self.parse())
        raise PdfSyntaxError("array is too large")

    def _literal_string(self) -> str:
        self.pos += 1
        depth, out = 1, bytearray()
        while self.pos < len(self.data):
            char = self.data[self.pos]
            self.pos += 1
            if char == 0x5C:  # backslash
                if self.pos >= len(self.data):
                    break
                escaped = self.data[self.pos]
                self.pos += 1
                mapping = {0x6E: 10, 0x72: 13, 0x74: 9, 0x62: 8, 0x66: 12,
                           0x28: 0x28, 0x29: 0x29, 0x5C: 0x5C}
                if escaped in mapping:
                    out.append(mapping[escaped])
                elif 0x30 <= escaped <= 0x37:
                    digits = bytearray([escaped])
                    while len(digits) < 3 and self.pos < len(self.data) and 0x30 <= self.data[self.pos] <= 0x37:
                        digits.append(self.data[self.pos])
                        self.pos += 1
                    out.append(int(digits, 8) & 0xFF)
                elif escaped == 0x0A:
                    pass
                elif escaped == 0x0D:
                    if self.data[self.pos:self.pos + 1] == b"\n":
                        self.pos += 1
                else:
                    out.append(escaped)
            elif char == 0x28:
                depth += 1
                out.append(char)
            elif char == 0x29:
                depth -= 1
                if depth == 0:
                    return _decode_text(bytes(out))
                out.append(char)
            else:
                out.append(char)
        raise PdfSyntaxError("unterminated literal string")

    def _hex_string(self) -> str:
        self.pos += 1
        end = self.data.find(b">", self.pos)
        if end < 0:
            raise PdfSyntaxError("unterminated hex string")
        digits = re.sub(rb"[^0-9A-Fa-f]", b"", self.data[self.pos:end])
        self.pos = end + 1
        if len(digits) % 2:
            digits += b"0"
        return _decode_text(bytes.fromhex(digits.decode("ascii")))


def _read_indirect(data: bytes, pos: int):
    """Parse an object body and optional stream span starting at ``pos``."""
    parser = _Parser(data, pos)
    value = parser.parse()
    end = parser.pos
    parser.skip()
    stream = None
    if isinstance(value, dict) and data.startswith(b"stream", parser.pos):
        cursor = parser.pos + 6
        if data[cursor:cursor + 2] == b"\r\n":
            cursor += 2
        elif data[cursor:cursor + 1] in (b"\n", b"\r"):
            cursor += 1
        stream = (cursor, value.get("Length"))
    return value, end, stream


class PdfDocument:
    """Object graph read from raw PDF bytes."""

    MAX_BYTES = 64 * 1024 * 1024

    def __init__(self, data: bytes):
        if len(data) > self.MAX_BYTES:
            raise PdfSyntaxError("file exceeds the object-layer size limit")
        self.data = data
        self.objects: dict[int, Any] = {}
        self.positions: dict[int, int] = {}
        self.streams: dict[int, tuple[int, int]] = {}
        self._pending: dict[int, tuple[int, Any]] = {}
        self.encrypted = b"/Encrypt" in data[-131072:]
        self._scan()
        self._resolve_lengths()
        self._expand_object_streams()
        self._resolve_lengths()

    # -- graph access -----------------------------------------------------
    def resolve(self, value, depth: int = 0):
        while isinstance(value, Ref) and depth < 64:
            value = self.objects.get(value.number)
            depth += 1
        return value

    def catalog_number(self):
        best = None
        for number, value in self.objects.items():
            if isinstance(value, dict) and value.get("Type") == "Catalog":
                if best is None or self.positions.get(number, 0) >= self.positions.get(best, 0):
                    best = number
        return best

    def catalog(self):
        number = self.catalog_number()
        return self.objects.get(number) if number is not None else None

    def pages(self):
        """Return ``[(page_number, object_number, page_dict)]`` in order."""
        return DocumentView(self).pages()

    # -- indexing ---------------------------------------------------------
    def _scan(self):
        for match in _OBJ_HEADER.finditer(self.data):
            number = int(match.group(1))
            offset = match.start()
            if self.positions.get(number, -1) > offset:
                continue
            try:
                value, _end, stream = _read_indirect(self.data, match.end())
            except PdfSyntaxError:
                continue
            self.objects[number] = value
            self.positions[number] = offset
            if stream is None:
                continue
            start, length = stream
            if isinstance(length, Ref) or length is None:
                self._pending[number] = (start, length)
            elif isinstance(length, int) and length >= 0:
                self.streams[number] = (start, min(start + length, len(self.data)))

    def _resolve_lengths(self):
        for number, (start, length) in list(self._pending.items()):
            resolved = self.resolve(length) if isinstance(length, Ref) else length
            if isinstance(resolved, int) and resolved >= 0:
                self.streams[number] = (start, min(start + resolved, len(self.data)))
                self._pending.pop(number, None)
                continue
            marker = self.data.find(b"endstream", start)
            if marker < 0:
                continue
            end = marker
            while end > start and self.data[end - 1] in b"\r\n":
                end -= 1
            self.streams[number] = (start, end)
            self._pending.pop(number, None)

    def _expand_object_streams(self):
        for number, value in list(self.objects.items()):
            if not isinstance(value, dict) or value.get("Type") != "ObjStm":
                continue
            span = self.streams.get(number)
            if span is None:
                continue
            try:
                raw = self._decode_stream(value, self.data[span[0]:span[1]])
            except (PdfSyntaxError, zlib.error):
                continue
            count = self.resolve(value.get("N"))
            first = self.resolve(value.get("First"))
            if not isinstance(count, int) or not isinstance(first, int) or first > len(raw):
                continue
            header = raw[:first].split()
            for index in range(min(count, len(header) // 2)):
                try:
                    inner_number = int(header[2 * index])
                    offset = int(header[2 * index + 1])
                except (ValueError, IndexError):
                    break
                try:
                    embedded = _Parser(raw, first + offset).parse()
                except PdfSyntaxError:
                    continue
                position = self.positions.get(number, 0)
                if self.positions.get(inner_number, -1) <= position:
                    self.objects[inner_number] = embedded
                    self.positions[inner_number] = position

    def _decode_stream(self, value: dict, raw: bytes) -> bytes:
        filters = self.resolve(value.get("Filter"))
        if filters is None:
            return raw
        if not isinstance(filters, list):
            filters = [filters]
        for name in filters:
            if str(name) != "FlateDecode":
                raise PdfSyntaxError(f"unsupported stream filter {name}")
            raw = zlib.decompress(raw)
        return raw


class DocumentView:
    """Object resolution where pending edits shadow the on-disk object graph."""

    def __init__(self, document: PdfDocument, overrides: dict[int, Any] | None = None):
        self.document = document
        self.overrides = overrides if overrides is not None else {}

    def resolve(self, value, depth: int = 0):
        while isinstance(value, Ref) and depth < 64:
            number = value.number
            value = self.overrides[number] if number in self.overrides else self.document.objects.get(number)
            depth += 1
        return value

    def catalog_number(self):
        best = None
        for number, value in self.document.objects.items():
            candidate = self.overrides.get(number, value)
            if isinstance(candidate, dict) and candidate.get("Type") == "Catalog":
                if best is None or self.document.positions.get(number, 0) >= self.document.positions.get(best, 0):
                    best = number
        return best

    def pages(self):
        number = self.catalog_number()
        catalog = self.resolve(Ref(number)) if number is not None else None
        root = catalog.get("Pages") if isinstance(catalog, dict) else None
        result: list = []
        seen: set = set()

        def walk(ref, depth: int):
            if depth > 64:
                return
            number = ref.number if isinstance(ref, Ref) else None
            if number is not None:
                if number in seen:
                    return
                seen.add(number)
            node = self.resolve(ref)
            if not isinstance(node, dict):
                return
            kids = self.resolve(node.get("Kids"))
            if node.get("Type") == "Pages" or (node.get("Type") is None and isinstance(kids, list)):
                for kid in kids if isinstance(kids, list) else []:
                    walk(kid, depth + 1)
            else:
                result.append((len(result) + 1, number, node))

        walk(root, 0)
        return result


def _serialize_name(name: str) -> bytes:
    out = bytearray(b"/")
    for byte in str(name).encode("utf-8"):
        if byte < 0x21 or byte > 0x7E or byte in b"()<>[]{}/%#":
            out += b"#%02X" % byte
        else:
            out.append(byte)
    return bytes(out)


def _escape_literal(raw: bytes) -> bytes:
    out = bytearray()
    for byte in raw:
        if byte in b"()\\":
            out += b"\\" + bytes([byte])
        elif byte == 0x0A:
            out += b"\\n"
        elif byte == 0x0D:
            out += b"\\r"
        elif byte == 0x09:
            out += b"\\t"
        elif byte < 0x20 or byte > 0x7E:
            out += b"\\%03o" % byte
        else:
            out.append(byte)
    return bytes(out)


def serialize(value) -> bytes:
    """Write one PDF object back to bytes."""
    if value is None:
        return b"null"
    if value is True:
        return b"true"
    if value is False:
        return b"false"
    if isinstance(value, Name):
        return _serialize_name(value)
    if isinstance(value, str):
        try:
            return b"(" + _escape_literal(value.encode("latin-1")) + b")"
        except UnicodeEncodeError:
            return b"<FEFF" + value.encode("utf-16-be").hex().upper().encode("ascii") + b">"
    if isinstance(value, Ref):
        return b"%d %d R" % (value.number, value.generation)
    if isinstance(value, int):
        return b"%d" % value
    if isinstance(value, float):
        text = (b"%.6f" % value).rstrip(b"0").rstrip(b".")
        return text or b"0"
    if isinstance(value, (bytes, bytearray)):
        return b"<" + bytes(value).hex().upper().encode("ascii") + b">"
    if isinstance(value, list):
        return b"[" + b" ".join(serialize(item) for item in value) + b"]"
    if isinstance(value, dict):
        body = b" ".join(_serialize_name(str(key)) + b" " + serialize(item) for key, item in value.items())
        return b"<< " + body + b" >>" if body else b"<< >>"
    raise PdfSyntaxError(f"cannot serialize {type(value).__name__}")


def trailer_identifier(data: bytes):
    """The ``/ID`` array of the last trailer, when one is discoverable."""
    index = data.rfind(b"/ID")
    if index < 0 or len(data) - index > 65536:
        return None
    try:
        value = _Parser(data, index + 3).parse()
    except PdfSyntaxError:
        return None
    return value if isinstance(value, list) and len(value) == 2 else None


def append_update(data: bytes, updates: dict[int, object], *, size: int, root: int,
                  identifier=None) -> bytes:
    """Append an incremental update so the original bytes stay untouched."""
    marker = data.rfind(b"startxref")
    if marker < 0:
        raise PdfSyntaxError("document has no startxref marker")
    match = re.match(rb"startxref[\x00\t\n\x0c\r ]+(\d+)", data[marker:marker + 64])
    if match is None:
        raise PdfSyntaxError("document has an unreadable startxref marker")
    previous = int(match.group(1))
    numbers = sorted(updates)
    out = bytearray(data)
    if not out.endswith(b"\n"):
        out += b"\n"
    offsets = {}
    for number in numbers:
        offsets[number] = len(out)
        out += b"%d 0 obj\n" % number + serialize(updates[number]) + b"\nendobj\n"
    xref_at = len(out)
    out += b"xref\n"
    start = 0
    while start < len(numbers):
        end = start
        while end + 1 < len(numbers) and numbers[end + 1] == numbers[end] + 1:
            end += 1
        out += b"%d %d\n" % (numbers[start], end - start + 1)
        for number in numbers[start:end + 1]:
            out += b"%010d 00000 n \n" % offsets[number]
        start = end + 1
    trailer = b"<< /Size %d /Root %d 0 R /Prev %d" % (max(size, numbers[-1] + 1), root, previous)
    if identifier is not None:
        trailer += b" /ID " + serialize(identifier)
    out += b"trailer\n" + trailer + b" >>\nstartxref\n%d\n%%%%EOF\n" % xref_at
    return bytes(out)
