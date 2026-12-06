"""Shared typed contract for model-controlled, closed-file Office components.

This module describes executor capabilities and observes actual caller files. It
never chooses an operation, interprets a benchmark ID, or reads an evaluator.
All indices refer to the current revision. Models must re-observe after edits.
"""
from collections import OrderedDict
from copy import deepcopy
import hashlib
import json
import math
import os
from pathlib import Path
import re
import threading

from .documents import DocumentError
from .programs import revision

_XLSX_CACHE_LOCK = threading.Lock()
_XLSX_FULL_CACHE: OrderedDict[tuple[int, int, int, int], tuple[str, dict, list, dict]] = OrderedDict()
_XLSX_SHEET_CACHE: OrderedDict[tuple[int, int, int, int, str], tuple[str, dict, list]] = OrderedDict()


def _s(description="", **kw): return {"type":"string", "description":description, **kw}
def _i(description="", minimum=0, **kw): return {"type":"integer", "minimum":minimum,"description":description, **kw}
def _b(default=False): return {"type":"boolean","default":default}
def _array(items, **kw): return {"type":"array","items":items,"maxItems":256, **kw}
def _object(properties, required=(), **kw):
    return {"type":"object","properties":properties,"required":list(required),"additionalProperties":False, **kw}
SCALAR={"type":["string","number","boolean","null"]}
NUMBER={"type":"number"}
SLIDE={"oneOf":[_i("One-based current slide number",1),_s("Exact unique text on a slide or last")]}
DEST={"oneOf":[_i("One-based main-text paragraph excluding title and headings",1),_s("end, title, section:EXACT HEADING, section_end:EXACT HEADING, or unique paragraph prefix")]}
SHAPE_SELECT={"shape":_i("Zero-based shape index"),"kind":_s(enum=["pictures","tables","title"]),"contains":_s("Text substring")}
COND=_object({"column":_i("One-based column",1),"operator":_s(enum=["equals","contains","contains_any","blank","integer","in"],default="equals"),"value":{"oneOf":[SCALAR,_array(SCALAR)]}},["column"])
CELL=_s("Explicit A1 address",pattern=r"^[A-Z]{1,3}[1-9][0-9]{0,6}$")
RANGE=_s("Bounded explicit A1:B9 rectangle",pattern=r"^[A-Z]{1,3}[1-9][0-9]{0,6}:[A-Z]{1,3}[1-9][0-9]{0,6}$")
AREA=_s("One or more explicit A1 rectangles, comma separated, optionally sheet-qualified (for example A1:B9,D1 or 'Q1 Data'!A1:B9)",pattern=r"^(?:(?:'(?:[^']|'')+'|[A-Za-z_][A-Za-z0-9_.]*)!)?\$?[A-Z]{1,3}\$?[1-9][0-9]{0,6}(?::\$?[A-Z]{1,3}\$?[1-9][0-9]{0,6})?(?:,(?:(?:'(?:[^']|'')+'|[A-Za-z_][A-Za-z0-9_.]*)!)?\$?[A-Z]{1,3}\$?[1-9][0-9]{0,6}(?::\$?[A-Z]{1,3}\$?[1-9][0-9]{0,6})?)*$")
COLOR=_s("Six-digit RGB hex",pattern=r"^[0-9A-Fa-f]{6}$")


