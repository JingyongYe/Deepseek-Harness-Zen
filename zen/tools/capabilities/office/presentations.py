"""Slide deletion by presentation order; unmodified parts stay byte-identical."""
import io
import zipfile
from lxml import etree as E

from .documents import DocumentError
from .file_edit import commit_file


def delete_slides(filename, *, indices, expected_revision):
    if not isinstance(indices,(list,tuple)) or not indices or any(type(i) is not int or i<1 for i in indices):
        raise DocumentError('Positive one-based slide indices required')
    if len(indices)!=len(set(indices)):raise DocumentError('Duplicate slide indices')

    def writer(raw,output):
        with zipfile.ZipFile(io.BytesIO(raw)) as archive:
            entries=archive.infolist()
            if len(entries)>4096 or sum(x.file_size for x in entries)>128*1024*1024:
                raise DocumentError('Oversized presentation package')
            name='ppt/presentation.xml'
            root=E.fromstring(archive.read(name),E.XMLParser(resolve_entities=False,no_network=True,load_dtd=False))
            if root.getroottree().docinfo.doctype:raise DocumentError('DTD forbidden')
            slides=root.findall('{http://schemas.openxmlformats.org/presentationml/2006/main}sldIdLst/*')
            if max(indices)>len(slides) or len(indices)>=len(slides):raise DocumentError('Invalid selection or empty presentation')
            for i in sorted(indices,reverse=True):slides[i-1].getparent().remove(slides[i-1])
            changed=E.tostring(root,xml_declaration=True,encoding='UTF-8',standalone=True)
            with zipfile.ZipFile(output,'w') as result:
                result.comment=archive.comment
                for entry in entries:result.writestr(entry,changed if entry.filename==name else archive.read(entry.filename))
        return {'operation':'delete_slides','slides_before':len(slides),'slides_after':len(slides)-len(indices)}
    return commit_file(filename,expected_revision,'.pptx',writer)
