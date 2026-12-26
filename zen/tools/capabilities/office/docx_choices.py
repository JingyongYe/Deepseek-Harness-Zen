"""DOCX parameter domains drawn from the supplied instruction and visible file.

No task identifiers, operation selection, evaluator, or answer templates live
here. The model selects both an operation and every semantic parameter.
"""
import hashlib
import json
import re


def _s(description, role, **kw):
    return {"type": "string", "description": description, "x-role": role, **kw}


def _i(description, role, minimum=0, **kw):
    return {"type": "integer", "description": description, "x-role": role,
            "minimum": minimum, **kw}


def _bool(description):
    return {"type": "boolean", "description": description, "x-role": "boolean"}


def docx_action_schemas():
    """Describe named fields, scope and indexing of each DOCX operation."""
    from .edits import OPERATIONS
    schemas = {}

    def add(op, description, properties=None, required=(), **constraints):
        schemas[op] = {"type": "object", "description": description,
            "properties": {"op": {"type": "string", "const": op}, **(properties or {})},
            "required": ["op", *required], "additionalProperties": False, **constraints}

    def literal(description="Exact replacement or inserted text, copied literally from the instruction"):
        return _s(description, "literal", maxLength=4096)

    def section(description="Exact current section heading", **constraints):
        return _s(description, "section", **constraints)

    def destination():
        return {"oneOf": [{"type": "integer", "minimum": 1}, {"type": "string"}],
            "x-role": "destination", "description":
            "Anchor: end, title, section:HEADING, section_end:HEADING, or one-based main-text paragraph. Insertion is after this anchor unless before=true."}

    for op in ("remove_last_row", "remove_last_table", "remove_images", "remove_page_breaks", "remove_title"):
        add(op, OPERATIONS[op])
    for op in ("set_title", "set_textbox", "prefix_footnotes", "set_endnotes", "set_comments"):
        field=literal()
        if op in {'prefix_footnotes','set_endnotes','set_comments'}:field['minLength']=1
        add(op, OPERATIONS[op], {"text": field}, ["text"])
    add("replace_text", OPERATIONS["replace_text"],
        {"old": _s("Existing literal text to replace", "source_text", minLength=1,
                   maxLength=4096, **{'x-text-scope':'xml_paragraphs'}),
         "text": {**literal(),'minLength':1}}, ["old", "text"])
    add("remove_footnotes", OPERATIONS["remove_footnotes"],
        {"text": _s("Complete footnote text to match, ignoring leading/trailing whitespace", "footnote_text", minLength=1,maxLength=4096)}, ["text"])
    for op, role in (("remove_endnotes", "endnote_anchor"), ("remove_comments", "comment_anchor")):
        add(op, OPERATIONS[op], {"anchor": _s("Complete existing anchor text to match, ignoring leading/trailing whitespace", role, minLength=1,maxLength=4096)}, ["anchor"])
    for op in ("delete_section", "move_section", "swap_sections"):
        props = {"section": section()}; required = ["section"]
        if op == "move_section":
            props["destination"] = {**destination(),'x-exclude-source':'section'}; required.append("destination")
        if op == "swap_sections":
            props["other"] = section("Exact other section heading",**{'x-different-from':'section'}); required.append("other")
        add(op, op.replace("_", " "), props, required)
    for op in ("delete_paragraph", "move_paragraph"):
        props = {"section": section("Optional section scope; paragraph index is then section-local",**{'x-content':'paragraphs'}),
                 "paragraph": _i("One-based main-text paragraph; excludes title, headings and textbox-only paragraphs", "paragraph", 1),
                 "prefix": _s("Unique current paragraph prefix; use instead of paragraph", "paragraph_prefix")}
        required = []
        if op == "move_paragraph":
            props["destination"] = {**destination(),'x-exclude-source':'paragraph'}; required.append("destination")
        add(op, op.replace("_", " "), props, required,
            oneOf=[{"description": "Select by one-based paragraph number, optionally within an exact section",
                    "properties": {"section": props["section"], "paragraph": props["paragraph"]},
                    "required": ["paragraph"], "not": {"required": ["prefix"]}},
                   {"description": "Select by a unique existing paragraph text prefix anywhere in the document",
                    "properties": {"prefix": props["prefix"]}, "required": ["prefix"],
                    "not": {"anyOf": [{"required": ["paragraph"]}, {"required": ["section"]}]}}])
    add("delete_hyperlink_paragraphs", "Delete every main-document paragraph containing a hyperlink")
    for op in ("delete_sentence", "rotate_last_sentence"):
        props = {"section": section(**{'x-content':'paragraphs'}), "paragraph": _i("One-based main-text paragraph within the selected section", "paragraph", 1)}
        required = ["section", "paragraph"]
        if op == "delete_sentence":
            props["sentence"] = _i("One-based sentence within the selected paragraph", "sentence", 1,
                                   **{'x-depends-on':['paragraph']}); required.append("sentence")
        add(op, op.replace("_", " "), props, required)
    for op in ("move_table", "delete_table", "delete_table_row"):
        props = {"table": _i("Zero-based table index; -1 means last table", "table", -1)}
        required = ["table"]
        if op == "move_table":
            props["destination"] = {**destination(),'x-exclude-source':'table'}; required.append("destination")
        if op == "delete_table_row":
            props['table']['x-min-rows']=2
            props["row"] = _i("Zero-based row within selected table; -1 means last row", "row", -1,
                              **{'x-min-rows':2,'x-depends-on':['table']}); required.append("row")
        add(op, op.replace("_", " "), props, required)
    add("insert_table", "Insert supplied workbook values as a document table",
        {"asset": _s("Supplied workbook asset key", "workbook_asset"),
         "sheet": _s("Optional source sheet; omit to use workbook active sheet", "sheet"),
         "destination": destination()}, ["asset", "destination"])
    add("add_table", "Insert a blank table with an explicit number of rows and columns",
        {"rows": {"type": "integer", "minimum": 1, "maximum": 1000, "description": "Number of body rows"},
         "columns": {"type": "integer", "minimum": 1, "maximum": 100, "description": "Number of columns"},
         "destination": destination()}, ["rows", "columns"])
    add("add_table_row", "Append one row to a selected table, optionally filling cell values",
        {"table": _i("Zero-based table index; -1 means last table", "table", -1),
         "values": {"type": "array", "maxItems": 100,
                    "items": literal("Literal text for one cell, left to right")}}, ["table"])
    add("merge_table_cells", "Merge one ordered rectangular block of cells in a table",
        {"table": _i("Zero-based table index; -1 means last table", "table", -1),
         "start_row": _i("Zero-based first row of the block", "row", 0, **{'x-depends-on': ['table']}),
         "start_column": _i("Zero-based first column of the block", "column", 0, **{'x-depends-on': ['table']}),
         "end_row": _i("Zero-based last row of the block", "row", 0, **{'x-depends-on': ['table']}),
         "end_column": _i("Zero-based last column of the block", "column", 0, **{'x-depends-on': ['table']})},
        ["table", "start_row", "start_column", "end_row", "end_column"])
    for op in ("set_header", "set_footer"):
        add(op, "Set the text of every section " + op[4:] + ", or one zero-based document section",
            {"text": literal(), "section": _i("Zero-based document section; omit for all sections", "section_number")},
            ["text"])
    for op in ("remove_header", "remove_footer"):
        add(op, "Delete the explicit " + op[7:] + " definition from every section, or one zero-based section",
            {"section": _i("Zero-based document section; omit for all sections", "section_number")})
    add("add_page_number", "Insert a native PAGE field into the footer or header of every section",
        {"position": {"type": "string", "enum": ["footer", "header"], "default": "footer",
                      "description": "Container that receives the page-number paragraph"},
         "alignment": {"type": "string", "enum": ["left", "center", "right"], "default": "center",
                       "description": "Alignment of the page-number paragraph"},
         "section": _i("Zero-based document section; omit for all sections", "section_number")})
    def text_target():
        return {"oneOf": [{"type": "integer", "minimum": 1},
                          {"type": "string", "const": "title"}],
                "x-role": "paragraph_target",
                "description": "One-based main-text paragraph excluding title and headings, or title"}

    def text_selector():
        return {"paragraph": text_target(),
                "section": section("Optional section scope; paragraph index is then section-local",
                                   **{'x-content': 'paragraphs'}),
                "prefix": _s("Unique current paragraph prefix; use instead of paragraph",
                             "paragraph_prefix")}

    def text_selector_branches():
        return [{"description": "Select by one-based paragraph number or the document title",
                 "required": ["paragraph"], "not": {"required": ["prefix"]}},
                {"description": "Select by a unique existing paragraph text prefix",
                 "required": ["prefix"],
                 "not": {"anyOf": [{"required": ["paragraph"]}, {"required": ["section"]}]}}]

    add("set_paragraph_style", "Apply an existing paragraph style to one paragraph or the title",
        {**text_selector(),
         "style": _s("Exact existing paragraph style name", "style_name", minLength=1, maxLength=128)},
        ["style"], oneOf=text_selector_branches())
    paragraph_format = {
        "alignment": {"type": "string", "enum": ["left", "center", "right", "justify"],
                      "description": "Paragraph alignment"},
        "space_before": {"type": "number", "minimum": 0, "maximum": 1000,
                         "description": "Space before the paragraph in points"},
        "space_after": {"type": "number", "minimum": 0, "maximum": 1000,
                        "description": "Space after the paragraph in points"},
        "line_spacing": {"type": "number", "exclusiveMinimum": 0, "maximum": 20,
                         "description": "Line spacing multiple"},
        "left_indent": {"type": "number", "minimum": 0, "maximum": 100,
                        "description": "Left indent in inches"},
        "right_indent": {"type": "number", "minimum": 0, "maximum": 100,
                         "description": "Right indent in inches"},
        "first_line_indent": {"type": "number", "minimum": 0, "maximum": 100,
                              "description": "First-line indent in inches"}}
    add("set_paragraph_format", "Set alignment, spacing or indentation of one paragraph or the title",
        {**text_selector(), **paragraph_format}, [],
        anyOf=[{"required": [name]} for name in paragraph_format],
        oneOf=text_selector_branches())
    text_format = {
        "text": _s("Optional exact literal substring; omit to format every run in the paragraph",
                   "source_text", minLength=1, maxLength=4096, **{'x-text-scope': 'body_runs'}),
        "bold": {"type": "boolean", "description": "Bold on or off"},
        "italic": {"type": "boolean", "description": "Italic on or off"},
        "underline": {"type": "boolean", "description": "Underline on or off"},
        "size": {"type": "number", "exclusiveMinimum": 0, "maximum": 400,
                 "description": "Font size in points", "x-role": "size"},
        "color": _s("Six-digit RGB hex without #", "color", pattern=r'^[0-9A-Fa-f]{6}$'),
        "font": _s("Exact font family name", "literal", maxLength=128)}
    add("set_text_format", "Set character formatting of all runs, or only one literal occurrence",
        {**text_selector(), **text_format}, [],
        anyOf=[{"required": [name]} for name in text_format if name != 'text'],
        oneOf=text_selector_branches())
    add("set_page_orientation", "Set page orientation for every document section or one zero-based section",
        {"orientation": {"type": "string", "enum": ["portrait", "landscape"]},
         "section": _i("Zero-based document section; omit for all sections", "section_number")},
        ["orientation"])
    add("insert_image", "Insert an explicitly supplied image",
        {"asset": _s("Supplied image asset key", "image_asset"), "destination": destination(),
         "before": _bool("Insert before the destination anchor when true; after when false"),
         "width_inches": {"type": "number", "exclusiveMinimum": 0, "default": 4,
                          "description": "Optional image width in inches", "x-role": "size"}},
        ["asset", "destination", "before"])
    add("move_images", "Move pictures from an optional section; omitted section means all document pictures. A host paragraph left empty by the move is removed, so the paragraph count stays stable",
        {"section": section(**{'x-content':'images'}), "destination": destination()}, ["destination"])
    add("delete_images", "Delete pictures in selected section; omitted section means all document pictures", {"section": section(**{'x-content':'images'})})
    for op in ("insert_textbox", "move_textboxes", "delete_textboxes", "set_textboxes"):
        props = {}; required = []
        if op != "insert_textbox":
            props["textbox"] = _i("Zero-based logical text box; omit to affect all text boxes", "textbox")
        if op in ("insert_textbox", "set_textboxes"):
            props["text"] = literal(); required.append("text")
        if op in ("insert_textbox", "move_textboxes"):
            props["destination"] = destination(); required.append("destination")
        add(op, "Move text boxes; a host paragraph left empty by the move is removed so the paragraph count stays stable"
            if op == "move_textboxes" else op.replace("_", " "), props, required)
    for op in ("add_footnote", "add_endnote"):
        add(op, op.replace("_", " "), {"text": literal(), "destination": destination()}, ["text", "destination"])
        schemas[op]['properties']['destination']['x-anchor-kind']='paragraph'
    add("add_comment", "Comment the first matching literal text occurrence in the document",
        {"anchor": _s("Exact existing literal text to comment", "source_text", minLength=1,
                      **{'x-text-scope':'body_runs'}), "text": literal()}, ["anchor", "text"])
    add("page_breaks", "Add/remove a page break at an explicit position, or separate all sections",
        {"all_sections": _bool("True separates every section; omit for a single position"),
         "destination": destination(), "before": _bool("True means before anchor; false means after anchor"),
         "remove": _bool("True removes a page break at the position; false adds one")},
        oneOf=[{"description": "Separate every section with page breaks",
                "properties": {"all_sections": {"const": True}}, "required": ["all_sections"],
                "not": {"anyOf": [{"required": ["destination"]}, {"required": ["before"]}, {"required": ["remove"]}]}},
               {"description": "Add or remove one page break before or after an explicit anchor",
                "required": ["destination", "before", "remove"],
                "not": {"required": ["all_sections"]}}])
    add("replace_section_text", "Replace literal text only within one current section",
        {"section": section(**{'x-content':'source_text'}), "old": _s("Existing text to replace within the section", "source_text", minLength=1,
                                         **{'x-text-scope':'sections','x-depends-on':['section']}),
         "text": literal()}, ["section", "old", "text"])
    # These are executor preconditions, independent of task intent or success.
    requirements={
        'remove_last_row':'last_table_row', 'remove_last_table':'tables',
        'remove_images':'images', 'remove_page_breaks':'page_breaks',
        'remove_title':'title', 'set_title':'title', 'set_textbox':'textboxes',
        'prefix_footnotes':'prefixable_footnotes', 'set_endnotes':'editable_endnotes',
        'set_comments':'editable_comments', 'delete_section':'sections',
        'move_section':'sections', 'swap_sections':'two_sections',
        'delete_paragraph':'paragraphs', 'move_paragraph':'paragraphs',
        'delete_sentence':'section_paragraphs', 'rotate_last_sentence':'section_paragraphs',
        'move_table':'tables','delete_table':'tables','delete_table_row':'removable_rows',
        'add_table_row':'tables','merge_table_cells':'mergeable_tables',
        'remove_header':'headers','remove_footer':'footers',
        'move_images':'images','delete_images':'images',
        'move_textboxes':'textboxes','delete_textboxes':'textboxes','set_textboxes':'textboxes',
        'add_footnote':'paragraph_anchors','add_endnote':'paragraph_anchors',
        'set_paragraph_style':'text_targets','set_paragraph_format':'text_targets',
        'set_text_format':'text_targets',
        'replace_section_text':'sections'}
    for op, requirement in requirements.items():schemas[op]['x-requires']=requirement
    return schemas