def action_schemas(suffix):
    """Return independent JSON Schemas for every existing executor operation."""
    suffix=str(suffix).lower().lstrip('.')
    result={}
    def add(op,description,properties=None,required=(),**constraints):
        result[op]=_object({"op":{"type":"string","const":op},**(properties or {})},["op",*required],description=description,**constraints)
    if suffix=='docx':
        from .docx_choices import docx_action_schemas
        result=docx_action_schemas()
    elif suffix=='pptx':
        def ppt(op,description,props=None,required=(),selection=False):
            props={'slide':SLIDE,**(props or {}),**(SHAPE_SELECT if selection else {})}
            constraints={'anyOf':[{'required':[f]} for f in SHAPE_SELECT]} if selection else {}
            add(op,description,props,['slide',*required],**constraints)
        ppt('set_title','Set the native or inferred title; optional shape override',{'text':_s(),'shape':_i('Zero-based explicit shape')},['text'])
        ppt('copy_title','Copy a title to an existing heading placeholder',{'source':SLIDE,'heading':_i('One-based heading label',1,default=1)},['source'])
        add('delete_slides','Delete selected slides, retaining at least one',{'slides':_array(SLIDE,minItems=1)},['slides'])
        add('swap_slides','Swap two one-based slide numbers',{'slides':_array(_i(minimum=1),minItems=2,maxItems=2)},['slides'])
        add('reverse_slides','Reverse inclusive slide number interval',{'start':_i(minimum=1),'end':_i(minimum=1)},['start','end'])
        add('move_slide','Move a numbered slide to a position or end',{'slide':_i(minimum=1),'destination':{'oneOf':[_i(minimum=1),{'const':'end','type':'string'}]}},['slide','destination'])
        add('add_slide','Add a blank slide after a numbered slide or end',{'after':{'oneOf':[_i(minimum=0),{'type':'string','const':'end'}]}},['after'])
        ppt('delete_shapes','Delete an explicit shape selection; kind=pictures removes every picture on the slide, so pass shape for a subset',selection=True)
        ppt('clear_text','Clear all text shapes on one slide')
        ppt('replace_text','Replace literal text on one slide',{'old':_s(),'text':_s()},['old','text'])
        for op in ['move_shapes','copy_shapes']:ppt(op,op.replace('_',' '),{'destination':SLIDE,'upper_left':_b()},['destination'],True)
        ppt('insert_image','Insert an explicitly supplied image',{'asset':_s('Supplied asset key'),'left':{'type':'number','default':1},'top':{'type':'number','default':1},'width':{'type':'number','exclusiveMinimum':0,'default':4}},['asset'])
        ppt('insert_text','Add a text box',{'text':_s()},['text'])
        ppt('insert_table','Insert source workbook values or blank rows/columns',{'asset':_s('Supplied workbook key'),'rows':_i(minimum=1,maximum=1000),'columns':_i(minimum=1,maximum=100)},[])
        result['insert_table']['anyOf']=[{'required':['asset']},{'required':['rows','columns']}]
        ppt('delete_table_row','Delete matching or numbered rows from a slide table',{'table':_i('Zero-based table among table shapes',default=0),'contains':_s(),'row':_i('Zero-based row')})
        result['delete_table_row']['anyOf']=[{'required':['contains']},{'required':['row']}]
        ppt('append_table_row','Append values to a slide table',{'table':_i('Zero-based table among table shapes',default=0),'values':_array(SCALAR,minItems=1)},['values'])
        ppt('set_table_cell','Set a zero-based table cell',{'table':_i(default=0),'row':_i(),'column':_i(),'text':_s()},['row','column','text'])
        ppt('set_shape_text','Set text on an explicit shape selection',{'text':_s()},['text'],True)
        ppt('chart_values','Replace first chart series prefix values',{'values':_array(NUMBER,minItems=1),'series':_i(default=0)},['values'])
        def shape_op(op,description,properties,required=(),geometry=()):
            branches=[]
            for selector in SHAPE_SELECT:
                branch={'required':[selector]}
                if geometry:branch['anyOf']=[{'required':[name]} for name in geometry]
                branches.append(branch)
            add(op,description,{'slide':SLIDE,**properties,**SHAPE_SELECT},['slide',*required],
                anyOf=branches)
        inches={'type':'number','minimum':-100,'maximum':100}
        shape_op('set_shape_geometry','Set shape position and size in inches, with optional rotation',
                 {'left':inches,'top':inches,
                  'width':{'type':'number','exclusiveMinimum':0,'maximum':100},
                  'height':{'type':'number','exclusiveMinimum':0,'maximum':100},
                  'rotation':{'type':'number','minimum':-360,'maximum':360}},
                 geometry=('left','top','width','height','rotation'))
        shape_op('set_text_format','Set font properties or paragraph alignment of a shape text',
                 {'font_size':{'type':'number','exclusiveMinimum':0,'maximum':400},
                  'bold':{'type':'boolean'},'italic':{'type':'boolean'},
                  'underline':{'type':'boolean'},
                  'color':{'type':'string','pattern':r'^[0-9A-Fa-f]{6}$'},
                  'font':{'type':'string','minLength':1,'maxLength':128},
                  'alignment':{'type':'string','enum':['left','center','right','justify']}},
                 geometry=('font_size','bold','italic','underline','color','font','alignment'))
        shape_op('set_shape_fill','Fill selected shapes with a solid RGB color',
                 {'color':{'type':'string','pattern':r'^[0-9A-Fa-f]{6}$'}},
                 required=('color',),geometry=('color',))
        add('set_notes','Set the speaker notes text of one slide',
            {'slide':SLIDE,'text':_s('Notes text; an empty string clears the notes')},['slide','text'])
    elif suffix=='xlsx':
        base={'sheet':_s('Exact sheet name; defaults to active')}
        def x(op,description,props=None,required=(),**constraints):add(op,description,{**base,**(props or {})},required,**constraints)
        rows={'start':_i('Inclusive one-based first row',1),'end':_i('Inclusive one-based last row',1)}
        conditions={'conditions':_array(COND)}
        x('set_cells','Write literal values or checked formulas by cell address',{'cells':{'type':'object','propertyNames':CELL,'additionalProperties':SCALAR}},['cells'])
        x('fill_formula','Translate a checked Excel formula across a rectangle',{'range':RANGE,'formula':_s('Excel formula beginning ='),'origin':CELL},['range','formula'])
        x('strip_spaces','Remove all whitespace from text cells in one or more explicit A1 areas',{'range':AREA},['range'])
        x('conditional_update','Set selected columns in matching rows',{**rows,**conditions,'set':{'type':'object','propertyNames':_s(pattern=r'^[1-9][0-9]*$'),'additionalProperties':SCALAR}},['start','end','conditions','set'])
        for op in ['delete_rows','filter_rows','move_rows']:
            props={**rows,**conditions}
            if op!='delete_rows':props.update(destination_sheet=_s('Exact existing destination sheet; default current'),destination_row=_i('One-based insertion row; default after existing rows',1))
            x(op,op.replace('_',' '),props,['start','end','conditions'])
        x('replace_from_map','Replace values using another sheet lookup',{**rows,'columns':_array(_i(minimum=1),minItems=1),'map_sheet':_s(),'key_column':_i(minimum=1),'value_column':_i(minimum=1),'map_start':_i(minimum=1,default=1)},['start','end','columns','map_sheet','key_column','value_column'])
        x('merge_equal','Merge contiguous equal-key rows in one column',{**rows,'key_column':_i(minimum=1),'column':_i(minimum=1)},['start','end','key_column','column'])
        x('split_first_letter','Split at first Latin letter',{**rows,'source_column':_i(minimum=1),'destination_column':_i(minimum=1)},['start','end','source_column','destination_column'])
        x('move_from_next_row','Move columns from next row when key matches and target empty',{**rows,'key_column':_i(minimum=1),'key':SCALAR,'key_operator':_s(enum=['equals','contains','contains_any','blank','integer','in'],default='equals'),'empty_column':_i(minimum=1),'columns':_array(_i(minimum=1),minItems=1)},['start','end','key_column','key','empty_column','columns'])
        x('round_range','Round real numeric cells to a multiple with explicit tie policy',{'source_range':RANGE,'target_range':RANGE,'step':{'type':'number','exclusiveMinimum':0},'ties':_s(enum=['toward_zero','away_from_zero'],default='toward_zero'),'formulas':_b()},['source_range','target_range','step'])
        x('clear_range','Clear contents or formats of one or more explicit A1 areas',{'range':AREA,'mode':_s(enum=['contents','formats','all'],default='contents')},['range'])
        structure={'start':_i('One-based first row or column',1),'count':{'type':'integer','minimum':1,'maximum':5000,'default':1}}
        x('insert_rows','Insert blank rows before a row, shifting cells and translating formulas',dict(structure),['start'])
        x('remove_rows','Delete a physical row interval, shifting cells and translating formulas',dict(structure),['start'])
        x('insert_columns','Insert blank columns before a column, shifting cells and translating formulas',dict(structure),['start'])
        x('remove_columns','Delete a physical column interval, shifting cells and translating formulas',dict(structure),['start'])
        x('sort_range','Sort a rectangle by one or more worksheet key columns',{'range':RANGE,'keys':_array(_object({'column':_i('One-based worksheet column',1),'order':_s(enum=['ascending','descending'],default='ascending')},['column']),minItems=1,maxItems=8),'has_header':_b(True)},['range','keys'])
        x('conditional_format','Add a native conditional formatting rule to a rectangle',{
            'range':RANGE,'rule':_s(enum=['cell','formula','color_scale','data_bar']),
            'operator':_s(enum=['equal','not_equal','greater','greater_or_equal','less','less_or_equal','between','not_between'],default='equal'),
            'value':SCALAR,'second_value':SCALAR,'formula':_s('Excel comparison formula beginning ='),
            'fill':COLOR,'font_color':COLOR,'colors':_array(COLOR,minItems=2,maxItems=3),'bar_color':COLOR},['range','rule'])
        x('add_chart','Insert a native bar, line or pie chart from a rectangle',{
            'chart':_s(enum=['bar','line','pie']),'data':RANGE,'categories':RANGE,'title':_s(),
            'anchor':CELL,'series_in_rows':_b(False),
            'width':{'type':'number','exclusiveMinimum':0,'maximum':100},
            'height':{'type':'number','exclusiveMinimum':0,'maximum':100}},['chart','data'])
        x('pivot_table','Write a computed grouped summary (values, not a native PivotTable object)',{
            'source':RANGE,'rows':_array(_i('One-based worksheet column',1),minItems=1,maxItems=8),
            'values':_array(_object({'column':_i('One-based worksheet column',1),'summary':_s(enum=['sum','count','average','min','max'],default='sum')},['column']),minItems=1,maxItems=8),
            'destination_sheet':_s('Exact existing or new sheet name; default a new Pivot sheet'),
            'destination':CELL,'include_totals':_b(True),'has_header':_b(True)},['source','rows','values'])
        format_properties=('bold','italic','underline','strikethrough','font_size','font_name','font_color','fill','number_format','horizontal','vertical','wrap_text','border')
        x('format_range','Apply cell formatting to one or more explicit A1 areas',{
            'range':AREA,
            'bold':_b(),'italic':_b(),'underline':_b(),'strikethrough':_b(),
            'font_size':{'type':'number','exclusiveMinimum':0,'maximum':400},
            'font_name':_s('Exact font family name',minLength=1,maxLength=128),
            'font_color':COLOR,'fill':COLOR,
            'number_format':_s('Excel number format code',minLength=1,maxLength=64),
            'horizontal':_s(enum=['left','center','right','justify']),
            'vertical':_s(enum=['top','center','bottom']),
            'wrap_text':_b(),
            'border':_s(enum=['thin','medium','thick','double','dashed','dotted','none'])},
            ['range'],anyOf=[{'required':[name]} for name in format_properties])
        x('merge_cells','Merge one explicit A1 rectangle',{'range':RANGE},['range'])
        x('unmerge_cells','Unmerge one explicit A1 rectangle',{'range':RANGE},['range'])
        x('data_validation','Attach a native data validation rule to one rectangle',{
            'range':RANGE,
            'validation':_s(enum=['list','whole','decimal','date','time','text_length']),
            'operator':_s(enum=['between','not_between','equal','not_equal','greater','greater_or_equal','less','less_or_equal']),
            'formula1':_s('List source or first bound',minLength=1,maxLength=1024),
            'formula2':_s('Second bound for between rules',minLength=1,maxLength=1024),
            'allow_blank':_b(True)},['range','validation','formula1'])
        x('freeze_panes','Freeze rows above and columns left of a cell',{'cell':CELL},['cell'])
        x('create_sheet','Create a worksheet at an optional zero-based position',{'name':_s(minLength=1,maxLength=31),'index':_i('Zero-based sheet position',0)},['name'])
        x('rename_sheet','Rename a worksheet',{'new_name':_s(minLength=1,maxLength=31)},['new_name'])
        x('copy_sheet','Duplicate a worksheet inside the workbook',{'new_name':_s(minLength=1,maxLength=31)})
        x('move_sheet','Move a worksheet to a zero-based position',{'index':_i('Zero-based sheet position',0)},['index'])
        x('delete_sheet','Delete a worksheet, retaining at least one')
        x('transpose_range','Copy the values of a rectangle transposed',{'range':RANGE,'target':CELL,'target_sheet':_s('Exact destination sheet; default current')},['range','target'])
    else:raise DocumentError('Unsupported Office format')
    return deepcopy(result)


