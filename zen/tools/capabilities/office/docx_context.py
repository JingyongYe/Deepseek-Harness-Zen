"""Revision-bound document roles and logical OOXML object identities.

A title is selected when a document session opens. Removing it does not promote
the next body paragraph to a title. No benchmark/task knowledge is involved.
"""
from copy import deepcopy
from dataclasses import dataclass
import hashlib
from pathlib import Path
import uuid

from docx import Document
from docx.oxml.ns import qn
from .documents import DocumentError, RevisionConflict


def logical_containers(body, predicate):
    result=[]
    for element in body.xpath(predicate):
        alternate=next((node for node in element.iterancestors()
                        if node.tag=='{http://schemas.openxmlformats.org/markup-compatibility/2006}AlternateContent'),None)
        container=alternate if alternate is not None else element
        if container not in result:result.append(container)
    return result


def logical_textboxes(body):
    return logical_containers(body,'.//w:pict[.//w:txbxContent]|.//w:drawing[.//w:txbxContent]')


def logical_images(body):
    return logical_containers(body,'.//w:drawing[not(.//w:txbxContent)]|.//w:pict[not(.//w:txbxContent)]')


def page_field(element):
    """True when a header or footer root contains a real PAGE field."""
    def mentions(value):
        return 'PAGE' in (value or '').upper().split()
    for node in element.iter(qn('w:fldSimple')):
        if mentions(node.get(qn('w:instr'))):return True
    return any(mentions(node.text) for node in element.iter(qn('w:instrText')))


def header_footer_state(document):
    """Describe each document section's header and footer without touching disk.

    A section without an explicit definition inherits the prior section's part,
    so ``defined`` is reported separately from ``linked_to_previous``.
    """
    result=[]
    for index,section in enumerate(document.sections):
        item={'section':index}
        for kind in ('header','footer'):
            container=getattr(section,kind)
            if container.is_linked_to_previous:
                item[kind]={'defined':False,'linked_to_previous':True,
                            'text':'','page_number':False}
            else:
                item[kind]={'defined':True,'linked_to_previous':False,
                            'text':'\n'.join(p.text for p in container.paragraphs).strip(),
                            'page_number':page_field(container._element)}
        result.append(item)
    return result


def page_sections(document):
    """Describe the page orientation of every zero-based document section."""
    result=[]
    for index,section in enumerate(document.sections):
        width,height=section.page_width,section.page_height
        landscape=width is not None and height is not None and width>height
        result.append({'section':index,'orientation':'landscape' if landscape else 'portrait'})
    return result


def paragraph_style_names(document):
    """List selectable paragraph styles actually defined in the document."""
    from docx.enum.style import WD_STYLE_TYPE
    return [style.name for style in document.styles if style.type==WD_STYLE_TYPE.PARAGRAPH]


@dataclass
class DocxContext:
    filename: str
    revision: str
    title_id: str | None
    initial_title_index: int | None
    title_present: bool

    @classmethod
    def open(cls,filename,*,title_paragraph=None):
        """Open a session; an explicit zero-based raw paragraph may select title.

        The default uses the first nonempty body paragraph, matching the Office
        component's documented initial-title convention. The selected identity
        is retained even if its text/style/position subsequently changes.
        """
        path=Path(filename).absolute();document=Document(path)
        from .programs import _content
        paragraphs=document.paragraphs
        if title_paragraph is None:
            title_paragraph=next((i for i,p in enumerate(paragraphs)if _content(p._p).strip()),None)
        elif type(title_paragraph)is not int or not 0<=title_paragraph<len(paragraphs):
            raise DocumentError('Title paragraph index is outside the document')
        title=paragraphs[title_paragraph]._p if title_paragraph is not None else None
        return cls(str(path),hashlib.sha256(path.read_bytes()).hexdigest(),
                   title.get(qn('w14:paraId')) if title is not None else None,
                   title_paragraph,title is not None)

    def check(self,filename,expected_revision):
        if str(Path(filename).absolute())!=self.filename or expected_revision!=self.revision:
            raise RevisionConflict('Document session revision changed')

    def resolve_title(self,document):
        if not self.title_present:return None
        if self.title_id is not None:
            found=[p._p for p in document.paragraphs if p._p.get(qn('w14:paraId'))==self.title_id]
            if len(found)!=1:raise DocumentError('Session title identity is missing or ambiguous')
            return found[0]
        if self.initial_title_index is None or self.initial_title_index>=len(document.paragraphs):
            raise DocumentError('Session title position is no longer valid')
        return document.paragraphs[self.initial_title_index]._p

    def prepare(self,document):
        """Attach a native paragraph identity inside the pending atomic edit."""
        title=self.resolve_title(document)
        if title is not None and self.title_id is None:
            existing={p._p.get(qn('w14:paraId')) for p in document.paragraphs}
            identity=uuid.uuid4().hex[:8].upper()
            while identity in existing:identity=uuid.uuid4().hex[:8].upper()
            title.set(qn('w14:paraId'),identity);self.title_id=identity

    def fork(self):return deepcopy(self)

    def accept(self,pending,revision):
        self.title_id=pending.title_id;self.title_present=pending.title_present
        self.initial_title_index=pending.initial_title_index;self.revision=revision
