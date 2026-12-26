"""Reusable bounded DOCX edits; parameters are values, never executable code."""
from dataclasses import dataclass, asdict
import io
import zipfile

from lxml import etree as E

from .documents import (DocumentError, DocumentRef, MAIN, NS, W, _path, _read,
                        _load, _commit_edit, inspect_document, remove_last_row)


OPERATIONS = {
    "remove_last_row": "Remove only the last row of the last table.",
    "remove_last_table": "Delete the whole table at the end of the document.",
    "remove_images": "Delete all pictures and images in the document.",
    "remove_page_breaks": "Cancel or remove all manual page breaks.",
    "remove_title": "Delete the main title of the document.",
    "set_title": "Change the main title to the supplied text.",
    "replace_text": "Replace all occurrences of one supplied text with another.",
    "set_textbox": "Change the content in the text box to the supplied text.",
    "remove_footnotes": "Delete the footnotes whose content matches the supplied text.",
    "prefix_footnotes": "Add the supplied text before all footnotes.",
    "set_endnotes": "Change the endnote content to the supplied text.",
    "remove_endnotes": "Remove the endnote attached to the supplied title or paragraph.",
    "set_comments": "Change the comment content to the supplied text.",
    "remove_comments": "Delete comments attached to the supplied word or text.",
    "unsupported": "The requested changes cannot be fully completed by any single available operation.",
}


def xml(data):
    root = E.fromstring(data, E.XMLParser(resolve_entities=False, no_network=True, load_dtd=False))
    if root.getroottree().docinfo.doctype:
        raise DocumentError("DTD-bearing XML parts are unsupported")
    return root


def text(node):
    return "".join(node.xpath('.//w:t/text()', namespaces=NS))


def comments_anchors(root):
    active, result = set(), {}
    for item in root.iter():
        if item.tag == f'{{{W}}}commentRangeStart':
            active.add(item.get(f'{{{W}}}id'))
        elif item.tag == f'{{{W}}}commentRangeEnd':
            active.discard(item.get(f'{{{W}}}id'))
        elif item.tag == f'{{{W}}}t':
            for identity in active:
                result[identity] = result.get(identity, '') + (item.text or '')
    return result


def document_state(filename):
    path = _path(filename)
    raw, _ = _read(path)
    root = _load(raw)
    paragraphs = root.findall('w:body/w:p', NS)
    state = {'title': next((text(p) for p in paragraphs if text(p).strip()), ''),
             'top_level_table_rows': [len(t.findall('w:tr', NS)) for t in root.findall('w:body/w:tbl', NS)],
             'images': len(root.xpath('//w:drawing|//w:pict[not(.//w:txbxContent)]', namespaces=NS)),
             'page_breaks': len(root.xpath('//w:br[@w:type="page"]|//w:pageBreakBefore', namespaces=NS)),
             'textboxes': [text(t)[:500] for t in root.xpath('//w:txbxContent', namespaces=NS)],
             'comments_anchors': comments_anchors(root),
             'endnote_anchors': [{'paragraph': text(p)[:300], 'ids': p.xpath('.//w:endnoteReference/@w:id', namespaces=NS)}
                                  for p in paragraphs if p.xpath('.//w:endnoteReference', namespaces=NS)]}
    with zipfile.ZipFile(io.BytesIO(raw)) as archive:
        for kind in ['footnote', 'endnote', 'comment']:
            part = f'word/{kind}s.xml'
            state[kind+'s'] = ([{'id': e.get(f'{{{W}}}id'), 'text': text(e)[:500]} for e in xml(archive.read(part))
                                if e.get(f'{{{W}}}type') is None] if part in archive.namelist() else [])
    return state


@dataclass(frozen=True)
class Mutation:
    document: DocumentRef
    previous_revision: str
    operation: str
    affected: int
    changed_parts: tuple[str, ...]
    mutation: str = 'applied'
    verification: str = 'passed'

    def to_dict(self):
        return asdict(self)


def replace_in_paragraph(paragraph, old, new):
    nodes = paragraph.xpath('.//w:t', namespaces=NS)
    original = ''.join(n.text or '' for n in nodes)
    hits, start = [], 0
    while True:
        at = original.find(old, start)
        if at < 0:
            break
        hits.append((at, at+len(old)))
        start = at+len(old)
    ranges, offset = [], 0
    for node in nodes:
        ranges.append((offset, offset+len(node.text or ''), node))
        offset += len(node.text or '')
    for begin, end in reversed(hits):
        first = True
        for a, b, node in ranges:
            if a >= end or b <= begin:
                continue
            value = node.text or ''
            lo, hi = max(begin-a, 0), min(end-a, b-a)
            node.text = value[:lo] + (new if first else '') + value[hi:]
            node.set('{http://www.w3.org/XML/1998/namespace}space', 'preserve')
            first = False
    return len(hits)


def set_node_text(node, value):
    nodes = node.xpath('.//w:t', namespaces=NS)
    if not nodes:
        raise DocumentError("Target contains no editable text runs")
    nodes[0].text = value
    nodes[0].set('{http://www.w3.org/XML/1998/namespace}space', 'preserve')
    for n in nodes[1:]:
        n.text = ''