operation_schemas=action_schemas


def compact_action_schemas(suffix: str) -> dict[str, dict]:
    """Return concise (<2 KB) command signatures for fast 1-turn schema introspection."""
    full = action_schemas(suffix)
    compact: dict[str, dict] = {}
    for op_name, spec in full.items():
        props = [k for k in (spec.get("properties") or {}).keys() if k != "op"]
        reqs = [k for k in (spec.get("required") or []) if k != "op"]
        compact[op_name] = {
            "required": reqs,
            "optional": [k for k in props if k not in reqs],
            "desc": str(spec.get("description") or "")[:96],
        }
    return compact


def _validate(value,schema,where):
    if 'not' in schema:
        try:_validate(value,schema['not'],where)
        except DocumentError:pass
        else:raise DocumentError(where+': forbidden field combination')
    if 'const' in schema and value!=schema['const']:raise DocumentError(where+': wrong constant')
    if 'enum' in schema and value not in schema['enum']:raise DocumentError(where+': unknown enum value')
    for combinator in ('oneOf','anyOf'):
        if combinator in schema:
            matches=0
            for option in schema[combinator]:
                try:_validate(value,option,where);matches+=1
                except DocumentError:pass
            if matches==0 or (combinator=='oneOf' and matches!=1):raise DocumentError(where+': invalid alternatives')
    types=schema.get('type');types=[types] if isinstance(types,str) else types
    if types:
        valid={'null':value is None,'boolean':type(value)is bool,'integer':type(value)is int,'number':type(value)in(int,float) and math.isfinite(value),'string':isinstance(value,str),'array':isinstance(value,list),'object':isinstance(value,dict)}
        if not any(valid.get(t,False) for t in types):raise DocumentError(where+': invalid type')
    if isinstance(value,dict):
        if any(k not in value for k in schema.get('required',[])):raise DocumentError(where+': missing required field')
        props=schema.get('properties',{});additional=schema.get('additionalProperties',True)
        for key,item in value.items():
            if not isinstance(key,str):raise DocumentError(where+': string keys required')
            if 'propertyNames' in schema:_validate(key,schema['propertyNames'],where+'.key')
            if key in props:_validate(item,props[key],where+'.'+key)
            elif additional is False:raise DocumentError(where+': unknown field '+key)
            elif isinstance(additional,dict):_validate(item,additional,where+'.'+key)
    if isinstance(value,list):
        if len(value)<schema.get('minItems',0) or len(value)>schema.get('maxItems',10000):raise DocumentError(where+': invalid array length')
        for i,item in enumerate(value):
            positional=schema.get('prefixItems',[])
            child=positional[i] if i<len(positional) else schema.get('items',{})
            _validate(item,child,where+'['+str(i)+']')
    if isinstance(value,str):
        if len(value)<schema.get('minLength',0) or len(value)>schema.get('maxLength',32768):raise DocumentError(where+': invalid string length')
        if 'pattern' in schema and not re.search(schema['pattern'],value):raise DocumentError(where+': invalid string pattern')
    if type(value)in(int,float):
        if value<schema.get('minimum',-math.inf) or value>schema.get('maximum',math.inf) or value<=schema.get('exclusiveMinimum',-math.inf):raise DocumentError(where+': number out of bounds')


def validate_command(suffix,command):
    if not isinstance(command,dict):raise DocumentError('Command must be an object')
    schema=action_schemas(suffix).get(command.get('op'))
    if schema is None:raise DocumentError('Unknown operation for this Office format')
    _validate(command,schema,'command')
    for condition in command.get('conditions',[]):
        operator=condition.get('operator','equals')
        if operator in {'contains_any','in'} and not isinstance(condition.get('value'),list):
            raise DocumentError('Collection predicate requires array value')
        if operator not in {'blank','integer'} and 'value' not in condition:
            raise DocumentError('Predicate requires explicit value')
    if 'start' in command and 'end' in command and command['end']<command['start']:
        raise DocumentError('Inclusive interval end precedes start')
    return deepcopy(command)


