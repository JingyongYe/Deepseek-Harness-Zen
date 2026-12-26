"""Closed-file Office action programs with one revision-checked commit.

Selectors refer to the current document, not benchmark identities. A failed
command leaves the caller's file untouched. Models supply data, never Python.
"""
from copy import deepcopy
import hashlib
import io
import json
from pathlib import Path
import re

from .documents import DocumentError
from .file_edit import commit_file


def revision(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def _restore_frozen_views(path,freezes):
    """LibreOffice drops frozen panes when it rewrites an xlsx; restore them afterwards."""
    if not freezes:return
    import os
    import zipfile
    from lxml import etree
    main='http://schemas.openxmlformats.org/spreadsheetml/2006/main'
    relationships='http://schemas.openxmlformats.org/officeDocument/2006/relationships'
    def normalize(target):
        target=str(target or '').lstrip('/')
        if not target.startswith('xl/'):target='xl/'+target
        parts=[]
        for part in target.split('/'):
            if part=='..':parts.pop()
            elif part not in ('','.'):parts.append(part)
        return '/'.join(parts)
    def sheet_paths(archive):
        workbook=etree.fromstring(archive.read('xl/workbook.xml'))
        rels=etree.fromstring(archive.read('xl/_rels/workbook.xml.rels'))
        targets={rel.get('Id'):rel.get('Target') for rel in rels}
        return {sheet.get('name'):normalize(targets.get(sheet.get(f'{{{relationships}}}id')))
            for sheet in workbook.iter(f'{{{main}}}sheet')}
    def patch(data,cell):
        root=etree.fromstring(data)
        view=root.find(f'{{{main}}}sheetViews/{{{main}}}sheetView')
        if view is None:return data
        for pane in view.findall(f'{{{main}}}pane'):view.remove(pane)
        letters,row=re.fullmatch(r'([A-Z]{1,3})([0-9]{1,7})',cell).groups()
        xsplit=0
        for character in letters:xsplit=xsplit*26+ord(character)-64
        xsplit-=1;ysplit=int(row)-1
        pane=etree.Element(f'{{{main}}}pane')
        if xsplit:pane.set('xSplit',str(xsplit))
        if ysplit:pane.set('ySplit',str(ysplit))
        pane.set('topLeftCell',cell)
        pane.set('activePane','bottomRight' if xsplit and ysplit else ('bottomLeft' if ysplit else 'topRight'))
        pane.set('state','frozen')
        view.insert(0,pane)
        return etree.tostring(root,xml_declaration=True,encoding='UTF-8',standalone=True)
    temporary=Path(str(path)+'.frozen')
    with zipfile.ZipFile(path) as source:
        paths=sheet_paths(source)
        with zipfile.ZipFile(temporary,'w',zipfile.ZIP_DEFLATED) as target:
            for item in source.infolist():
                data=source.read(item.filename)
                for title,cell in freezes.items():
                    if paths.get(title)==item.filename:data=patch(data,cell)
                target.writestr(item,data)
    os.replace(temporary,path)


def presentation_title(slide):
    """Native title, or a typography-based candidate for imported slide decks.

    Imported Canva/Google slides often contain only ordinary text shapes. The
    candidate is exposed as inferred in inspection and can be overridden by index.
    """
    if slide.shapes.title is not None:return slide.shapes.title
    candidates=[sh for sh in slide.shapes if sh.has_text_frame and sh.text.strip()]
    def weight(shape):
        sizes=[int(n.get('sz')) for n in shape._element.iter() if n.get('sz','').isdigit()]
        return (max(sizes,default=0),-shape.top)
    return max(candidates,key=weight) if candidates else None


def _set_shape_text(shape,value):
    frame=shape.text_frame
    first=frame.paragraphs[0]
    if first.runs:
        first.runs[0].text=value
        for run in first.runs[1:]:run.text=''
    else:first.text=value
    for p in frame.paragraphs[1:]:p._p.getparent().remove(p._p)


def _asset(assets, name):
    if name not in assets:
        raise DocumentError('Asset was not explicitly supplied')
    path = Path(assets[name])
    if path.is_symlink() or not path.is_file() or path.stat().st_size > 16*1024*1024:
        raise DocumentError('Invalid or oversized asset')
    return path


def _heading(document, node):
    from docx.oxml.ns import qn
    style = node.find('./'+qn('w:pPr')+'/'+qn('w:pStyle'))
    if style is None:
        return False
    sid = style.get(qn('w:val'))
    value = next((s for s in document.styles if s.style_id == sid), None)
    return value is not None and ('heading' in value.name.lower() or 'outline' in value.name.lower())


def _content(node):
    # Generic lxml elements (for example textbox content) do not register
    # python-docx's XPath prefix table. Expanded names work for both classes.
    from docx.oxml.ns import qn
    # A floating textbox is an attached object, not body paragraph text. Its
    # DrawingML/VML fallback copies must not create extra main-text paragraphs.
    return ''.join(n.text or '' for n in node.iter(qn('w:t'))
                   if node.tag==qn('w:txbxContent') or not any(
                       parent.tag==qn('w:txbxContent') for parent in n.iterancestors()))


def _format_run(run, command):
    """Apply explicit character properties to one existing run."""
    from docx.shared import Pt, RGBColor
    font=run.font
    for name in ('bold','italic','underline'):
        if name in command:setattr(font,name,bool(command[name]))
    if 'size' in command:font.size=Pt(command['size'])
    if 'color' in command:font.color.rgb=RGBColor.from_string(command['color'].upper())
    if 'font' in command:font.name=command['font']


def _format_text(paragraph, command):
    """Format every run, or split runs so one exact literal span is formatted."""
    from copy import deepcopy
    from docx.text.run import Run
    match=command.get('text')
    if match is None:
        if not paragraph.runs:raise DocumentError('Selected paragraph has no text runs')
        for run in paragraph.runs:_format_run(run,command)
        return
    def split(offset):
        position=0
        for run in paragraph.runs:
            length=len(run.text)
            if position<offset<position+length:
                tail=deepcopy(run._r);run._r.addnext(tail)
                follow=Run(tail,paragraph);follow.text=run.text[offset-position:]
                run.text=run.text[:offset-position]
                return
            position+=length
    value=''.join(run.text for run in paragraph.runs)
    spans=[];start=0
    while True:
        at=value.find(match,start)
        if at<0:break
        spans.append((at,at+len(match)));start=at+len(match)
    if not spans:raise DocumentError('Text does not occur in the selected paragraph')
    for begin,end in spans:
        split(begin);split(end)
    position=0
    for run in paragraph.runs:
        finish=position+len(run.text)
        if any(begin<=position and finish<=end and position<finish for begin,end in spans):
            _format_run(run,command)
        position=finish


def _ppt_format_run(run, command):
    from pptx.util import Pt
    from pptx.dml.color import RGBColor
    font=run.font
    if 'font_size' in command:font.size=Pt(command['font_size'])
    for name in ('bold','italic','underline'):
        if name in command:setattr(font,name,bool(command[name]))
    if 'color' in command:font.color.rgb=RGBColor.from_string(command['color'].upper())
    if 'font' in command:font.name=command['font']


def _formatting_signature(document):
    """Digest of paragraph and run properties only, so text edits do not mask style edits."""
    from lxml import etree
    from docx.oxml.ns import qn
    parts=[]
    for paragraph in document.paragraphs:
        props=paragraph._p.find(qn('w:pPr'))
        parts.append(etree.tostring(props) if props is not None else b'')
        for run in paragraph.runs:
            props=run._r.find(qn('w:rPr'))
            parts.append(etree.tostring(props) if props is not None else b'')
    return hashlib.sha256(b''.join(parts)).hexdigest()


def _docx(document, c, assets, context=None):
    from docx.oxml import OxmlElement, parse_xml
    from docx.oxml.ns import qn
    from docx.text.paragraph import Paragraph
    from docx.opc.part import Part
    from docx.opc.packuri import PackURI
    body = document._element.body
    op = c['op']
    from .docx_context import logical_textboxes, logical_images

    def title_node():
        return context.resolve_title(document) if context is not None else next(
            (n for n in body if n.tag==qn('w:p') and _content(n).strip()),None)

    def paragraphs(section=None):
        nodes = list(body)
        if section:
            nodes = section_nodes(section)[1:]
        title=title_node()
        return [Paragraph(n, document._body) for n in nodes
                if n is not title and n.tag == qn('w:p') and _content(n).strip() and not _heading(document, n)]

    def section_nodes(title):
        nodes = list(body)
        matches = [i for i,n in enumerate(nodes) if n.tag == qn('w:p') and _content(n).strip() == title]
        if len(matches) != 1:
            raise DocumentError('Section heading must match exactly once')
        start = matches[0]
        end = next((i for i in range(start+1,len(nodes))
                    if nodes[i].tag == qn('w:sectPr') or _heading(document,nodes[i])),len(nodes))
        return nodes[start:end]

    def target(selector):
        if selector == 'end':
            return next((n for n in reversed(list(body)) if n.tag == qn('w:p')),None)
        if selector == 'title':
            title=title_node()
            if title is None:raise DocumentError('The document has no selected main title')
            return title
        if isinstance(selector, int):
            return paragraphs()[selector-1]._p
        if selector.startswith('section_end:'):
            return section_nodes(selector.split(':',1)[1])[-1]
        if selector.startswith('section:'):
            return section_nodes(selector.split(':',1)[1])[0]
        matches = [p._p for p in document.paragraphs if p.text.startswith(selector.rstrip('.'))]
        if len(matches) != 1:
            raise DocumentError('Paragraph selector must match exactly once')
        return matches[0]

    def text_node(command):
        """Resolve a style target by paragraph number, title or text prefix."""
        prefix=command.get('prefix')
        if prefix is not None:return target(prefix)
        selector=command['paragraph']
        if selector=='title':
            if command.get('section') is not None:
                raise DocumentError('Section scope cannot be combined with the title')
            node=title_node()
            if node is None:raise DocumentError('The document has no selected main title')
            return node
        if type(selector) is not int:raise DocumentError('Paragraph selector must be a number or title')
        scoped=paragraphs(command.get('section'))
        if not 1<=selector<=len(scoped):raise DocumentError('Paragraph index is outside the selected section')
        return scoped[selector-1]._p

    def place(nodes, destination='end', before=False):
        # End means after every body object, including trailing tables. Resolve
        # before moving nodes, and never append after the section properties.
        if destination=='end':
            section=body.find(qn('w:sectPr'))
            for n in nodes:
                if section is None:body.append(n)
                else:section.addprevious(n)
            return
        anchor = target(destination)
        if anchor is None:raise DocumentError('Destination has no paragraph anchor')
        if anchor in nodes:raise DocumentError('Cannot move an object relative to itself')
        boundary=None
        if not before and anchor.tag==qn('w:p'):
            section=anchor.find('./'+qn('w:pPr')+'/'+qn('w:sectPr'))
            if section is not None:
                # A paragraph's sectPr is the boundary *after* its text. Insert
                # requested content before that boundary instead of silently
                # placing it on the next physical page/section.
                boundary=OxmlElement('w:p');props=OxmlElement('w:pPr');boundary.append(props);props.append(section)
        for n in nodes:
            if before:
                anchor.addprevious(n)
            else:
                anchor.addnext(n);anchor = n
        if boundary is not None:anchor.addnext(boundary)

    def reset_floating_position(node):
        """Attach moved graphics to their new paragraph, retaining dimensions."""
        for anchor in node.iter(qn('wp:anchor')):
            for tag,relative in [('positionH','column'),('positionV','paragraph')]:
                positioning=anchor.find(qn('wp:'+tag))
                if positioning is None:
                    positioning=OxmlElement('wp:'+tag);anchor.insert(1,positioning)
                positioning.set('relativeFrom',relative)
                for child in list(positioning):positioning.remove(child)
                offset=OxmlElement('wp:posOffset');offset.text='0';positioning.append(offset)
            # A content relocation should occupy space at its new anchor rather
            # than overlay unrelated text using the previous page coordinates.
            for child in list(anchor):
                if child.tag.startswith('{http://schemas.openxmlformats.org/drawingml/2006/wordprocessingDrawing}wrap'):
                    child.getparent().remove(child)
            wrap=OxmlElement('wp:wrapTopAndBottom')
            extent=anchor.find(qn('wp:effectExtent'))
            if extent is None:extent=anchor.find(qn('wp:extent'))
            if extent is not None:extent.addnext(wrap)
            else:anchor.append(wrap)
        for shape in node.iter('{urn:schemas-microsoft-com:vml}shape'):
            styles={}
            for declaration in shape.get('style','').split(';'):
                if ':'in declaration:
                    key,value=declaration.split(':',1);styles[key.strip()]=value.strip()
            styles.update({'position':'absolute','margin-left':'0pt','margin-top':'0pt',
                           'mso-position-horizontal-relative':'column','mso-position-vertical-relative':'text'})
            shape.set('style',';'.join(key+':'+value for key,value in styles.items()))

    def host_paragraphs(nodes):
        """Return the body paragraph that carries each graphic object."""
        hosts=[]
        for node in nodes:
            host=next((a for a in node.iterancestors() if a.tag==qn('w:p')),None)
            if host is not None and host not in hosts:hosts.append(host)
        return hosts

    def release_hosts(hosts, wrapper):
        """Drop host paragraphs left empty by a move so the body keeps its size.

        A paragraph that existed only to carry the relocated graphic would
        otherwise remain as an empty stub next to the new anchor paragraph,
        changing the document's paragraph count and sequence. Bookmark range
        markers that wrapped the graphic travel with it instead of being lost.
        """
        for host in hosts:
            if host is wrapper or host.getparent() is None or host.tag!=qn('w:p'):continue
            if _content(host).strip():continue
            if host.xpath('./w:pPr/w:sectPr'):continue
            if host.xpath('.//w:drawing|.//w:pict|.//w:tbl|.//w:br|.//w:fldChar|.//w:fldSimple'):continue
            if host.xpath('.//w:commentRangeStart|.//w:commentRangeEnd|.//w:commentReference'):continue
            for mark in host.xpath('./w:bookmarkStart|./w:bookmarkEnd'):
                if mark.tag==qn('w:bookmarkStart'):wrapper.insert(0,mark)
                else:wrapper.append(mark)
            host.getparent().remove(host)

    def set_text(node, value):
        texts = list(node.iter(qn('w:t')))
        if not texts:
            run=OxmlElement('w:r');t=OxmlElement('w:t');run.append(t);node.append(run);texts=[t]
        texts[0].text=value
        for t in texts[1:]:t.text=''

    def sections_for(command):
        """Resolve an optional zero-based document section to its header/footer."""
        index=command.get('section')
        if index is None:return list(document.sections)
        if type(index) is not int or not 0<=index<len(document.sections):
            raise DocumentError('Section index is outside the document')
        return [document.sections[index]]

    def write_container(container,value):
        paragraphs=list(container.paragraphs)
        if not paragraphs:paragraphs=[container.add_paragraph()]
        content=paragraphs[0]._p
        for child in list(content):
            if child.tag!=qn('w:pPr'):content.remove(child)
        run=OxmlElement('w:r');text=OxmlElement('w:t');text.text=value
        text.set(qn('xml:space'),'preserve');run.append(text);content.append(run)
        for extra in paragraphs[1:]:
            if extra._p.getparent() is not None:extra._p.getparent().remove(extra._p)

    if op in {'set_title','remove_title'}:
        title=title_node()
        if title is None:raise DocumentError('The document has no selected main title')
        if op=='set_title':set_text(title,c['text'])
        else:
            body.remove(title)
            if context is not None:context.title_present=False
    elif op in {'delete_section','move_section','swap_sections'}:
        selected = section_nodes(c['section'])
        if op == 'delete_section':
            for n in selected:body.remove(n)
        elif op == 'move_section':place(selected,c.get('destination','end'))
        else:
            other = section_nodes(c['other'])
            if set(selected) & set(other):raise DocumentError('Overlapping sections')
            marker1=OxmlElement('w:p');selected[0].addprevious(marker1)
            marker2=OxmlElement('w:p');other[0].addprevious(marker2)
            for n in other:marker1.addprevious(n)
            for n in selected:marker2.addprevious(n)
            body.remove(marker1);body.remove(marker2)
    elif op in {'delete_paragraph','move_paragraph'}:
        if 'prefix' in c:node=target(c['prefix'])
        else:node=paragraphs(c.get('section'))[c['paragraph']-1]._p
        if op == 'delete_paragraph':body.remove(node)
        else:place([node],c.get('destination','title'))
    elif op == 'delete_hyperlink_paragraphs':
        for p in list(document.paragraphs):
            if (p._p.xpath('.//w:hyperlink') or
                    any('HYPERLINK' in (n.text or '').upper() for n in p._p.xpath('.//w:instrText')) or
                    any('HYPERLINK' in n.get(qn('w:instr'),'').upper() for n in p._p.xpath('.//w:fldSimple'))):body.remove(p._p)
    elif op in {'delete_sentence','rotate_last_sentence'}:
        p=paragraphs(c['section'])[c.get('paragraph',1)-1]
        spans=list(re.finditer(r'\S.*?(?:[.!?](?=\s|$)|$)',p.text))
        if op == 'delete_sentence':
            s=spans[c['sentence']-1];value=p.text[:s.start()]+p.text[s.end():]
        else:
            s=spans[-1];value=s.group().strip()+' '+p.text[:s.start()].strip()
        set_text(p._p,value)
    elif op in {'move_table','delete_table','delete_table_row'}:
        table=document.tables[c.get('table',-1)]
        if op=='move_table':
            for positioning in table._tbl.tblPr.xpath('./w:tblpPr|./w:tblOverlap'):
                positioning.getparent().remove(positioning)
            place([table._tbl],c.get('destination','end'))
        elif op=='delete_table':table._tbl.getparent().remove(table._tbl)
        else:
            row=table.rows[c.get('row',-1)]._tr
            if len(table.rows)<2:raise DocumentError('Cannot remove only table row')
            row.getparent().remove(row)
    elif op == 'insert_table':
        import openpyxl
        workbook=openpyxl.load_workbook(_asset(assets,c['asset']),data_only=True)
        try:values=list(workbook[c['sheet']].values) if c.get('sheet') else list(workbook.active.values)
        finally:workbook.close()
        if len(values)>1000 or not values or len(values[0])>100:raise DocumentError('Table size out of bounds')
        table=document.add_table(rows=len(values),cols=len(values[0]))
        for row,values_row in zip(table.rows,values):
            for cell,value in zip(row.cells,values_row):cell.text='' if value is None else str(value)
        place([table._tbl],c.get('destination','end'))
    elif op in {'insert_image','move_images','delete_images'}:
        if op=='insert_image':
            from docx.shared import Inches
            run=document.add_paragraph().add_run();run.add_picture(str(_asset(assets,c['asset'])),width=Inches(c.get('width_inches',4)))
            node=run._r.getparent();place([node],c.get('destination','end'),c.get('before',False))
        else:
            nodes=section_nodes(c['section']) if c.get('section') else list(body)
            drawings=[]
            for node in nodes:
                for drawing in logical_images(node):
                    if drawing not in drawings:drawings.append(drawing)
            if 'image' in c:drawings=[drawings[c['image']]]
            if not drawings:raise DocumentError('No matching image object')
            if op=='delete_images':
                for n in drawings:n.getparent().remove(n)
            else:
                hosts=host_paragraphs(drawings);p=OxmlElement('w:p')
                for n in drawings:
                    reset_floating_position(n)
                    run=OxmlElement('w:r');run.append(n);p.append(run)
                place([p],c['destination'])
                release_hosts(hosts,p)
    elif op in {'insert_textbox','move_textboxes','delete_textboxes','set_textboxes'}:
        boxes=logical_textboxes(body)
        if 'textbox' in c:boxes=[boxes[c['textbox']]]
        if op!='insert_textbox' and not boxes:raise DocumentError('No matching textbox object')
        if op=='insert_textbox':
            p=OxmlElement('w:p');r=OxmlElement('w:r');p.append(r)
            pict=OxmlElement('w:pict');r.append(pict)
            shape=parse_xml('<v:shape xmlns:v="urn:schemas-microsoft-com:vml" id="AgentOSTextbox" type="#_x0000_t202" style="width:300pt;height:40pt"><v:textbox/></v:shape>')
            pict.append(shape);content=OxmlElement('w:txbxContent');shape[0].append(content)
            bp=OxmlElement('w:p');content.append(bp);set_text(bp,c['text'])
            place([p],c.get('destination','end'))
        elif op=='delete_textboxes':
            for box in boxes:box.getparent().remove(box)
        elif op=='set_textboxes':
            for box in boxes:
                for content in box.iter(qn('w:txbxContent')):set_text(content,c['text'])
        else:
            hosts=host_paragraphs(boxes);p=OxmlElement('w:p')
            for box in boxes:
                reset_floating_position(box)
                run=OxmlElement('w:r');run.append(box);p.append(run)
            place([p],c.get('destination','end'))
            release_hosts(hosts,p)
    elif op in {'add_footnote','add_endnote'}:
        kind=op.removeprefix('add_');reltype='http://schemas.openxmlformats.org/officeDocument/2006/relationships/'+kind+'s'
        related=next((rel.target_part for rel in document.part.rels.values() if rel.reltype==reltype),None)
        if related is None:
            related=Part(PackURI('/word/'+kind+'s.xml'),'application/vnd.openxmlformats-officedocument.wordprocessingml.'+kind+'s+xml',
                         ('<w:'+kind+'s xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"/>').encode(),document.part.package)
            document.part.relate_to(related,reltype)
        root=parse_xml(related.blob)
        identity=max([int(x.get(qn('w:id'))) for x in root]+[0])+1
        note=OxmlElement('w:'+kind);note.set(qn('w:id'),str(identity));root.append(note)
        p=OxmlElement('w:p');note.append(p);run=OxmlElement('w:r');p.append(run)
        mark=OxmlElement('w:'+kind+'Ref');run.append(mark)
        r=OxmlElement('w:r');p.append(r);t=OxmlElement('w:t');t.text=c['text'];r.append(t)
        from lxml import etree
        related._blob=etree.tostring(root,xml_declaration=True,encoding='UTF-8',standalone=True)
        anchor=target(c.get('destination','end'));rr=OxmlElement('w:r');ref=OxmlElement('w:'+kind+'Reference');ref.set(qn('w:id'),str(identity));rr.append(ref);anchor.append(rr)
    elif op=='add_comment':
        from copy import deepcopy
        from docx.text.run import Run
        needle=c['anchor'];found=False
        if not needle:raise DocumentError('Comment anchor must be nonempty')
        for p in document.paragraphs:
            if needle not in p.text:continue
            # Split at literal-range boundaries, preserving each original run's
            # formatting. A comment anchor may span several formatting runs.
            begin=p.text.index(needle);end=begin+len(needle);offset=0;selected=[]
            for run in list(p.runs):
                original=run.text;stop=offset+len(original)
                if stop>begin and offset<end:
                    lo=max(0,begin-offset);hi=min(len(original),end-offset)
                    parts=[(original[:lo],False),(original[lo:hi],True),(original[hi:],False)]
                    marker=run._r
                    for value,inside in parts:
                        if not value:continue
                        new=deepcopy(run._r);replacement=Run(new,p);replacement.text=value
                        marker.addprevious(new)
                        if inside:selected.append(replacement)
                    marker.getparent().remove(marker)
                offset=stop
            if selected:
                document.add_comment(selected,c['text'],author='AgentOS');found=True
            if found:break
        if not found:raise DocumentError('Comment anchor must occur in one paragraph text range')
    elif op=='page_breaks':
        if c.get('all_sections'):
            title=title_node()
            heads=[n for n in list(body) if n is not title and _heading(document,n)]
            for node in heads[1:]:
                p=OxmlElement('w:p');run=OxmlElement('w:r');br=OxmlElement('w:br');br.set(qn('w:type'),'page');run.append(br);p.append(run);node.addprevious(p)
        else:
            node=target(c['destination'])
            if c.get('remove'):
                for br in node.xpath('.//w:br[@w:type="page"]|./w:pPr/w:pageBreakBefore'):br.getparent().remove(br)
                following=node.getnext()
                while following is not None and following.tag==qn('w:p'):
                    for br in following.xpath('./w:pPr/w:pageBreakBefore'):br.getparent().remove(br)
                    if _content(following).strip():
                        # A leading manual break belongs to this boundary; a
                        # break following actual paragraph text does not.
                        for item in list(following.iter()):
                            if item.tag==qn('w:t') and (item.text or '').strip():break
                            if item.tag==qn('w:br') and item.get(qn('w:type'))=='page':item.getparent().remove(item)
                        break
                    else:
                        for br in following.xpath('.//w:br[@w:type="page"]'):br.getparent().remove(br)
                    following=following.getnext()
            else:
                p=OxmlElement('w:p');run=OxmlElement('w:r');br=OxmlElement('w:br');br.set(qn('w:type'),'page');run.append(br);p.append(run)
                if c.get('before'):node.addprevious(p)
                else:node.addnext(p)
    elif op=='replace_section_text':
        from .edits import replace_in_paragraph
        from lxml import etree
        for node in section_nodes(c['section']):
            if node.tag==qn('w:p'):
                plain=etree.fromstring(etree.tostring(node))
                replace_in_paragraph(plain,c['old'],c['text'])
                node.getparent().replace(node,parse_xml(etree.tostring(plain)))
    elif op=='set_paragraph_style':
        from docx.enum.style import WD_STYLE_TYPE
        paragraph=Paragraph(text_node(c),document._body)
        style=next((item for item in document.styles
                    if item.type==WD_STYLE_TYPE.PARAGRAPH and item.name==c['style']),None)
        if style is None:raise DocumentError('Unknown paragraph style')
        paragraph.style=style
    elif op=='set_paragraph_format':
        from docx.enum.text import WD_ALIGN_PARAGRAPH
        from docx.shared import Inches, Pt
        formatting=Paragraph(text_node(c),document._body).paragraph_format
        alignment={'left':WD_ALIGN_PARAGRAPH.LEFT,'center':WD_ALIGN_PARAGRAPH.CENTER,
                   'right':WD_ALIGN_PARAGRAPH.RIGHT,'justify':WD_ALIGN_PARAGRAPH.JUSTIFY}
        if 'alignment' in c:formatting.alignment=alignment[c['alignment']]
        if 'space_before' in c:formatting.space_before=Pt(c['space_before'])
        if 'space_after' in c:formatting.space_after=Pt(c['space_after'])
        if 'line_spacing' in c:formatting.line_spacing=float(c['line_spacing'])
        if 'left_indent' in c:formatting.left_indent=Inches(c['left_indent'])
        if 'right_indent' in c:formatting.right_indent=Inches(c['right_indent'])
        if 'first_line_indent' in c:formatting.first_line_indent=Inches(c['first_line_indent'])
    elif op=='set_text_format':
        _format_text(Paragraph(text_node(c),document._body),c)
    elif op=='set_page_orientation':
        from docx.enum.section import WD_ORIENT
        for section in sections_for(c):
            landscape=c['orientation']=='landscape'
            section.orientation=WD_ORIENT.LANDSCAPE if landscape else WD_ORIENT.PORTRAIT
            short=min(section.page_width,section.page_height)
            long=max(section.page_width,section.page_height)
            section.page_width,section.page_height=(long,short) if landscape else (short,long)
    elif op in {'set_header','set_footer','remove_header','remove_footer'}:
        kind='header' if 'header' in op else 'footer'
        for section in sections_for(c):
            container=getattr(section,kind)
            if op.startswith('remove'):
                if container.is_linked_to_previous:
                    # Inherited content belongs to the section that defines it.
                    if 'section' in c:raise DocumentError('Selected section has no explicit '+kind+' definition')
                    continue
                container.is_linked_to_previous=True
            else:
                if container.is_linked_to_previous:container.is_linked_to_previous=False
                write_container(container,c['text'])
    elif op=='add_page_number':
        from docx.enum.text import WD_ALIGN_PARAGRAPH
        kind=c.get('position','footer')
        alignment={'left':WD_ALIGN_PARAGRAPH.LEFT,'center':WD_ALIGN_PARAGRAPH.CENTER,
                   'right':WD_ALIGN_PARAGRAPH.RIGHT}[c.get('alignment','center')]
        for section in sections_for(c):
            container=getattr(section,kind)
            if container.is_linked_to_previous:container.is_linked_to_previous=False
            paragraphs=list(container.paragraphs)
            paragraph=next((p for p in reversed(paragraphs)
                            if not p.text.strip() and not p._p.xpath('.//w:fldSimple|.//w:instrText')),None)
            if paragraph is None:paragraph=container.add_paragraph()
            paragraph.alignment=alignment
            field=OxmlElement('w:fldSimple');field.set(qn('w:instr'),' PAGE ')
            run=OxmlElement('w:r');value=OxmlElement('w:t');value.text='1'
            run.append(value);field.append(run);paragraph._p.append(field)
    elif op=='add_table':
        table=document.add_table(rows=c['rows'],cols=c['columns'])
        if any(style.name=='Table Grid' for style in document.styles):table.style='Table Grid'
        place([table._tbl],c.get('destination','end'))
    elif op=='add_table_row':
        table=document.tables[c.get('table',-1)]
        values=c.get('values') or []
        if len(values)>len(table.columns):raise DocumentError('Row has more values than table columns')
        row=table.add_row()
        for cell,value in zip(row.cells,values):cell.text=str(value)
    elif op=='merge_table_cells':
        table=document.tables[c['table']]
        rows,columns=len(table.rows),len(table.columns)
        corner=(c['start_row'],c['start_column']);far=(c['end_row'],c['end_column'])
        if not all(0<=r<rows and 0<=q<columns for r,q in (corner,far)):
            raise DocumentError('Merge range is outside the table')
        if corner[0]>far[0] or corner[1]>far[1]:raise DocumentError('Merge range must be ordered')
        if corner==far:raise DocumentError('Merge range must cover at least two cells')
        table.cell(*corner).merge(table.cell(*far))
    else:raise DocumentError('Unknown structured DOCX operation')


def execute_document(filename, commands, *, expected_revision, assets=None, context=None):
    """Apply bounded typed edits atomically and retain the session's title role."""
    from .edits import OPERATIONS, apply_edit
    from .docx_context import DocxContext
    from docx import Document
    if not isinstance(commands,list) or not 1<=len(commands)<=16 or len(json.dumps(commands))>32768:
        raise DocumentError('Expected 1–16 bounded document commands')
    assets=assets or {}
    session=context or DocxContext.open(filename)
    session.check(filename,expected_revision)
    pending_session=session.fork()
    fields={'set_title':['text'],'set_textbox':['text'],'replace_text':['old','text'],
            'remove_footnotes':['text'],'prefix_footnotes':['text'],'set_endnotes':['text'],
            'remove_endnotes':['anchor'],'set_comments':['text'],'remove_comments':['anchor']}
    def writer(raw,pending):
        pending.write_bytes(raw)
        document=Document(pending);pending_session.prepare(document);document.save(pending)
        effects=[]
        for command in commands:
            command=dict(command);op=command['op']
            if 'arguments'in command:
                for name,value in zip(fields.get(op,[]),command['arguments']):command.setdefault(name,value)
            before=_document_effect_state(pending,pending_session)
            if op in OPERATIONS and op not in {'set_title','remove_title','set_textbox'}:
                arguments=[command[name]for name in fields.get(op,[])] if op in fields else []
                result=apply_edit(pending,op,expected_revision=revision(pending),arguments=arguments)
            else:
                if op=='set_textbox':command['op']='set_textboxes'
                document=Document(pending);_docx(document,command,assets,pending_session);document.save(pending)
            after=_document_effect_state(pending,pending_session)
            effects.append({'operation':op,'changed':before!=after,
                            'changes':{key:{'before':before.get(key),'after':after.get(key)}
                                       for key in before.keys()|after.keys() if before.get(key)!=after.get(key)}})
        from .documents import inspect_document
        inspect_document(pending)
        return {'operations':len(commands),'effects':effects}
    result=commit_file(filename,expected_revision,'.docx',writer)
    session.accept(pending_session,result['revision'])
    return result


def _document_effect_state(filename,context):
    """Compact factual readback; never infer whether the user's task is done."""
    from docx import Document
    from docx.oxml.ns import qn
    from .docx_context import logical_textboxes,logical_images,header_footer_state,page_sections
    from .edits import document_state
    document=Document(filename);body=document._element.body
    title=context.resolve_title(document)
    def position(node):
        block=node
        while block.getparent() is not None and block.getparent() is not body:block=block.getparent()
        return list(body).index(block) if block.getparent() is body else None
    result={'title':_content(title) if title is not None else None,
            'body_text':[_content(p._p)for p in document.paragraphs if _content(p._p).strip()],
            'tables':[{'body_position':position(t._tbl),'rows':len(t.rows),
                       'columns':len(t.columns),
                       'merged':bool(t._tbl.xpath('.//w:gridSpan|.//w:vMerge'))}for t in document.tables],
            'images':[{'body_position':position(image)}for image in logical_images(body)],
            'textboxes':[{'body_position':position(box),'text':_content(next(box.iter(qn('w:txbxContent'))))}
                         for box in logical_textboxes(body)],
            'document_sections':header_footer_state(document),
            'page_sections':page_sections(document),
            'paragraph_styles':[paragraph.style.name for paragraph in document.paragraphs],
            'formatting':_formatting_signature(document)}
    raw=document_state(filename)
    for key in ['page_breaks','footnotes','endnotes','comments']:result[key]=raw[key]
    return result


def execute_presentation(filename, commands, *, expected_revision, assets=None):
    from pptx import Presentation
    from pptx.enum.shapes import MSO_SHAPE_TYPE
    from pptx.util import Inches
    if not isinstance(commands,list) or not 1<=len(commands)<=16 or len(json.dumps(commands))>32768:
        raise DocumentError('Expected 1–16 bounded presentation commands')
    assets=assets or {}
    def writer(raw,pending):
        prs=Presentation(io.BytesIO(raw))
        def slide(value):
            if value=='last':return prs.slides[-1]
            if isinstance(value,int) and 1<=value<=len(prs.slides):return prs.slides[value-1]
            found=[s for s in prs.slides if any(sh.has_text_frame and sh.text.strip()==value for sh in s.shapes)]
            if len(found)!=1:raise DocumentError('Slide selector must match exactly once')
            return found[0]
        def shapes(s,c):
            if 'shape' in c:return [s.shapes[c['shape']]]
            if c.get('kind')=='pictures':return [sh for sh in s.shapes if sh.shape_type==MSO_SHAPE_TYPE.PICTURE]
            if c.get('kind')=='tables':return [sh for sh in s.shapes if sh.has_table]
            if c.get('kind')=='title':return [presentation_title(s)] if presentation_title(s) is not None else []
            if 'contains' in c:return [sh for sh in s.shapes if sh.has_text_frame and c['contains'] in sh.text]
            raise DocumentError('An explicit shape selection is required')
        def add_text(s,value):
            box=s.shapes.add_textbox(Inches(1),Inches(1),Inches(8),Inches(1));box.text=value;return box
        for c in commands:
            op=c['op']
            if op=='delete_slides':
                selected=[slide(v) for v in c['slides']]
                if len(selected)!=len({id(s) for s in selected}) or len(selected)>=len(prs.slides):raise DocumentError('Invalid slide deletion')
                for s in selected:
                    node=next(n for n in prs.slides._sldIdLst if prs.part.related_slide(n.rId) is s)
                    prs.part.drop_rel(node.rId);prs.slides._sldIdLst.remove(node)
                continue
            if op in {'swap_slides','reverse_slides','move_slide'}:
                order=list(prs.slides._sldIdLst)
                if op=='swap_slides':
                    a,b=c['slides'];order[a-1],order[b-1]=order[b-1],order[a-1]
                elif op=='reverse_slides':
                    a,b=c['start'],c['end'];order[a-1:b]=reversed(order[a-1:b])
                else:
                    node=order.pop(c['slide']-1);at=len(order) if c['destination']=='end' else c['destination']-1;order.insert(at,node)
                prs.slides._sldIdLst[:]=order;continue
            if op=='add_slide':
                layout=min(prs.slide_layouts,key=lambda x:len(x.placeholders))
                prs.slides.add_slide(layout);node=prs.slides._sldIdLst[-1]
                if c.get('after')!='end':
                    prs.slides._sldIdLst.remove(node);prs.slides._sldIdLst.insert(c['after'],node)
                continue
            s=slide(c['slide'])
            if op=='set_notes':
                frame=s.notes_slide.notes_text_frame
                if frame is None:raise DocumentError('Slide has no notes placeholder')
                frame.text=c['text']
            elif op=='set_shape_geometry':
                for sh in shapes(s,c):
                    if 'left' in c:sh.left=Inches(c['left'])
                    if 'top' in c:sh.top=Inches(c['top'])
                    if 'width' in c:sh.width=Inches(c['width'])
                    if 'height' in c:sh.height=Inches(c['height'])
                    if 'rotation' in c:sh.rotation=c['rotation']
            elif op=='set_text_format':
                from pptx.enum.text import PP_ALIGN
                alignment={'left':PP_ALIGN.LEFT,'center':PP_ALIGN.CENTER,
                           'right':PP_ALIGN.RIGHT,'justify':PP_ALIGN.JUSTIFY}
                for sh in shapes(s,c):
                    if not sh.has_text_frame:raise DocumentError('Selected shape has no text frame')
                    for paragraph in sh.text_frame.paragraphs:
                        if 'alignment' in c:paragraph.alignment=alignment[c['alignment']]
                        for run in paragraph.runs:_ppt_format_run(run,c)
            elif op=='set_shape_fill':
                from pptx.dml.color import RGBColor
                for sh in shapes(s,c):
                    if not hasattr(sh,'fill'):raise DocumentError('Selected shape has no fill')
                    sh.fill.solid();sh.fill.fore_color.rgb=RGBColor.from_string(c['color'].upper())
            elif op=='set_title':
                selected=s.shapes[c['shape']] if 'shape' in c else presentation_title(s)
                if selected is not None:_set_shape_text(selected,c['text'])
                else:add_text(s,c['text'])
            elif op=='copy_title':
                source=slide(c['source']);value=presentation_title(source).text
                title=presentation_title(s)
                candidates=[sh for sh in s.shapes if sh.has_text_frame and (title is None or sh.shape_id!=title.shape_id)]
                label='heading '+str(c.get('heading',1))
                exact=[sh for sh in candidates if sh.text.strip().lower()==label]
                if exact:_set_shape_text(exact[0],value)
                else:raise DocumentError('Destination heading is ambiguous; use explicit set_shape_text')
            elif op=='delete_shapes':
                for sh in shapes(s,c):sh._element.getparent().remove(sh._element)
            elif op=='clear_text':
                for sh in s.shapes:
                    if sh.has_text_frame:sh.text=''
            elif op=='replace_text':
                for sh in s.shapes:
                    if sh.has_text_frame:
                        for p in sh.text_frame.paragraphs:
                            if c['old'] in p.text:
                                value=p.text.replace(c['old'],c['text']);p.text=value
            elif op in {'move_shapes','copy_shapes'}:
                dest=slide(c['destination'])
                for sh in shapes(s,c):
                    node=deepcopy(sh._element)
                    # Copy cross-part relationships, including embedded images.
                    for el in node.iter():
                        for name,value in list(el.attrib.items()):
                            if name.startswith('{http://schemas.openxmlformats.org/officeDocument/2006/relationships}'):
                                rel=s.part.rels[value]
                                el.set(name,dest.part.relate_to(rel.target_ref if rel.is_external else rel.target_part,rel.reltype,rel.is_external))
                    ids=[x.shape_id for x in dest.shapes]
                    for cn in node.xpath('.//p:cNvPr'):cn.set('id',str(max(ids+[0])+1))
                    dest.shapes._spTree.insert_element_before(node,'p:extLst')
                    if c.get('upper_left'):
                        moved=dest.shapes[-1];moved.left=0;moved.top=0
                    if op=='move_shapes':sh._element.getparent().remove(sh._element)
            elif op=='insert_image':
                s.shapes.add_picture(str(_asset(assets,c['asset'])),Inches(c.get('left',1)),Inches(c.get('top',1)),width=Inches(c.get('width',4)))
            elif op=='insert_text':add_text(s,c['text'])
            elif op=='insert_table':
                if c.get('asset'):
                    import openpyxl
                    wb=openpyxl.load_workbook(_asset(assets,c['asset']),data_only=True)
                    try:values=list(wb.active.values)
                    finally:wb.close()
                else:values=[['']*c['columns'] for _ in range(c['rows'])]
                if not values or len(values)>1000 or len(values[0])>100:raise DocumentError('Table size out of bounds')
                table=s.shapes.add_table(len(values),len(values[0]),Inches(1),Inches(1),Inches(8),Inches(3)).table
                for i,row in enumerate(values):
                    for j,value in enumerate(row):table.cell(i,j).text='' if value is None else str(value)
            elif op in {'delete_table_row','append_table_row'}:
                tables=[sh.table for sh in s.shapes if sh.has_table];table=tables[c.get('table',0)]
                if op=='delete_table_row':
                    rows=list(table._tbl.tr_lst)
                    if 'contains' in c:rows=[row for row in rows if c['contains'].lower() in ''.join(row.xpath('.//a:t/text()')).lower()]
                    else:rows=[rows[c['row']]]
                    for row in rows:table._tbl.remove(row)
                else:
                    row=deepcopy(table._tbl.tr_lst[-1]);table._tbl.append(row)
                    for tc,value in zip(row.tc_lst,c['values']):
                        texts=tc.xpath('.//a:t')
                        if texts:texts[0].text=str(value)
                        for t in texts[1:]:t.text=''
            elif op=='set_table_cell':
                table=[sh.table for sh in s.shapes if sh.has_table][c.get('table',0)]
                table.cell(c['row'],c['column']).text=c['text']
            elif op=='set_shape_text':
                for sh in shapes(s,c):_set_shape_text(sh,c['text'])
            elif op=='chart_values':
                from pptx.chart.data import CategoryChartData
                chart=next(sh.chart for sh in s.shapes if sh.has_chart)
                data=CategoryChartData();data.categories=[x.label for x in chart.plots[0].categories]
                for i,series in enumerate(chart.series):
                    values=list(series.values)
                    if i==c.get('series',0):values[:len(c['values'])]=c['values']
                    data.add_series(series.name,values)
                chart.replace_data(data)
            else:raise DocumentError('Unknown presentation operation')
        prs.save(pending);Presentation(pending)
        return {'operations':len(commands),'slides_after':len(prs.slides)}
    return commit_file(filename,expected_revision,'.pptx',writer)


PPTX_CATALOG = '''Return {"commands":[...]} or {"unsupported":"reason"}. Commands execute sequentially.
Every command has op. Slide selectors are one-based numbers, "last", or an exact title.
Operations and fields:
set_title(slide,text,shape optional zero-based override); copy_title(slide destination,source,heading one-based default 1);
delete_slides(slides:list); swap_slides(slides:[a,b] numbers); reverse_slides(start,end);
move_slide(slide number,destination number or "end"); add_slide(after number or "end");
delete_shapes(slide,selection); clear_text(slide); replace_text(slide,old,text);
move_shapes(slide,destination,selection,upper_left optional); copy_shapes(same fields);
insert_image(slide,asset,left/top/width optional inches); insert_text(slide,text);
insert_table(slide,asset OR rows,columns); delete_table_row(slide,contains OR row zero-based);
append_table_row(slide,values list); set_table_cell(slide,table zero-based default 0,row,column,text);
set_shape_text(slide,selection,text); chart_values(slide,values list,series zero-based default 0);
set_shape_geometry(slide,selection,left/top/width/height inches and/or rotation degrees);
set_text_format(slide,selection,font_size/bold/italic/underline/color six-digit hex/font/alignment);
set_shape_fill(slide,selection,color six-digit hex); set_notes(slide,text).
Shape selection: shape zero-based index OR kind:"pictures"/"tables"/"title" OR contains:substring.
Use shape indices from actual state; never guess which picture depicts a person or boots.
Do not invent missing assets or infer visual identities from slide numbers.'''


DOCX_CATALOG = '''Return {"commands":[...]} or {"unsupported":"reason"}. Each command has op.
Existing operations: remove_last_row,remove_last_table,remove_images,remove_page_breaks,remove_title (arguments:[]);
set_title,set_textbox,remove_footnotes,prefix_footnotes,set_endnotes,remove_endnotes,set_comments,remove_comments
(arguments:[text]); replace_text(arguments:[old,new]). Commands execute sequentially.
Additional operations and fields:
delete_section(section); move_section(section,destination); swap_sections(section,other);
delete_paragraph(section optional,paragraph one-based main-text index OR prefix); move_paragraph(paragraph,destination);
delete_hyperlink_paragraphs(); delete_sentence(section,paragraph,sentence); rotate_last_sentence(section,paragraph);
move_table(table zero-based default -1,destination); delete_table_row(table default -1,row zero-based default -1);
insert_table(asset, destination); insert_image(asset,destination,before optional,width_inches optional);
move_images(section,destination); delete_images(section optional);
insert_textbox(text,destination); move_textboxes(destination); delete_textboxes();
add_footnote(text,destination); add_endnote(text,destination); add_comment(anchor,text);
page_breaks(all_sections:true) OR page_breaks(destination,before optional,remove optional);
replace_section_text(section,old,text).
set_paragraph_style(paragraph OR title OR prefix,style existing paragraph style);
set_paragraph_format(paragraph OR title OR prefix,alignment left/center/right/justify,
  space_before/space_after points,line_spacing multiple,left_indent/right_indent/first_line_indent inches);
set_text_format(paragraph OR title OR prefix,text optional literal,bold/italic/underline,
  size points,color six-digit hex,font family); set_page_orientation(orientation,section optional).
Destinations: end,title,one-based main-text paragraph integer, section:EXACT HEADING,
section_end:EXACT HEADING,or unique paragraph prefix. Main-text indices exclude title and headings.
Use only supplied assets. Do not invent absent assets or change unrelated content.'''


def inspect_office(filename):
    """Bounded semantic state for callers; no evaluation data."""
    path=Path(filename)
    if path.suffix.lower()=='.docx':
        from docx import Document
        from .edits import document_state
        doc=Document(path);state=document_state(path)
        state['paragraphs']=[{'index':i+1,'text':p.text[:1500],'style':p.style.name} for i,p in enumerate(doc.paragraphs)]
        return state
    if path.suffix.lower()=='.pptx':
        from pptx import Presentation
        from pptx.enum.shapes import MSO_SHAPE_TYPE
        prs=Presentation(path)
        return {'slides':[{'index':i+1,'title':s.shapes.title.text if s.shapes.title else None,
             'inferred_title':presentation_title(s).text if presentation_title(s) is not None else None,
             'title_source':'native' if s.shapes.title is not None else 'font-size/top-position heuristic; override by shape index',
             'shapes':[{'index':j,'name':sh.name,'text':sh.text[:1000] if sh.has_text_frame else None,
                'picture':sh.shape_type==MSO_SHAPE_TYPE.PICTURE,'left':sh.left,'top':sh.top,
                'table':[[c.text for c in row.cells] for row in sh.table.rows] if sh.has_table else None}
               for j,sh in enumerate(s.shapes)]} for i,s in enumerate(prs.slides)]}
    if path.suffix.lower()=='.xlsx':
        import openpyxl
        book=openpyxl.load_workbook(path,data_only=False);cached=openpyxl.load_workbook(path,data_only=True)
        try:
            sheets=[];budget=650
            for sheet in book:
                cells=[];last_value_row=0;nonempty=0
                for row in sheet:
                    for cell in row:
                        if cell.value is not None:
                            last_value_row=max(last_value_row,cell.row);nonempty+=1
                            if budget>0:
                                cells.append([cell.coordinate,str(cell.value)[:300],str(cached[sheet.title][cell.coordinate].value)[:300]])
                                budget-=1
                sheets.append({'name':sheet.title,'rows':sheet.max_row,'columns':sheet.max_column,'cells':cells,
                               'last_value_row':last_value_row,'nonempty_cells':nonempty})
            return {'active':book.active.title,'sheets':sheets,'truncated':budget<=0}
        finally:book.close();cached.close()
    raise DocumentError('Unsupported Office format')


def _order_key(value):
    """Total order for mixed cell values: numbers, text, booleans, then blanks."""
    if value is None or value=='':return (3,0,'')
    if isinstance(value,bool):return (2,int(value),'')
    if isinstance(value,(int,float)):return (0,value,'')
    return (1,0,str(value).casefold())


def execute_workbook(filename, commands, *, expected_revision, assets=None):
    import openpyxl
    from openpyxl.formula.translate import Translator
    from openpyxl.styles import Font, PatternFill
    from openpyxl.utils import get_column_letter
    from openpyxl.utils.cell import range_boundaries
    from .range_parser import _delete_interval, _move, parse_areas, shift_workbook_formulas
    if not isinstance(commands,list) or not 1<=len(commands)<=32 or len(json.dumps(commands))>49152:
        raise DocumentError('Expected a bounded workbook program')
    def writer(raw,pending):
        if len(commands)==1 and commands[0]['op']=='round_range':
            from .spreadsheets import round_range
            pending.write_bytes(raw)
            options={k:v for k,v in commands[0].items() if k!='op'}
            result=round_range(pending,expected_revision=revision(pending),**options)
            return {'operations':1,'rounding':result}
        book=openpyxl.load_workbook(io.BytesIO(raw))
        cached=openpyxl.load_workbook(io.BytesIO(raw),data_only=True)
        def area(sheet,reference):
            a,b,c,d=range_boundaries(reference)
            if None in (a,b,c,d) or (c-a+1)*(d-b+1)>100000:raise DocumentError('Bounded explicit cell range required')
            return sheet[reference]
        def value(sheet,row,col):
            v=sheet.cell(row,col).value
            return cached[sheet.title].cell(row,col).value if sheet.cell(row,col).data_type=='f' else v
        def compare(v,cond):
            op=cond.get('operator','equals');rhs=cond.get('value')
            if op=='equals':return str(v)==str(rhs)
            if op=='contains':return str(rhs) in str(v)
            if op=='contains_any':return any(str(item) in str(v) for item in rhs)
            if op=='blank':return v is None or v==''
            if op=='integer':return isinstance(v,(float,int)) and float(v).is_integer()
            if op=='in':return str(v) in [str(x) for x in rhs]
            raise DocumentError('Unknown row predicate')
        def structural(target,axis,start,amount,deleting):
            # openpyxl moves cell values but not formula text or merge extents.
            merged=[(r.min_col,r.min_row,r.max_col,r.max_row) for r in target.merged_cells.ranges]
            for min_col,min_row,max_col,max_row in merged:
                target.unmerge_cells(start_row=min_row,start_column=min_col,end_row=max_row,end_column=max_col)
            if axis=='row':
                target.delete_rows(start,amount) if deleting else target.insert_rows(start,amount)
            else:
                target.delete_cols(start,amount) if deleting else target.insert_cols(start,amount)
            for min_col,min_row,max_col,max_row in merged:
                if axis=='row':
                    adjusted=_delete_interval(min_row,max_row,start,amount) if deleting else (_move(min_row,start,amount),_move(max_row,start,amount))
                else:
                    adjusted=_delete_interval(min_col,max_col,start,amount) if deleting else (_move(min_col,start,amount),_move(max_col,start,amount))
                if adjusted is None:continue
                begin,end=adjusted
                if axis=='row':target.merge_cells(start_row=begin,start_column=min_col,end_row=end,end_column=max_col)
                else:target.merge_cells(start_row=min_row,start_column=begin,end_row=max_row,end_column=end)
            return shift_workbook_formulas(book,target.title,axis,start,amount,deleting)
        for c in commands:
            op=c['op'];sheet=book[c.get('sheet',book.active.title)]
            if op=='set_cells':
                for cell,v in c['cells'].items():
                    if not re.fullmatch(r'[A-Z]{1,3}[1-9][0-9]{0,6}',cell):raise DocumentError('Invalid cell address')
                    if isinstance(v,str) and v.startswith('='):check_formula(v)
                    sheet[cell]=v
            elif op=='fill_formula':
                check_formula(c['formula']);origin=c.get('origin',c['range'].split(':')[0])
                for row in area(sheet,c['range']):
                    for cell in row:cell.value=Translator(c['formula'],origin=origin).translate_formula(cell.coordinate)
            elif op=='strip_spaces':
                for title,rect in parse_areas(c['range'],sheet.title):
                    target=book[title]
                    min_col,min_row,max_col,max_row=rect
                    for row in range(min_row,max_row+1):
                        for col in range(min_col,max_col+1):
                            cell=target._cells.get((row,col))
                            if cell is not None and isinstance(cell.value,str):
                                cell.value=''.join(cell.value.split())
            elif op=='conditional_update':
                for row in range(c['start'],c['end']+1):
                    if all(compare(value(sheet,row,cond['column']),cond) for cond in c['conditions']):
                        for col,v in c['set'].items():sheet.cell(row,int(col)).value=v
            elif op in {'delete_rows','filter_rows','move_rows'}:
                selected=[row for row in range(c['start'],c['end']+1)
                          if all(compare(value(sheet,row,cond['column']),cond) for cond in c['conditions'])]
                if op!='delete_rows':
                    dest=book[c.get('destination_sheet',sheet.title)];at=c.get('destination_row',dest.max_row+1)
                    values=[[sheet.cell(row,col).value for col in range(1,sheet.max_column+1)] for row in selected]
                    for i,row in enumerate(values):
                        for j,v in enumerate(row,1):dest.cell(at+i,j).value=v
                if op in {'delete_rows','move_rows'}:
                    for row in reversed(selected):sheet.delete_rows(row)
            elif op=='replace_from_map':
                source=book[c['map_sheet']];mapping={value(source,row,c['key_column']):value(source,row,c['value_column']) for row in range(c.get('map_start',1),source.max_row+1)}
                for col in c['columns']:
                    for row in range(c['start'],c['end']+1):
                        v=value(sheet,row,col)
                        if v in mapping:sheet.cell(row,col).value=mapping[v]
            elif op=='merge_equal':
                begin=c['start']
                for row in range(begin+1,c['end']+2):
                    if row==c['end']+1 or value(sheet,row,c['key_column'])!=value(sheet,begin,c['key_column']):
                        if row-begin>1:sheet.merge_cells(start_row=begin,end_row=row-1,start_column=c['column'],end_column=c['column'])
                        begin=row
            elif op=='split_first_letter':
                for row in range(c['start'],c['end']+1):
                    v=str(value(sheet,row,c['source_column']) or '');m=re.search(r'[A-Za-z]',v)
                    if m:sheet.cell(row,c['source_column']).value=v[:m.start()];sheet.cell(row,c['destination_column']).value=v[m.start():]
            elif op=='move_from_next_row':
                for row in range(c['start'],c['end']+1):
                    if compare(value(sheet,row,c['key_column']),{'value':c['key'],'operator':c.get('key_operator','equals')}) and value(sheet,row,c['empty_column']) in (None,''):
                        for col in c['columns']:
                            sheet.cell(row,col).value=sheet.cell(row+1,col).value;sheet.cell(row+1,col).value=None
            elif op=='clear_range':
                mode=c.get('mode','contents')
                for title,rect in parse_areas(c['range'],sheet.title):
                    target=book[title]
                    min_col,min_row,max_col,max_row=rect
                    for row in range(min_row,max_row+1):
                        for col in range(min_col,max_col+1):
                            cell=target._cells.get((row,col))
                            if cell is None:continue
                            if mode in {'contents','all'}:cell.value=None
                            if mode in {'formats','all'}:
                                cell.font=Font();cell.fill=PatternFill();cell.number_format='General'
            elif op in {'insert_rows','insert_columns','remove_rows','remove_columns'}:
                axis='row' if op.endswith('rows') else 'column'
                deleting=op.startswith('remove')
                start=int(c['start']);amount=int(c.get('count',1))
                if amount<1 or amount>5000:raise DocumentError('Structural count must be between 1 and 5000')
                if start+amount-1>(1048576 if axis=='row' else 16384):raise DocumentError('Structural edit exceeds the sheet boundary')
                structural(sheet,axis,start,amount,deleting)
            elif op=='sort_range':
                from functools import cmp_to_key
                min_col,min_row,max_col,max_row=range_boundaries(c['range'])
                if None in (min_col,min_row,max_col,max_row):raise DocumentError('Bounded explicit sort rectangle required')
                for merged in sheet.merged_cells.ranges:
                    if not (merged.max_row<min_row or merged.min_row>max_row or merged.max_col<min_col or merged.min_col>max_col):
                        raise DocumentError('Cannot sort a rectangle containing merged cells')
                for key in c['keys']:
                    if not min_col<=key['column']<=max_col:raise DocumentError('Sort key column is outside the rectangle')
                header=bool(c.get('has_header',True))
                first=min_row+1 if header else min_row
                width=max_col-min_col+1
                from copy import copy
                snapshot=[[(sheet.cell(row,min_col+offset).value,copy(sheet.cell(row,min_col+offset)._style))
                           for offset in range(width)] for row in range(first,max_row+1)]
                def compare_rows(left,right):
                    for key in c['keys']:
                        column=key['column']-min_col
                        direction=1 if key.get('order','ascending')=='ascending' else -1
                        a=_order_key(left[column][0]);b=_order_key(right[column][0])
                        if a!=b:return direction*(1 if a>b else -1)
                    return 0
                for offset,data in enumerate(sorted(snapshot,key=cmp_to_key(compare_rows))):
                    for column,(cell_value,style) in enumerate(data):
                        target=sheet.cell(first+offset,min_col+column)
                        target.value=cell_value;target._style=style
            elif op=='conditional_format':
                from openpyxl.formatting.rule import CellIsRule,ColorScaleRule,DataBarRule,FormulaRule
                kind=c['rule']
                fill=PatternFill(start_color=c['fill'],end_color=c['fill'],fill_type='solid') if 'fill' in c else None
                font=Font(color=c['font_color']) if 'font_color' in c else None
                if kind=='cell':
                    if 'value' not in c:raise DocumentError('Cell rules need an explicit value')
                    operators={'equal':'equal','not_equal':'notEqual','greater':'greaterThan',
                               'greater_or_equal':'greaterThanOrEqual','less':'lessThan',
                               'less_or_equal':'lessThanOrEqual','between':'between','not_between':'notBetween'}
                    operator=operators[c.get('operator','equal')]
                    def literal(item):
                        if isinstance(item,bool):return 'TRUE' if item else 'FALSE'
                        if isinstance(item,str):return '"'+item.replace('"','""')+'"'
                        return str(item)
                    if operator in {'between','notBetween'}:
                        if 'second_value' not in c:raise DocumentError('Between rules need a second value')
                        formula=[literal(c['value']),literal(c['second_value'])]
                    else:formula=[literal(c['value'])]
                    rule=CellIsRule(operator=operator,formula=formula,fill=fill,font=font)
                elif kind=='formula':
                    if 'formula' not in c:raise DocumentError('Formula rules need an explicit formula')
                    check_formula(c['formula'])
                    rule=FormulaRule(formula=[c['formula'][1:]],fill=fill,font=font)
                elif kind=='color_scale':
                    colors=c.get('colors') or ['F8696B','FFEB84','63BE7B']
                    if len(colors)==2:
                        rule=ColorScaleRule(start_type='min',start_color=colors[0],end_type='max',end_color=colors[1])
                    else:
                        rule=ColorScaleRule(start_type='min',start_color=colors[0],mid_type='percentile',mid_value=50,
                                            mid_color=colors[1],end_type='max',end_color=colors[2])
                elif kind=='data_bar':
                    rule=DataBarRule(start_type='min',end_type='max',color=c.get('bar_color','638EC6'))
                else:raise DocumentError('Unknown conditional formatting rule')
                sheet.conditional_formatting.add(c['range'],rule)
            elif op=='add_chart':
                from openpyxl.chart import BarChart,LineChart,PieChart,Reference
                min_col,min_row,max_col,max_row=range_boundaries(c['data'])
                if None in (min_col,min_row,max_col,max_row):raise DocumentError('Bounded chart data rectangle required')
                if (max_col-min_col+1)*(max_row-min_row+1)>20000:raise DocumentError('Chart data rectangle is too large')
                kinds={'bar':BarChart,'line':LineChart,'pie':PieChart}
                if c['chart'] not in kinds:raise DocumentError('Unsupported chart type')
                chart=kinds[c['chart']]()
                chart.add_data(Reference(sheet,min_col=min_col,min_row=min_row,max_col=max_col,max_row=max_row),
                               titles_from_data=True,from_rows=bool(c.get('series_in_rows',False)))
                if 'categories' in c:
                    first_col,first_row,last_col,last_row=range_boundaries(c['categories'])
                    chart.set_categories(Reference(sheet,min_col=first_col,min_row=first_row,max_col=last_col,max_row=last_row))
                if c.get('title'):chart.title=c['title']
                if 'width' in c:chart.width=c['width']
                if 'height' in c:chart.height=c['height']
                anchor=c.get('anchor') or sheet.cell(row=min_row,column=min(max_col+2,16384)).coordinate
                sheet.add_chart(chart,anchor)
            elif op=='pivot_table':
                min_col,min_row,max_col,max_row=range_boundaries(c['source'])
                if None in (min_col,min_row,max_col,max_row):raise DocumentError('Bounded explicit source rectangle required')
                keys=[int(column) for column in c['rows']]
                values=[(int(spec['column']),spec.get('summary','sum')) for spec in c['values']]
                for column in keys+[column for column,_ in values]:
                    if not min_col<=column<=max_col:raise DocumentError('Pivot column is outside the source rectangle')
                header=[str(value(sheet,min_row,column) or '') or get_column_letter(column) for column in range(min_col,max_col+1)]
                first=min_row+1 if c.get('has_header',True) else min_row
                members=list(range(first,max_row+1))
                def aggregates(selected):
                    totals=[]
                    for column,summary in values:
                        numbers=[v for v in (value(sheet,row,column) for row in selected)
                                 if isinstance(v,(int,float)) and not isinstance(v,bool)]
                        filled=sum(1 for v in (value(sheet,row,column) for row in selected) if v not in (None,''))
                        if summary=='count':totals.append(filled)
                        elif summary=='sum':totals.append(sum(numbers))
                        elif summary=='average':totals.append(sum(numbers)/len(numbers) if numbers else None)
                        elif summary=='min':totals.append(min(numbers) if numbers else None)
                        else:totals.append(max(numbers) if numbers else None)
                    return totals
                groups={}
                for row in members:groups.setdefault(tuple(value(sheet,row,column) for column in keys),[]).append(row)
                name=c.get('destination_sheet')
                if name is None:
                    name='Pivot';suffix=2
                    while name in book.sheetnames:name='Pivot '+str(suffix);suffix+=1
                    destination=book.create_sheet(name)
                elif name in book.sheetnames:destination=book[name]
                else:destination=book.create_sheet(name)
                anchor_cell=destination[c.get('destination','A1')]
                top,left=anchor_cell.row,anchor_cell.column
                titles=[header[column-min_col] for column in keys]+[f'{summary} of {header[column-min_col]}' for column,summary in values]
                for offset,text in enumerate(titles):destination.cell(top,left+offset).value=text
                ordered=sorted(groups.items(),key=lambda item:tuple(_order_key(v) for v in item[0]))
                for offset,(group,rows) in enumerate(ordered,1):
                    for column,v in enumerate(group):destination.cell(top+offset,left+column).value=v
                    for column,v in enumerate(aggregates(rows),len(keys)):destination.cell(top+offset,left+column).value=v
                if c.get('include_totals',True):
                    row=top+len(ordered)+1
                    destination.cell(row,left).value='Total'
                    for column,v in enumerate(aggregates(members),len(keys)):destination.cell(row,left+column).value=v
            elif op=='format_range':
                from copy import copy
                from openpyxl.styles import Border, Side
                side=Side(style=c['border']) if 'border' in c else None
                for title,rect in parse_areas(c['range'],sheet.title):
                    target=book[title]
                    min_col,min_row,max_col,max_row=rect
                    if (max_col-min_col+1)*(max_row-min_row+1)>100000:
                        raise DocumentError('Bounded explicit cell range required')
                    for row in range(min_row,max_row+1):
                        for col in range(min_col,max_col+1):
                            cell=target.cell(row,col)
                            if any(k in c for k in ('bold','italic','underline','strikethrough','font_size','font_name','font_color')):
                                font=copy(cell.font)
                                if 'bold' in c:font.bold=c['bold']
                                if 'italic' in c:font.italic=c['italic']
                                if 'underline' in c:font.underline='single' if c['underline'] else None
                                if 'strikethrough' in c:font.strike=c['strikethrough']
                                if 'font_size' in c:font.sz=c['font_size']
                                if 'font_name' in c:font.name=c['font_name']
                                if 'font_color' in c:font.color=c['font_color']
                                cell.font=font
                            if 'fill' in c:
                                cell.fill=PatternFill(start_color=c['fill'],end_color=c['fill'],fill_type='solid')
                            if 'number_format' in c:
                                cell.number_format=c['number_format']
                            if any(k in c for k in ('horizontal','vertical','wrap_text')):
                                align=copy(cell.alignment)
                                if 'horizontal' in c:align.horizontal=c['horizontal']
                                if 'vertical' in c:align.vertical=c['vertical']
                                if 'wrap_text' in c:align.wrap_text=c['wrap_text']
                                cell.alignment=align
                            if side is not None:
                                cell.border=Border(left=side,right=side,top=side,bottom=side)
            elif op in {'merge_cells','unmerge_cells'}:
                areas=parse_areas(c['range'],sheet.title)
                if len(areas)!=1:raise DocumentError('Merge expects exactly one A1 rectangle')
                title,rect=areas[0];target=book[title]
                min_col,min_row,max_col,max_row=rect
                if max_col==min_col and max_row==min_row:raise DocumentError('Merge needs at least two cells')
                if op=='merge_cells':target.merge_cells(start_row=min_row,start_column=min_col,end_row=max_row,end_column=max_col)
                else:target.unmerge_cells(start_row=min_row,start_column=min_col,end_row=max_row,end_column=max_col)
            elif op=='data_validation':
                from openpyxl.worksheet.datavalidation import DataValidation
                min_col,min_row,max_col,max_row=range_boundaries(c['range'])
                if None in (min_col,min_row,max_col,max_row):raise DocumentError('Bounded explicit validation rectangle required')
                kinds={'list':'list','whole':'whole','decimal':'decimal','date':'date','time':'time','text_length':'textLength'}
                if c['validation'] not in kinds:raise DocumentError('Unsupported validation type')
                validation=DataValidation(type=kinds[c['validation']],operator=c.get('operator'),
                    formula1=c['formula1'],formula2=c.get('formula2'),allow_blank=bool(c.get('allow_blank',True)),
                    showErrorMessage=True)
                validation.add(c['range'])
                sheet.add_data_validation(validation)
            elif op=='freeze_panes':
                if not re.fullmatch(r'[A-Z]{1,3}[1-9][0-9]{0,6}',c['cell']):raise DocumentError('Invalid cell address')
                sheet.freeze_panes=c['cell']
            elif op=='create_sheet':
                name=c.get('name')
                if name is not None and name in book.sheetnames:raise DocumentError('Sheet already exists')
                index=c.get('index')
                book.create_sheet(title=name,index=index) if index is not None else book.create_sheet(title=name)
            elif op=='rename_sheet':
                name=c['new_name']
                if name in book.sheetnames:raise DocumentError('Sheet already exists')
                sheet.title=name
            elif op=='copy_sheet':
                name=c.get('new_name')
                if name is not None and name in book.sheetnames:raise DocumentError('Sheet already exists')
                duplicate=book.copy_worksheet(sheet)
                if name is not None:duplicate.title=name
            elif op=='move_sheet':
                index=int(c['index'])
                if not 0<=index<len(book.sheetnames):raise DocumentError('Sheet index is outside the workbook')
                book.move_sheet(sheet,offset=index-book.index(sheet))
            elif op=='delete_sheet':
                if len(book.sheetnames)==1:raise DocumentError('Cannot delete the only sheet')
                was_active=book.active is sheet
                book.remove(sheet)
                if was_active:book.active=0
            elif op=='transpose_range':
                min_col,min_row,max_col,max_row=range_boundaries(c['range'])
                if None in (min_col,min_row,max_col,max_row):raise DocumentError('Bounded explicit source rectangle required')
                values=[[sheet.cell(row,col).value for col in range(min_col,max_col+1)] for row in range(min_row,max_row+1)]
                destination=book[c.get('target_sheet',sheet.title)]
                anchor=destination[c['target']]
                for i,row_values in enumerate(values):
                    for j,v in enumerate(row_values):destination.cell(anchor.row+j,anchor.column+i).value=v
            else:raise DocumentError('Unknown workbook operation')
        frozen={sheet.title:sheet.freeze_panes for sheet in book.worksheets if sheet.freeze_panes}
        book.save(pending);book.close();cached.close()
        # LibreOffice is the real spreadsheet calculation engine in AgentOS distributions;
        # allow formula-only save solely inside headless GPU RL sandboxes lacking soffice.
        import os as _os,shutil,subprocess,tempfile
        if not shutil.which('libreoffice') and _os.environ.get('AGENTOS_RL_SANDBOX')=='1':
            _restore_frozen_views(pending,frozen)
            return {'operations':len(commands),'calculation':'openpyxl_formula_saved'}
        with tempfile.TemporaryDirectory(prefix='agentos-calc-') as tmp:
            root=Path(tmp);source=root/'input';dest=root/'output';source.mkdir();dest.mkdir()
            staged=source/'workbook.xlsx';shutil.copyfile(pending,staged)
            process=subprocess.run(['libreoffice','-env:UserInstallation='+(root/'profile').as_uri(),
                '--headless','--norestore','--convert-to','xlsx','--outdir',str(dest),str(staged)],capture_output=True,timeout=60)
            result=dest/'workbook.xlsx'
            if process.returncode or not result.is_file():raise DocumentError('Calc recalculation failed')
            shutil.copyfile(result,pending)
        _restore_frozen_views(pending,frozen)
        return {'operations':len(commands),'calculation':'LibreOffice Calc'}
    return commit_file(filename,expected_revision,'.xlsx',writer)


def check_formula(value):
    if not isinstance(value,str) or len(value)>4096 or not value.startswith('='):
        raise DocumentError('Expected a bounded Excel formula')
    if re.search(r'\b(WEBSERVICE|HYPERLINK|DDE|RTD|CALL|REGISTER|IMAGE|FILTERXML)\s*\(|https?:|file:|\[|\|',value,re.I):
        raise DocumentError('External data and executable formulas are not accepted')


XLSX_CATALOG = '''Return {"commands":[...]} or {"unsupported":"reason"}. Commands execute sequentially.
All commands have op and sheet (exact name, optional defaults active); rows/columns are one-based.
set_cells(cells:{"A1":value,...}); fill_formula(range:"A1:A10",formula:"=...",origin:"A1" optional).
Formula translates relative references for each target. Use portable Excel formulas; Calc recalculates.
strip_spaces(range) and clear_range(range) accept comma-separated A1 areas with optional sheet names.
conditional_update(start,end,conditions,set:{"column-number":value});
delete_rows(start,end,conditions); filter_rows(start,end,conditions,destination_sheet,destination_row);
move_rows(same fields); replace_from_map(start,end,columns,map_sheet,key_column,value_column,map_start optional);
merge_equal(start,end,key_column,column); split_first_letter(start,end,source_column,destination_column);
move_from_next_row(start,end,key_column,key,empty_column,columns).
insert_rows(start,count), remove_rows(start,count), insert_columns(start,count), remove_columns(start,count)
are physical structural edits: cells, merged rectangles and formula references translate automatically.
clear_range(range,mode:"contents|formats|all") accepts one or more A1 rectangles, e.g.
"A1:B9,D1" or "'Q1 Data'!C2:E6".
sort_range(range,keys:[{"column":2,"order":"ascending|descending"}],has_header) sorts whole rows;
key columns are worksheet column numbers. Merged rectangles cannot be sorted in place.
conditional_format(range,rule:"cell|formula|color_scale|data_bar",operator,value,second_value,formula,
fill,font_color,colors,bar_color) adds native conditional formatting; formula rules begin "=",
cell text values are quoted automatically, colors are six-digit RGB hex.
add_chart(chart:"bar|line|pie",data,categories,title,anchor,series_in_rows,width,height) inserts a native chart.
pivot_table(source,rows:[2],values:[{"column":3,"summary":"sum|count|average|min|max"}],
destination_sheet,destination,include_totals,has_header) writes computed grouped summary values;
it is not a native Excel PivotTable object and creates no pivot cache.
format_range(range,bold,italic,underline,strikethrough,font_size,font_name,font_color,fill,
number_format,horizontal,vertical,wrap_text,border) formats one or more explicit A1 areas.
merge_cells(range) and unmerge_cells(range) accept exactly one A1 rectangle.
data_validation(range,validation:"list|whole|decimal|date|time|text_length",operator,formula1,
formula2,allow_blank) adds native validation; list sources are quoted text or a range reference.
freeze_panes(cell) freezes rows above and columns left of the cell.
create_sheet(name,index), rename_sheet(new_name), copy_sheet(new_name), move_sheet(index),
delete_sheet edit workbook structure and always retain at least one sheet.
transpose_range(range,target,target_sheet) copies values transposed.
Conditions: [{"column":number,"operator":"equals|contains|contains_any|blank|integer|in","value":literal or list}].
No Python/VBA. Do not change unrelated cells. For formula questions write formulas rather than copying
example answers. Source cells are actual workbook observations, not reference outputs.'''