def apply_edit(filename, operation, *, expected_revision, arguments=()):
    if operation not in OPERATIONS or operation == 'unsupported':
        raise DocumentError('Unknown or unsupported document operation')
    if (not isinstance(arguments, (tuple, list)) or len(arguments) > 2 or
            any(not isinstance(s, str) or not s or len(s) > 4096 for s in arguments)):
        raise DocumentError('Expected at most two bounded text arguments')
    arity = 2 if operation == 'replace_text' else (1 if operation in {
        'set_title','set_textbox','remove_footnotes','prefix_footnotes','set_endnotes',
        'remove_endnotes','set_comments','remove_comments'} else 0)
    if len(arguments) != arity:
        raise DocumentError(f'Operation requires {arity} text arguments')
    if operation == 'remove_last_row':
        return remove_last_row(filename, expected_revision=expected_revision)

    def transform(raw, root):
        if root.xpath('//w:ins|//w:del|//w:moveFrom|//w:moveTo', namespaces=NS):
            raise DocumentError('Tracked-change documents are unsupported')
        trees, changed, count = {MAIN: root}, set(), 0

        def part(name):
            if name not in trees:
                with zipfile.ZipFile(io.BytesIO(raw)) as archive:
                    if name not in archive.namelist():
                        raise DocumentError('Requested document part is unavailable')
                    trees[name] = xml(archive.read(name))
            return trees[name]

        def delete(items):
            nonlocal count
            for item in items:
                item.getparent().remove(item)
                count += 1

        if operation == 'remove_last_table':
            tables = root.findall('w:body/w:tbl', NS)
            delete(tables[-1:]);changed.add(MAIN)
        elif operation == 'remove_images':
            delete(root.xpath('//w:drawing[not(.//w:txbxContent)]|//w:pict[not(.//w:txbxContent)]', namespaces=NS))
            changed.add(MAIN)
        elif operation == 'remove_page_breaks':
            delete(root.xpath('//w:br[@w:type="page"]|//w:pageBreakBefore', namespaces=NS));changed.add(MAIN)
        elif operation in {'remove_title', 'set_title'}:
            title = next((p for p in root.findall('w:body/w:p', NS) if text(p).strip()), None)
            if title is None:
                raise DocumentError('No main title found')
            if operation == 'remove_title':delete([title])
            else:set_node_text(title, arguments[0]);count = 1
            changed.add(MAIN)
        elif operation == 'replace_text':
            for p in root.xpath('//w:p', namespaces=NS):
                count += replace_in_paragraph(p, *arguments)
            changed.add(MAIN)
        elif operation == 'set_textbox':
            for box in root.xpath('//w:txbxContent', namespaces=NS):
                set_node_text(box, arguments[0]);count += 1
            changed.add(MAIN)
        else:
            kind = ('footnote' if 'footnote' in operation else 'endnote' if 'endnote' in operation else 'comment')
            name = f'word/{kind}s.xml'
            entries = [e for e in part(name) if e.get(f'{{{W}}}type') is None]
            if operation.startswith('set_'):
                for e in entries:set_node_text(e, arguments[0]);count += 1
            elif operation == 'prefix_footnotes':
                for e in entries:
                    content = next((n for n in e.xpath('.//w:t', namespaces=NS) if (n.text or '').strip()), None)
                    if content is None:
                        raise DocumentError('Footnote contains no text to prefix')
                    anchor = content.getparent()
                    run = E.Element(f'{{{W}}}r')
                    value = E.SubElement(run, f'{{{W}}}t');value.text = arguments[0]
                    value.set('{http://www.w3.org/XML/1998/namespace}space', 'preserve')
                    anchor.getparent().insert(anchor.getparent().index(anchor), run)
                    count += 1
            else:
                if operation == 'remove_footnotes':
                    ids = {e.get(f'{{{W}}}id') for e in entries if text(e).strip() == arguments[0].strip()}
                elif operation == 'remove_comments':
                    ids = {i for i,t in comments_anchors(root).items() if t.strip() == arguments[0].strip()}
                else:
                    ids = set()
                    for p in root.findall('w:body/w:p', NS):
                        if text(p).strip() == arguments[0].strip():
                            ids.update(p.xpath('.//w:endnoteReference/@w:id', namespaces=NS))
                delete([e for e in entries if e.get(f'{{{W}}}id') in ids])
                for e in list(root.iter()):
                    if E.QName(e).localname in {kind+'Reference',kind+'RangeStart',kind+'RangeEnd'} and e.get(f'{{{W}}}id') in ids:
                        e.getparent().remove(e)
                changed.add(MAIN)
            changed.add(name)
        if count == 0:
            raise DocumentError('No matching editable object; document unchanged')
        return {name:E.tostring(trees[name], xml_declaration=True, encoding='UTF-8', standalone=True)
                for name in changed}, (count, tuple(sorted(changed)))

    before, after, (count, changed) = _commit_edit(filename, expected_revision=expected_revision, transform=transform)
    return Mutation(after, before.revision, operation, count, changed)