def _plain(value):
    if value is None or type(value) in (str,int,float,bool):return value
    return str(value)


def _objects(filename, *, context=None, search_terms=()):
    """Read executor-aligned references. Private helper; return no gold/state plans."""
    path=Path(filename);fmt=path.suffix.lower().lstrip('.')
    objects=[];structure={};details={}
    def add(ref,kind,label,content,**metadata):
        objects.append({'ref':ref,'kind':kind,'label':str(label)[:100],**metadata})
        details[ref]=content
    if fmt=='docx':
        from docx import Document
        from docx.oxml.ns import qn
        from .programs import _heading,_content
        from .edits import xml, text as xml_text, comments_anchors
        from .docx_context import logical_textboxes,logical_images
        import zipfile
        doc=Document(path);body=list(doc._element.body)
        if context is not None:
            context.check(path, revision(path));title=context.resolve_title(doc)
        else:
            title=next((n for n in body if n.tag==qn('w:p') and _content(n).strip()),None)
        # The style catalogue is added first so it stays on the first page of the
        # root object index even for long documents.
        from .docx_context import paragraph_style_names
        paragraph_styles=paragraph_style_names(doc)
        if paragraph_styles:
            add('styles','styles','paragraph styles',{'styles':paragraph_styles},
                names=paragraph_styles,count=len(paragraph_styles))
        main=[];heading=None;section_counts={};outline=[];sections=[];node_metadata={}
        body_positions={node:i for i,node in enumerate(body)}
        body_paragraphs=[p for p in doc.paragraphs]
        paragraph_body_indices=[body_positions[p._p] for p in body_paragraphs]
        def raw_text(node):
            return ''.join(n.text or '' for n in node.iter(qn('w:t')))
        def prefix_target(value):
            matches=[p for p in body_paragraphs if p.text.startswith(value.rstrip('.'))]
            return body_positions[matches[0]._p] if value and len(matches)==1 else None
        literal_matches={str(term):[] for term in search_terms if isinstance(term,str) and term}
        for raw,p in enumerate(doc.paragraphs,1):
            text=_content(p._p)
            if not text.strip():continue
            isheading=_heading(doc,p._p)
            if isheading:heading=text.strip();section_counts[heading]=0
            metadata={'raw_paragraph':raw,'style':p.style.name,'heading':isheading,
                      'body_index':body_positions[p._p]}
            if p._p is title:ref='title'
            elif not isheading:
                main.append(p);ref='paragraph:'+str(len(main));metadata['paragraph']=len(main)
                if heading:
                    section_counts[heading]+=1;metadata.update(section=heading,section_paragraph=section_counts[heading])
            else:ref='heading:'+str(raw)
            sentences=[m.group() for m in re.finditer(r'\S.*?(?:[.!?](?=\s|$)|$)',text)]
            add(ref,'paragraph',text,{'text':text,'sentences':sentences,**metadata},**metadata)
            node_metadata[p._p]={'ref':ref,'text':text,**metadata}
            if isheading and p._p is not title:
                start=body_positions[p._p]
                stop=next((i for i in range(start+1,len(body))
                           if body[i].tag==qn('w:sectPr') or _heading(doc,body[i])),len(body))
                unique=sum(n.tag==qn('w:p') and _content(n).strip()==text.strip() for n in body)==1
                sections.append({'ref':ref,'text':text.strip(),'body_range':[start,stop],
                                 'unique':unique})
            if 'paragraph' in metadata:
                outline.append({'ref':ref,'paragraph':metadata['paragraph'],'text':text[:140],
                    'text_length':len(text),'sentence_count':len(sentences),
                    'body_index':body_positions[p._p],
                    'prefix_unique':prefix_target(text[:140])==body_positions[p._p],
                    **({k:metadata[k] for k in ('section','section_paragraph')} if heading else {})})
            for term in literal_matches:
                if term in text:literal_matches[term].append(ref)
        def anchor(node):
            containing=next((n for n in node.iterancestors() if n in node_metadata),None)
            if containing is not None:
                meta=node_metadata[containing]
                return {'anchor_ref':meta['ref'],'anchor':meta['text'][:160]}
            top=node
            while top.getparent() is not None and top.getparent() is not doc._element.body:
                top=top.getparent()
            previous=top.getprevious()
            while previous is not None:
                if previous in node_metadata:
                    meta=node_metadata[previous]
                    return {'anchor_ref':meta['ref'],'anchor':meta['text'][:160],'position':'after'}
                previous=previous.getprevious()
            return {'anchor_ref':None,'anchor':'document start'}
        tables=[]
        for i,table in enumerate(doc.tables):
            values=[[c.text for c in r.cells] for r in table.rows]
            meta={'table':i,'rows':len(values),'columns':len(values[0]) if values else 0,
                  'body_index':body_positions[table._tbl],**anchor(table._tbl)}
            tables.append(meta)
            add('table:'+str(i),'table',str(len(values))+' rows',{'table':i,'rows':values},**meta)
            for term in literal_matches:
                if any(term in cell for row in values for cell in row):literal_matches[term].append('table:'+str(i))
        notes={};note_anchors={}
        for kind in ('footnote','endnote'):
            for node in doc._element.body.iter(qn('w:'+kind+'Reference')):
                # The note-removal executor matches the complete top-level
                # paragraph text, including nested runs, not an excerpt.
                paragraph=next((p for p in body_paragraphs if node in p._p.iter()),None)
                note_anchors[kind+':'+str(node.get(qn('w:id')))]=(
                    {**anchor(node),'anchor':raw_text(paragraph._p)} if paragraph is not None
                    else {'anchor':'','anchor_unavailable':True})
        comment_anchor=comments_anchors(xml(doc._element.xml.encode()))
        with zipfile.ZipFile(path) as archive:
            for key in ('footnotes','endnotes','comments'):
                entries=[];name='word/'+key+'.xml';singular=key[:-1]
                if name in archive.namelist():
                    for node in xml(archive.read(name)):
                        if node.get(qn('w:type')) is not None:continue
                        identity=node.get(qn('w:id'));ref=singular+':'+str(identity)
                        meta=({'anchor':comment_anchor.get(identity,'')} if key=='comments'
                              else note_anchors.get(ref,{'anchor':''}))
                        texts=list(node.iter(qn('w:t')))
                        item={'ref':ref,'id':identity,'text':xml_text(node),
                              'text_runs':bool(texts),
                              'nonempty_text_runs':any((n.text or '').strip() for n in texts),**meta}
                        entries.append(item);add(ref,singular,item['text'],item)
                notes[key]=entries
                # Keep aggregate references as a convenient paginated entry.
                if entries:add(key,key,key,{'value':entries})
        boxes=[]
        for i,box in enumerate(logical_textboxes(doc._element.body)):
            contents=list(box.iter(qn('w:txbxContent')))
            text=xml_text(contents[0]) if contents else ''
            item={'ref':'textbox:'+str(i),'textbox':i,'text':text,**anchor(box)}
            boxes.append(item);add(item['ref'],'textbox',text,item)
        if boxes:add('textboxes','textboxes','textboxes',{'value':[b['text'] for b in boxes]})
        images=[]
        for i,node in enumerate(logical_images(doc._element.body)):
            top=node
            while top.getparent() is not None and top.getparent() is not doc._element.body:
                top=top.getparent()
            item={'ref':'image:'+str(i),'image':i,'body_index':body_positions.get(top),**anchor(node)}
            images.append(item);add(item['ref'],'image',item['anchor'],item)
        breaks=[]
        for i,node in enumerate(doc._element.body.xpath('.//w:br[@w:type="page"]|.//w:pageBreakBefore')):
            item={'ref':'page_break:'+str(i),'page_break':i,**anchor(node)}
            breaks.append(item);add(item['ref'],'page_break',item['anchor'],item)
        from .docx_context import header_footer_state, page_sections
        document_sections=header_footer_state(doc)
        page_layout=page_sections(doc)
        add('page_sections','page_sections','page orientations',{'value':page_layout},
            sections=len(page_layout))
        # Only explicit definitions are described in the structure budget; the
        # section count still enumerates every header/footer insertion target.
        sections_meta=[]
        for item in document_sections:
            entry={'section':item['section']}
            for kind in ('header','footer'):
                state=item[kind]
                if state['defined']:
                    entry[kind]={'text':state['text']}
                    if state['page_number']:entry[kind]['page']=True
                ref=kind+':'+str(item['section'])
                add(ref,kind,state['text'] or kind+' of section '+str(item['section']),
                    {'section':item['section'],**state},section=item['section'])
            if len(entry)>1:sections_meta.append(entry)
        # Selector domains are complete. Descriptive paragraph/textbox excerpts
        # remain marked by their lengths; exact-match selectors are never cut.
        matches=[]
        def commentable(term):
            for paragraph in body_paragraphs:
                if term not in paragraph.text:continue
                begin=paragraph.text.index(term)
                selected=''.join(run.text for run in paragraph.runs)[begin:begin+len(term)]
                # Mirror the executor's first matched range. Hyperlink-only
                # text has no selectable normal runs; a shifted range is not
                # the requested literal even if it appears elsewhere.
                if selected:return selected==term
            return False
        for term,refs in literal_matches.items():
            xml_match=any(term in raw_text(n) for n in doc._element.body.iter(qn('w:p')))
            body_match=commentable(term)
            section_matches=[s['text'] for s in sections if s['unique'] and any(
                n.tag==qn('w:p') and term in raw_text(n) for n in body[s['body_range'][0]:s['body_range'][1]])]
            if xml_match or refs:
                matches.append({'text':term,'refs':refs,'xml_paragraphs':xml_match,
                                'body_runs':body_match,'sections':section_matches})
        prefixes=[]
        main_positions={p['body_index'] for p in outline}
        for term in search_terms:
            if not isinstance(term,str):continue
            value=term.rstrip('. …');target=prefix_target(value)
            if target in main_positions:prefixes.append({'text':value,'body_index':target})
        document={'domains_complete':True,
                  'title':({'ref':'title','text':_content(title)[:160],
                            'body_index':body_positions[title]} if title is not None else None),
                  'paragraphs':outline,'sections':sections,'tables':tables,
                  **notes,'textboxes':[{**b,'text':b['text'][:300],'text_length':len(b['text'])} for b in boxes],
                  'images':images,'page_breaks':breaks,
                  'sections_count':len(document_sections),'document_sections':sections_meta,
                  'paragraph_body_indices':paragraph_body_indices,
                  'literal_prefixes':prefixes,'literal_matches':matches}
        structure={'main_paragraphs':len(main),'tables':len(doc.tables),'sections':list(section_counts),
                   'document':document,
                   'indexing':'paragraph=1-based main text excluding title/headings/textbox-only paragraphs; table,row,textbox=0-based; -1=last table/row; section paragraphs are local; document section=0-based'}
    elif fmt=='pptx':
        from pptx import Presentation
        from pptx.enum.shapes import MSO_SHAPE_TYPE
        from .programs import presentation_title
        prs=Presentation(path)
        for i,slide in enumerate(prs.slides,1):
            title=presentation_title(slide)
            notes=''
            if slide.has_notes_slide:
                frame=slide.notes_slide.notes_text_frame
                notes=frame.text if frame is not None else ''
            shapes=[];table_index=0
            for j,sh in enumerate(slide.shapes):
                item={'ref':f'slide:{i}/shape:{j}','shape':j,'name':sh.name,'picture':sh.shape_type==MSO_SHAPE_TYPE.PICTURE,'left':sh.left,'top':sh.top,'width':sh.width,'height':sh.height}
                if item['picture']:
                    # Objective identity for pictures: pixel size and content
                    # digest let callers tell repeated decoration apart from
                    # distinct content images without opening the media parts.
                    image=sh.image
                    item['image']={'width_px':image.size[0],'height_px':image.size[1],
                                   'sha1':image.sha1[:12],'ext':image.ext}
                if sh.has_text_frame:item['text']=sh.text
                if sh.has_table:
                    item['table']=table_index;table_index+=1
                    item['rows']=[[c.text for c in r.cells] for r in sh.table.rows]
                if sh.has_chart:
                    item['chart']={'categories':[x.label for x in sh.chart.plots[0].categories],'series':[{'name':s.name,'values':list(s.values)} for s in sh.chart.series]}
                shapes.append(item);details[item['ref']]=item
            add(f'slide:{i}','slide',title.text if title else '',shapes,slide=i,shapes=len(shapes),pictures=sum(1 for sh in shapes if sh['picture']),notes=notes[:160],notes_length=len(notes),title_shape=next((j for j,sh in enumerate(slide.shapes) if title is not None and sh.shape_id==title.shape_id),None))
            if notes.strip():
                add(f'slide:{i}/notes','notes',notes[:100],{'slide':i,'text':notes},slide=i)
        structure={'slides':len(prs.slides),'indexing':'slide=1-based; shape/table/row/column/series=0-based; picture identity is pixel size plus content digest'}
    elif fmt=='xlsx':
        import openpyxl
        from openpyxl.utils import get_column_letter
        st = path.lstat()
        sig = (int(st.st_dev), int(st.st_ino), int(st.st_mtime_ns), int(st.st_size))
        with _XLSX_CACHE_LOCK:
            hit_full = _XLSX_FULL_CACHE.get(sig)
            if hit_full is not None:
                _XLSX_FULL_CACHE.move_to_end(sig)
                return fmt, deepcopy(hit_full[1]), deepcopy(hit_full[2]), hit_full[3]
        wb=openpyxl.load_workbook(path,data_only=False);cached=openpyxl.load_workbook(path,data_only=True)
        try:
            for sheet in wb:
                cells=[]
                c_sheet=cached[sheet.title]
                for cell in sorted(sheet._cells.values(),key=lambda c:(c.row,c.column)):
                    if cell.value is not None:
                        cells.append({'cell':cell.coordinate,'row':cell.row,'column':cell.column,'value':_plain(cell.value),'cached':_plain(c_sheet[cell.coordinate].value)})
                metadata={'sheet':sheet.title,'rows':sheet.max_row,'columns':sheet.max_column,'used_range':sheet.calculate_dimension(),'column_names':[get_column_letter(c) for c in range(1,sheet.max_column+1)]}
                charts=[{'type':re.sub(r'Chart$','',type(chart).__name__).lower(),'series':len(chart.series)}
                        for chart in sheet._charts[:8]]
                if charts:metadata['charts']=charts
                formats=[{'range':str(rule.sqref),'rules':[r.type for r in rule.rules]} for rule in sheet.conditional_formatting][:8]
                if formats:metadata['conditional_formats']=formats
                add('sheet:'+sheet.title,'sheet',sheet.title,cells,**metadata)
            structure={'active':wb.active.title,'indexing':'row/column=1-based; cell/range=A1 notation; observe sheet:NAME pages nonempty cells'}
        finally:wb.close();cached.close()
        rev_val = revision(path)
        with _XLSX_CACHE_LOCK:
            _XLSX_FULL_CACHE[sig] = (rev_val, deepcopy(structure), deepcopy(objects), details)
            while len(_XLSX_FULL_CACHE) > 8:
                _XLSX_FULL_CACHE.popitem(last=False)
    else:raise DocumentError('Unsupported Office format')
    return fmt,structure,objects,details