def quoted_literals(instruction):
    """Copy exact quoted spans, preserving leading/trailing whitespace."""
    pattern = r'"([^"\n]*)"|“([^”\n]*)”|‘([^’\n]*)’|(?<!\w)\'([^\'\n]*)\'(?!\w)'
    return [next(v for v in match.groups() if v is not None)
            for match in re.finditer(pattern, instruction)]


def docx_schema_available(schema, observation, instruction, assets=None, bindings=None):
    """Reject only an empty domain proven by the complete component structure.

    This does not select an operation, predict task completion or execute a
    command. Unbound dependent fields and incomplete observations are unknown.
    """
    document=observation.get('structure',{}).get('document',{})
    if document.get('domains_complete') is not True:return True
    binding=bindings or {}
    sections=[s for s in document.get('sections',[]) if s.get('unique',False)]
    paragraphs=document.get('paragraphs',[]);tables=document.get('tables',[])
    requirement=schema.get('x-requires')
    if requirement:
        if requirement in {'title','tables','images','page_breaks','textboxes','paragraphs'}:
            possible=bool(document.get(requirement))
        elif requirement=='sections':possible=bool(sections)
        elif requirement=='two_sections':possible=len(sections)>=2
        elif requirement=='section_paragraphs':
            possible=any(s['body_range'][0]<=p['body_index']<s['body_range'][1]
                         for s in sections for p in paragraphs)
        elif requirement=='removable_rows':possible=any(t['rows']>=2 for t in tables)
        elif requirement=='mergeable_tables':possible=any(t['rows']*t['columns']>=2 for t in tables)
        elif requirement in {'headers','footers'}:
            possible=any(requirement[:-1] in s for s in document.get('document_sections',[]))
        elif requirement=='last_table_row':possible=bool(tables and tables[-1]['rows']>=2)
        elif requirement=='paragraph_anchors':possible=bool(document.get('paragraph_body_indices'))
        elif requirement=='text_targets':possible=bool(document.get('paragraphs') or document.get('title'))
        elif requirement in {'prefixable_footnotes','editable_endnotes','editable_comments'}:
            key= {'prefixable_footnotes':'footnotes','editable_endnotes':'endnotes','editable_comments':'comments'}[requirement]
            field='nonempty_text_runs' if requirement=='prefixable_footnotes' else 'text_runs'
            entries=document.get(key,[])
            # Missing metadata is unknown; an explicitly false property is a
            # known executor failure even when other notes are editable.
            possible=bool(entries) and not any(e.get(field) is False for e in entries)
        else:raise ValueError('Unknown DOCX object requirement: '+requirement)
        if not possible:return False
    alternatives=schema.get('oneOf',schema.get('anyOf'))
    if alternatives and any('required' in a or 'properties' in a for a in alternatives):
        return any(docx_schema_available(
            {**{k:v for k,v in schema.items() if k not in {'oneOf','anyOf'}},**branch,
             'properties':{**schema.get('properties',{}),**branch.get('properties',{})},
             'required':list(dict.fromkeys([*schema.get('required',[]),*branch.get('required',[])]))},
            observation,instruction,assets,binding) for branch in alternatives)
    for field in schema.get('required',[]):
        spec=schema.get('properties',{}).get(field,{})
        if field=='op' or not spec.get('x-role'):continue
        if any(key not in binding for key in spec.get('x-depends-on',[])):continue
        try:values=docx_candidate_values(spec,observation,instruction,assets,binding,limit=255)
        except Exception as exc:
            from .documents import DocumentError
            if isinstance(exc,DocumentError) and 'exceeds choice limit' in str(exc):continue
            raise
        if not values:return False
    return True