def _observe_xlsx_single_sheet(path: Path, sheet_name: str):
    """Stream a single target worksheet via `read_only=True` without materializing other sheets."""
    import openpyxl
    from openpyxl.utils import get_column_letter
    st = path.lstat()
    sig = (int(st.st_dev), int(st.st_ino), int(st.st_mtime_ns), int(st.st_size))
    skey = (*sig, sheet_name)
    with _XLSX_CACHE_LOCK:
        hit_full = _XLSX_FULL_CACHE.get(sig)
        if hit_full is not None:
            _XLSX_FULL_CACHE.move_to_end(sig)
            ref = f"sheet:{sheet_name}"
            if ref not in hit_full[3]:
                raise DocumentError("Unknown object reference")
            return hit_full[0], deepcopy(hit_full[1]), hit_full[3][ref]
        hit_sh = _XLSX_SHEET_CACHE.get(skey)
        if hit_sh is not None:
            _XLSX_SHEET_CACHE.move_to_end(skey)
            return hit_sh[0], deepcopy(hit_sh[1]), hit_sh[2]

    with path.open("rb") as f1, path.open("rb") as f2:
        wb = openpyxl.load_workbook(f1, read_only=True, data_only=False)
        cached = openpyxl.load_workbook(f2, read_only=True, data_only=True)
        try:
            if sheet_name not in wb.sheetnames:
                raise DocumentError(f"Unknown worksheet {sheet_name!r}; available sheets: {wb.sheetnames}")
            active_title = wb.active.title if wb.active else wb.sheetnames[0]
            ws = wb[sheet_name]
            ws_c = cached[sheet_name]
            cells = []
            for r_idx, (row_f, row_c) in enumerate(zip(ws.iter_rows(values_only=True), ws_c.iter_rows(values_only=True)), start=1):
                for c_idx, (v_f, v_c) in enumerate(zip(row_f, row_c), start=1):
                    if v_f is not None:
                        coord = f"{get_column_letter(c_idx)}{r_idx}"
                        cells.append({"cell": coord, "row": r_idx, "column": c_idx, "value": _plain(v_f), "cached": _plain(v_c)})
            structure = {"active": active_title, "indexing": "row/column=1-based; cell/range=A1 notation; observe sheet:NAME pages nonempty cells"}
        finally:
            wb.close()
            cached.close()

    rev_val = revision(path)
    with _XLSX_CACHE_LOCK:
        _XLSX_SHEET_CACHE[skey] = (rev_val, deepcopy(structure), cells)
        while len(_XLSX_SHEET_CACHE) > 24:
            _XLSX_SHEET_CACHE.popitem(last=False)
    return rev_val, structure, cells


def _observe_xlsx_range(path: Path, sheet_name: str | None, cell_range: str) -> tuple[str, dict, list]:
    """Stream a specific 2D A1 rectangle (`A1:N30` or `Sheet1!A1:N30`) with formulas & cached values."""
    import openpyxl
    from openpyxl.utils.cell import get_column_letter, range_boundaries

    raw_range = str(cell_range).strip()
    if "!" in raw_range:
        sh_part, rect_part = raw_range.rsplit("!", 1)
        sh_part = sh_part.strip()
        if sh_part.startswith("'") and sh_part.endswith("'"):
            sh_part = sh_part[1:-1].replace("''", "'")
        if not sheet_name:
            sheet_name = sh_part
    else:
        rect_part = raw_range
    clean_rect = rect_part.replace("$", "").strip()
    if ":" not in clean_rect:
        clean_rect = f"{clean_rect}:{clean_rect}"
    try:
        min_col, min_row, max_col, max_row = range_boundaries(clean_rect)
    except Exception as exc:
        raise DocumentError(f"Invalid cell range {cell_range!r}: {exc}") from exc

    with path.open("rb") as f1, path.open("rb") as f2:
        wb = openpyxl.load_workbook(f1, read_only=True, data_only=False)
        cached = openpyxl.load_workbook(f2, read_only=True, data_only=True)
        try:
            active_title = wb.active.title if wb.active else wb.sheetnames[0]
            target_sheet = sheet_name or active_title
            if target_sheet not in wb.sheetnames:
                raise DocumentError(f"Unknown worksheet {target_sheet!r}; available sheets: {wb.sheetnames}")
            ws = wb[target_sheet]
            ws_c = cached[target_sheet]
            rows_out = []
            it_f = ws.iter_rows(min_row=min_row, max_row=max_row, min_col=min_col, max_col=max_col, values_only=True)
            it_c = ws_c.iter_rows(min_row=min_row, max_row=max_row, min_col=min_col, max_col=max_col, values_only=True)
            for r_idx, (rf, rc) in enumerate(zip(it_f, it_c), start=min_row):
                row_cells = {}
                for offset_c, (vf, vc) in enumerate(zip(rf, rc)):
                    if vf is not None or vc is not None:
                        col_idx = min_col + offset_c
                        coord = f"{get_column_letter(col_idx)}{r_idx}"
                        pf, pc = _plain(vf), _plain(vc)
                        if isinstance(pf, str) and pf.startswith("="):
                            row_cells[coord] = {"formula": pf, "cached": pc}
                        else:
                            row_cells[coord] = pf if pf is not None else pc
                if row_cells:
                    rows_out.append({"row": r_idx, "cells": row_cells})
            structure = {
                "active": active_title,
                "sheet": target_sheet,
                "sheets": list(wb.sheetnames),
                "range": f"{get_column_letter(min_col)}{min_row}:{get_column_letter(max_col)}{max_row}",
                "nonempty_rows_in_range": len(rows_out),
            }
        finally:
            wb.close()
            cached.close()
    return revision(path), structure, rows_out