def docx_candidate_values(schema, observation, instruction, assets=None, bindings=None, limit=255):
    """Return role-specific values from visible, real object metadata.

    The bank is independent of the chosen operation name. A missing value is a
    real interface limitation, not repaired by asking another backend to invent
    an answer. More than ``limit`` valid choices must be paged, never silently
    dropped; callers receive an explicit error.
    """
    from .agent_interface import _validate
    from .documents import DocumentError
    from pathlib import Path
    role = schema.get("x-role")
    if not role:
        raise DocumentError("DOCX scalar schema is missing its semantic role")
    if not 1 <= limit <= 255:
        raise DocumentError("DOCX choice limit must be between 1 and 255")
    document = observation.get("structure", {}).get("document", {})
    binding = bindings or {}
    selected = binding.get("selected_parameters", {})

    def bound(name):
        return binding.get(name, selected.get("parameters." + name))

    values = []; seen = set()

    def add(value, source, label=None):
        try:
            _validate(value, schema, "candidate")
        except DocumentError:
            return
        key = json.dumps(value, ensure_ascii=False, sort_keys=True)
        if key in seen:
            return
        seen.add(key)
        values.append({"id": "v" + hashlib.sha256(key.encode()).hexdigest()[:14],
                       "description": key if not label else key + " — " + label,
                       "value": value, "source": source})

    literals = quoted_literals(instruction)
    paragraphs = document.get("paragraphs", [])
    complete=document.get('domains_complete') is True
    sections = [s for s in document.get("sections", []) if s.get('unique',not complete)]
    section_name = bound("section")
    scoped = [p for p in paragraphs if not section_name or p.get("section") == section_name]
    def section_scope(section):
        extent=section.get('body_range')
        return (lambda item: extent[0]<=item.get('body_index',-1)<extent[1]) if extent else (
            lambda item:item.get('section')==section['text'])

    def source_indices():
        kind=schema.get('x-exclude-source')
        if kind=='section':
            chosen=next((s for s in sections if s['text']==section_name),None)
            return set(range(*chosen['body_range'])) if chosen and 'body_range' in chosen else set()
        if kind=='paragraph':
            prefix=bound('prefix')
            if prefix is not None:
                chosen=next((p for p in document.get('literal_prefixes',[]) if p['text']==prefix),None)
                if chosen:return {chosen['body_index']}
                return {p['body_index'] for p in paragraphs if p['text']==prefix and p.get('prefix_unique')}
            return {p['body_index'] for p in scoped if
                    (p.get('section_paragraph') if section_name else p['paragraph'])==bound('paragraph')
                    and 'body_index' in p}
        if kind=='table':
            tables=document.get('tables',[]);index=bound('table')
            return {tables[index]['body_index']} if type(index) is int and -len(tables)<=index<len(tables) else set()
        return set()

    excluded_indices=source_indices()
    def add_destination(value, source, label, body_index=None):
        # place(...,'end') appends at the body boundary and never resolves a
        # source anchor; it is valid even if the object is already at the end.
        if value!='end' and body_index in excluded_indices:return
        if schema.get('x-anchor-kind')=='paragraph' and complete:
            indices=document.get('paragraph_body_indices',[])
            target=(indices[-1] if indices else None) if value=='end' else body_index
            if target not in indices:return
        add(value,source,label)
    if "const" in schema:
        add(schema["const"], "schema.constant")
    for value in schema.get("enum", []):
        add(value, "schema.enum")
    if role == "boolean":
        add(False, "schema.boolean"); add(True, "schema.boolean")
    elif role == "literal":
        for value in literals:
            add(value, "instruction.quoted")
    elif role in {"source_text", "paragraph_prefix"}:
        for value in literals:
            # The quoted spans remain verbatim. Ellipses are a conventional
            # prefix marker, and are normalized only for a paragraph selector.
            target = value.rstrip(". …") if role == "paragraph_prefix" else value
            if role == "paragraph_prefix":
                matches=document.get('literal_prefixes',[])
                if (any(p['text']==target for p in matches) if complete else
                        sum(p.get("text", "").startswith(target) for p in paragraphs)==1):
                    add(target, "instruction.quoted_existing_prefix")
            else:
                scope=schema.get('x-text-scope','xml_paragraphs')
                matches=[item for item in document.get('literal_matches',[]) if item['text']==target]
                if any((section_name in m.get('sections',[]) if scope=='sections' and section_name else
                        bool(m.get('sections')) if scope=='sections' else m.get(scope,not complete)) for m in matches):
                    add(target, "instruction.quoted_existing_text")
        if role == "paragraph_prefix":
            for p in scoped:
                text = p.get("text", "")
                if text and (p.get('prefix_unique',False) if complete else
                             sum(other.get("text", "").startswith(text) for other in paragraphs)==1):
                    add(text, "observation.paragraph_text")
    elif role == "section":
        for section in sections:
            if section['text']==bound(schema.get('x-different-from','')):continue
            content=schema.get('x-content')
            if content and complete:
                if content=='source_text':
                    if not any(section['text'] in item.get('sections',[]) for item in document.get('literal_matches',[])):continue
                elif not any(section_scope(section)(item) for item in document.get(content,[])):continue
            add(section["text"], "observation.section")
    elif role in {"paragraph", "paragraph_target"}:
        if role == "paragraph_target" and not section_name and document.get("title"):
            add("title", "observation.title", document["title"].get("text", "")[:100])
        for p in scoped:
            number = p.get("section_paragraph") if section_name else p["paragraph"]
            if number is not None:
                add(number, "observation.paragraph", p.get("text", "")[:140])
    elif role == "sentence":
        paragraph = bound("paragraph")
        matches = [p for p in scoped if (p.get("section_paragraph") if section_name else p["paragraph"]) == paragraph]
        for p in matches:
            for i in range(1, p.get("sentence_count", 0) + 1):
                add(i, "observation.sentence", "sentence " + str(i))
    elif role == "destination":
        add_destination("end", "document.boundary", "end of document")
        if document.get("title"):
            add_destination("title", "observation.title", document["title"]["text"][:100],document['title'].get('body_index'))
        for section in sections:
            extent=section.get('body_range',[None,None])
            add_destination("section:" + section["text"], "observation.section_start", "section heading",extent[0])
            add_destination("section_end:" + section["text"], "observation.section_end", "end of section",
                            extent[1]-1 if extent[1] is not None else None)
        for p in paragraphs:
            add_destination(p["paragraph"], "observation.paragraph", p.get("text", "")[:140],p.get('body_index'))
        for value in literals:
            target = value.rstrip(". …")
            if complete:
                matched=next((p for p in document.get('literal_prefixes',[]) if p['text']==target),None)
                if matched:add_destination(target,"instruction.quoted_existing_prefix",None,matched['body_index'])
            elif target and sum(p.get("text", "").startswith(target) for p in paragraphs) == 1:
                add_destination(target, "instruction.quoted_existing_prefix",None)
    elif role in {"footnote_text", "endnote_anchor", "comment_anchor"}:
        key = {"footnote_text": "footnotes", "endnote_anchor": "endnotes", "comment_anchor": "comments"}[role]
        field = "text" if role == "footnote_text" else "anchor"
        for item in document.get(key, []):
            text = item.get(field, "")
            for value in literals:
                if value and value.strip()==text.strip():
                    add(value, "instruction.quoted_existing_" + field)
            if text:
                add(text, "observation." + key + "." + field)
    elif role == "section_number":
        known = {item['section']: item for item in document.get("document_sections", [])}
        for index in range(document.get("sections_count", 1)):
            entry = known.get(index, {})
            label = (entry.get("header", {}).get("text") or entry.get("footer", {}).get("text") or "")
            add(index, "observation.section_index",
                "header/footer text: " + label[:60] if label else None)
    elif role == "column":
        tables = document.get("tables", [])
        index = bound("table")
        chosen = tables[index] if type(index) is int and -len(tables) <= index < len(tables) else None
        if chosen:
            for i in range(chosen["columns"]):
                add(i, "observation.table_column")
    elif role in {"table", "row", "textbox"}:
        if role == "textbox":
            for item in document.get("textboxes", []):
                add(item["textbox"], "observation.textbox", item.get("text", "")[:80] + "; " + item.get("anchor", "")[:80])
        elif role == "table":
            tables = document.get("tables", [])
            minimum=schema.get('x-min-rows',0)
            if tables and tables[-1]['rows']>=minimum:
                add(-1, "observation.table_last", "last table")
            for item in tables:
                if item['rows']>=minimum:add(item["table"], "observation.table", str(item["rows"]) + " rows")
        else:
            tables = document.get("tables", [])
            index = bound("table")
            chosen = tables[index] if type(index) is int and -len(tables) <= index < len(tables) else None
            if chosen and chosen['rows']>=schema.get('x-min-rows',0):
                add(-1, "observation.row_last", "last row")
                for i in range(chosen["rows"]):
                    add(i, "observation.table_row")
    elif role in {"image_asset", "workbook_asset"}:
        accepted = {".xlsx", ".xlsm"} if role == "workbook_asset" else {".png", ".jpg", ".jpeg", ".gif", ".bmp", ".tiff", ".tif"}
        for key, value in (assets or {}).items():
            if Path(str(value)).suffix.lower() in accepted or Path(str(key)).suffix.lower() in accepted:
                add(str(key), "supplied_asset")
    elif role == "sheet":
        for sheet in document.get("asset_sheets", {}).get(bound("asset"), []):
            add(sheet, "supplied_asset.sheet")
    elif role == "size":
        if "default" in schema:
            add(schema["default"], "schema.default")
        for match in re.finditer(r"(?<![\w.])\d+(?:\.\d+)?(?![\w.])", instruction):
            add(float(match.group()), "instruction.number")
    elif role == "style_name":
        # The style catalogue is a paginated object so the outline stays small.
        for item in observation.get("items", []):
            if item.get("ref") == "styles":
                for name in item.get("names", []):
                    add(name, "observation.style")
                break
    elif role == "color":
        # Accept #RRGGBB or a bare six-digit token that contains a decimal digit;
        # ordinary words made only of hex letters are not colours.
        for match in re.finditer(r"#([0-9A-Fa-f]{6})\b|(?<![0-9A-Za-z#])"
                                 r"(?=[0-9A-Fa-f]{0,5}\d)[0-9A-Fa-f]{6}(?![0-9A-Za-z])",
                                 instruction):
            add((match.group(1) or match.group()).upper(), "instruction.color")
    else:
        raise DocumentError("Unknown DOCX semantic role: " + str(role))
    if len(values) > limit:
        raise DocumentError("DOCX candidate domain exceeds choice limit; inspect or narrow object scope")
    return values