def observe(filename,object_ref=None,*,cursor=0,limit=12,max_chars=6000,context=None,search_terms=(),cell_range=None):
    """Read a bounded page of real file objects using executor-aligned indices.

    Root observation pages the structural object index. Reading a slide or sheet
    pages its shapes/cells. Individual long strings are explicitly clipped; the
    same object may be read through ``text_offset`` below via ``read_text``.
    No hidden complete state is passed to one model backend alone.
    """
    if type(cursor)is not int or cursor<0 or type(limit)is not int or not 1<=limit<=100 or type(max_chars)is not int or max_chars<1024:
        raise DocumentError('Invalid observation bounds')
    if isinstance(object_ref,str) and object_ref.startswith('text:'):
        reference,separator,offset=object_ref[5:].rpartition('@')
        if not separator or not offset.isdigit():raise DocumentError('Invalid text continuation reference')
        result=read_text(filename,reference,offset=int(offset),max_chars=max(128,max_chars-700),context=context)
        text=result['text']
        while True:
            item={'text':text,'object_ref':reference,'offset':result['offset'],'total_chars':result['total_chars']}
            if int(offset)+len(text)<result['total_chars']:item['ref']='text:'+reference+'@'+str(int(offset)+len(text))
            output={'format':result['format'],'revision':result['revision'],'object_ref':object_ref,'cursor':0,'structure':{},'total_items':1,'items':[item],'next_cursor':None}
            if len(json.dumps(output,ensure_ascii=False))<=max_chars:return output
            text=text[:max(1,len(text)//2)]
    p_obj = Path(filename)
    rev_cached = None
    if p_obj.suffix.lower() in {'.xlsx', '.xlsm'} and (
        cell_range is not None
        or (isinstance(object_ref, str) and '!' in object_ref and not object_ref.startswith(('sheet:', 'text:')))
    ):
        fmt = 'xlsx'
        sh_hint = object_ref[6:] if (isinstance(object_ref, str) and object_ref.startswith('sheet:')) else None
        rng_str = str(cell_range) if cell_range is not None else str(object_ref)
        rev_cached, structure, source = _observe_xlsx_range(p_obj, sh_hint, rng_str)
        object_ref = f"range:{structure['sheet']}!{structure['range']}"
    elif p_obj.suffix.lower() == '.xlsx' and isinstance(object_ref, str) and object_ref.startswith('sheet:'):
        fmt = 'xlsx'
        rev_cached, structure, source = _observe_xlsx_single_sheet(p_obj, object_ref[6:])
    else:
        fmt,structure,index,details=_objects(filename,context=context,search_terms=search_terms)
        if object_ref is None:
            source=index
        elif object_ref in details:
            content=details[object_ref]
            source=content if isinstance(content,list) else [content]
        else:raise DocumentError('Unknown object reference')
    # Keep type/extent metadata small even for exceptionally large spreadsheets.
    if object_ref is None:
        structure={k:([str(x)[:100] for x in v[:24]] if isinstance(v,list) else v) for k,v in structure.items()}
        if len(json.dumps(structure,ensure_ascii=False))>max_chars//2:
            structure={k:( {'total_items':len(v),'read':'See paged object index'} if isinstance(v,list) else v) for k,v in structure.items()}
    output={'format':fmt,'revision':rev_cached or revision(filename),'object_ref':object_ref,'cursor':cursor,'structure':structure,'total_items':len(source),'items':[],'next_cursor':None}
    base_len = len(json.dumps(output,ensure_ascii=False))
    if base_len > max_chars:
        raise DocumentError('Global document outline exceeds observation budget; increase max_chars')
    def clip(value):
        if isinstance(value,str) and len(value)>800:return {'text':value[:800],'text_length':len(value),'clipped':True}
        if isinstance(value,list):
            if len(value)>40:return {'items':[clip(v) for v in value[:40]],'total_items':len(value),'clipped':True,'read':'Use read_text for remaining nested data'}
            return [clip(v) for v in value]
        if isinstance(value,dict):return {k:clip(v) for k,v in value.items()}
        return value
    cur_len = base_len
    for item in source[cursor:cursor+limit]:
        candidate=clip(item)
        if object_ref is not None and candidate!=item and isinstance(candidate,dict):candidate['ref']='text:'+object_ref+'@0'
        cand_len = len(json.dumps(candidate, ensure_ascii=False)) + 2
        if cur_len + cand_len > max_chars and len(json.dumps({**output, 'items': [*output['items'], candidate]}, ensure_ascii=False)) > max_chars:
            if not output['items']:
                ref=object_ref or item.get('ref')
                output['items'].append({'ref':'text:'+ref+'@0','oversized_item':True,'read':'Literal object text continuation'})
            break
        output['items'].append(candidate)
        cur_len += cand_len
    consumed=len(output['items'])
    if cursor+consumed<len(source):output['next_cursor']=cursor+consumed
    return output


def read_text(filename,object_ref,*,offset=0,max_chars=4000,context=None):
    """Read a further literal object page, including long paragraph/table text."""
    if type(offset)is not int or offset<0 or type(max_chars)is not int or not 128<=max_chars<=12000:raise DocumentError('Invalid text page bounds')
    fmt,_,_,details=_objects(filename,context=context)
    if object_ref not in details:raise DocumentError('Unknown object reference')
    raw=json.dumps(details[object_ref],ensure_ascii=False,separators=(',',':'))
    return {'format':fmt,'revision':revision(filename),'object_ref':object_ref,'offset':offset,'text':raw[offset:offset+max_chars],'total_chars':len(raw),'next_offset':offset+max_chars if offset+max_chars<len(raw) else None}


def candidate_values(field_schema,observation,instruction,assets=None,bindings=None,limit=64):
    """Enumerate typed literal choices without selecting an action or a plan.

    Sources are schema constants/defaults, caller asset keys, current object
    values, and lexical spans from the unchanged instruction. This function does
    not map language verbs to actions, construct formulas, or call any model.
    Arrays and objects are assembled recursively by the model-driven runtime.
    IDs are content hashes, stable across reordering; provenance is retained.
    """
    if not isinstance(instruction,str) or not isinstance(field_schema,dict):raise DocumentError('Expected schema and original instruction')
    if field_schema.get('x-role') is not None:
        from .docx_choices import docx_candidate_values
        return docx_candidate_values(field_schema, observation, instruction, assets=assets,
                                     bindings=bindings, limit=limit)
    values=[];seen=set()
    def add(value,source):
        if isinstance(value,(dict,list)):return
        try:_validate(value,field_schema,'candidate')
        except DocumentError:return
        key=json.dumps(value,ensure_ascii=False,sort_keys=True)
        if key in seen:return
        seen.add(key)
        values.append({'id':'v'+hashlib.sha256(key.encode()).hexdigest()[:14],'description':key,'value':value,'source':source})
    if 'const' in field_schema:add(field_schema['const'],'schema.constant')
    for value in field_schema.get('enum',[]):add(value,'schema.enum')
    if 'default' in field_schema:add(field_schema['default'],'schema.default')
    for match in re.finditer(r'"([^"\n]+)"|\u201c([^\u201d\n]+)\u201d|\u2018([^\u2019\n]+)\u2019|\'([^\'\n]+)\'',instruction):add(next(x for x in match.groups() if x is not None),'instruction.quoted')
    for key in (assets or {}):add(str(key),'supplied_asset')
    for match in re.finditer(r'(?<![\w.])-?\d+(?:\.\d+)?(?![\w.])',instruction):
        text=match.group();add(float(text) if '.' in text else int(text),'instruction.number');add(text,'instruction.number_text')
    for match in re.finditer(r'\b[A-Z]{1,3}[1-9][0-9]*(?::[A-Z]{1,3}[1-9][0-9]*)?\b',instruction):add(match.group(),'instruction.cell_or_range')
    # Coordinate domains are geometry supplied by the file and literal ranges,
    # independent of the desired edit. Enumerate only coordinate-typed fields so
    # ordinary text parameters are not flooded with irrelevant cell addresses.
    if field_schema.get('pattern') in {CELL['pattern'],RANGE['pattern']}:
        from openpyxl.utils.cell import range_boundaries, get_column_letter
        explicit=[]
        for match in re.finditer(r'\b[A-Z]{1,3}[1-9][0-9]*(?::[A-Z]{1,3}[1-9][0-9]*)?\b',instruction):
            reference=match.group();bounds=range_boundaries(reference)
            if all(x is not None for x in bounds):explicit.append(bounds)
        row_limits=[];column_limits=[];actual_cells=[]
        def coordinates(value):
            if isinstance(value,dict):
                if type(value.get('rows'))is int and type(value.get('columns'))is int:
                    row_limits.append(value['rows']);column_limits.append(value['columns'])
                cell=value.get('cell')
                if isinstance(cell,str) and re.fullmatch(CELL['pattern'],cell):actual_cells.append(range_boundaries(cell))
                for item in value.values():coordinates(item)
            elif isinstance(value,list):
                for item in value:coordinates(item)
        coordinates(observation)
        for a,b,c,d in actual_cells:
            row_limits.append(d);column_limits.append(c)
        for a,b,c,d in explicit:
            for col,row in [(a,b),(c,d)]:add(get_column_letter(col)+str(row),'instruction.range_endpoint')
            if (c-a+1)*(d-b+1)<=512:
                for row in range(b,d+1):
                    for col in range(a,c+1):add(get_column_letter(col)+str(row),'instruction.range_cell')
        max_column=min(64,max(column_limits+[c for a,b,c,d in explicit]+[0]))
        max_row=max(row_limits+[d for a,b,c,d in explicit]+[0])
        if max_column and max_row:
            add('A1:'+get_column_letter(max_column)+str(max_row),'observation.sheet_rectangle')
            for col in range(1,max_column+1):
                letter=get_column_letter(col)
                add(letter+'1:'+letter+str(max_row),'observation.column_rectangle')
                for a,b,c,d in explicit:
                    add(letter+str(b)+':'+letter+str(d),'instruction.row_interval_on_observed_column')
            # Only observed/explicit rows; no unbounded whole-sheet cartesian grid.
            rows=sorted({1,max_row,*[b for a,b,c,d in explicit],*[d for a,b,c,d in explicit]})
            for row in rows:add('A'+str(row)+':'+get_column_letter(max_column)+str(row),'observation.row_rectangle')
    for key in ['minimum','maximum','exclusiveMinimum']:
        if key in field_schema:add(field_schema[key],'schema.'+key)
    for value in [True,False,None,0,1,-1,'end','last','title']:add(value,'schema.general_literal')
    def endpoints(value):
        if isinstance(value,dict):
            for key,item in value.items():
                if key in {'rows','columns','shapes','slides','main_paragraphs','tables'} and type(item)is int:
                    for number in [item,item-1]:add(number,'observation.extent_boundary')
                endpoints(item)
        elif isinstance(value,list):
            for item in value:endpoints(item)
    endpoints(observation)
    def walk(value,path):
        if isinstance(value,dict):
            for k,v in value.items():
                # Provenance/version metadata is never a proposed file parameter.
                if k in {'revision','format','indexing','ref','kind','source'}:continue
                if k=='section':add('section:'+str(v),'observation.section_destination');add('section_end:'+str(v),'observation.section_end_destination')
                walk(v,path+'.'+k)
        elif isinstance(value,list):
            for i,v in enumerate(value):walk(v,path+'['+str(i)+']')
        else:add(value,path)
    walk(observation,'observation')
    walk(bindings or {},'bindings')
    # Entire source text and generic clause/token spans remain literal choices;
    # no wording is interpreted to synthesize a command or answer.
    add(instruction,'instruction.full')
    for span in re.split(r'[\n;]|(?<=[.!?])\s+',instruction):add(span.strip(),'instruction.clause')
    words=list(re.finditer(r'\S+',instruction))
    for width in (1,2,3,4,5,6,8,12):
        for start in range(max(0,len(words)-width+1)):
            add(instruction[words[start].start():words[start+width-1].end()],'instruction.span')
    # Numeric object extents permit every legal in-bounds index, not only those
    # mentioned in prose. Bounds are actual structure fields, capped for paging.
    def extents(value):
        if isinstance(value,dict):
            for key,item in value.items():
                if key in {'rows','columns','shapes','slides','main_paragraphs','tables'} and type(item)is int:
                    for n in range(0,min(item,256)+1):add(n,'observation.index_extent')
                extents(item)
        elif isinstance(value,list):
            for item in value:extents(item)
    extents(observation)
    return values[:limit]


candidates=candidate_values


def bind_command(suffix,op,fields,candidate_bank):
    """Bind explicit model-selected candidate IDs, then type-check the command.

    Literal containers must already have been recursively model assembled. IDs
    use {"candidate_id": ID}; plain strings are literal strings, never guessed IDs.
    """
    bank={item['id']:item['value'] for item in candidate_bank} if isinstance(candidate_bank,list) else candidate_bank
    def bind(value):
        if isinstance(value,dict) and set(value)=={'candidate_id'}:
            identity=value['candidate_id']
            if identity not in bank:raise DocumentError('Unknown candidate ID')
            return deepcopy(bank[identity])
        if isinstance(value,dict):return {k:bind(v) for k,v in value.items()}
        if isinstance(value,list):return [bind(v) for v in value]
        return value
    return validate_command(suffix,{'op':op,**bind(fields)})
