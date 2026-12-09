"""Read a funder's existing grant form and turn it into application fields."""
from __future__ import annotations

import json
import os
import re
import zipfile
from io import BytesIO
from xml.etree import ElementTree

from werkzeug.utils import secure_filename

from .funder_personalization_service import interest_choice_values

WORD_NS = '{http://schemas.openxmlformats.org/wordprocessingml/2006/main}'
FIELD_TYPES = ('short', 'long', 'number', 'date', 'choice', 'yesno')
MAX_FIELDS = 24
MAX_TEXT_CHARS = 40000
MONTHS = {
    'january': 1, 'february': 2, 'march': 3, 'april': 4, 'may': 5, 'june': 6,
    'july': 7, 'august': 8, 'september': 9, 'october': 10, 'november': 11, 'december': 12,
    'jan': 1, 'feb': 2, 'mar': 3, 'apr': 4, 'jun': 6, 'jul': 7, 'aug': 8,
    'sep': 9, 'sept': 9, 'oct': 10, 'nov': 11, 'dec': 12,
}
INTEREST_KEYWORDS = {
    'agriculture': ('agricultur', 'farm', 'crop', 'food system', 'livestock'),
    'education': ('education', 'school', 'student', 'classroom', 'teacher'),
    'healthcare': ('health', 'clinic', 'medical', 'hospital'),
    'water': ('water', 'sanitation', 'borehole', 'hygiene', 'wash'),
    'livelihood': ('livelihood', 'income', 'job', 'enterprise', 'employment'),
    'environment': ('environment', 'climate', 'conservation', 'tree planting'),
    'youth': ('youth', 'young people', 'adolescent'),
    'women': ('women', 'gender', 'girl'),
    'community': ('community development', 'community group'),
    'governance': ('governance', 'accountability', 'transparency'),
    'finance': ('financial system', 'microfinance', 'savings group'),
}
META_LINE = re.compile(
    r'^(award|amount|budget range|grant size|deadline|due date|closing date|regions?|counties|'
    r'where|who can apply|eligib|currency|application questions|questions|section\b|instructions)\b',
    re.I,
)
ALLOWED_EXTENSIONS = {
    '.pdf', '.doc', '.docx', '.txt', '.csv', '.xls', '.xlsx',
    '.jpg', '.jpeg', '.png', '.webp', '.heic', '.heif',
}


class GrantFormReadError(ValueError):
    """The uploaded grant form could not be read into application fields."""


def questions_from_post(form: dict) -> tuple[str, list]:
    """Return ('standard', [strings]) or ('uploaded', [field dicts])."""
    mode = 'uploaded' if str(form.get('application_mode') or '') == 'uploaded' else 'standard'
    if mode != 'uploaded':
        lines = [line.strip()[:300] for line in str(form.get('questions') or '').splitlines() if line.strip()]
        return 'standard', lines[:8]
    fields = fields_from_post(form)
    if not fields:
        raise GrantFormReadError(
            'Add at least one application field from the form, or remove the file and write the call yourself.'
        )
    return 'uploaded', fields


def fields_from_post(form: dict) -> list[dict]:
    labels = _as_posted_list(form.get('field_label'))
    if not labels and form.get('questions_payload'):
        return normalize_question_list(_load_payload(form.get('questions_payload')))
    types = _as_posted_list(form.get('field_type'))
    hints = _as_posted_list(form.get('field_hint'))
    options = _as_posted_list(form.get('field_options'))
    required = _as_posted_list(form.get('field_required'))
    keys = _as_posted_list(form.get('field_key'))
    items = []
    for index, label in enumerate(labels):
        items.append({
            'key': keys[index] if index < len(keys) else '',
            'label': label,
            'hint': hints[index] if index < len(hints) else '',
            'type': types[index] if index < len(types) else 'long',
            'required': (required[index] if index < len(required) else 'yes') != 'no',
            'options': _split_options(options[index] if index < len(options) else ''),
        })
    return normalize_question_list(items)


def normalize_question_list(items) -> list[dict]:
    if isinstance(items, str):
        items = _load_payload(items)
    if not isinstance(items, list):
        return []
    used = set()
    fields = []
    for item in items:
        field = normalize_question(item, used)
        if field:
            fields.append(field)
        if len(fields) >= MAX_FIELDS:
            break
    return fields


def normalize_question(item, used: set[str]) -> dict | None:
    if isinstance(item, str):
        item = {'label': item}
    if not isinstance(item, dict):
        return None
    label = re.sub(r'\s+', ' ', str(item.get('label') or '')).strip()
    label = re.sub(r'^\d{1,2}[\).\]]\s*', '', label).strip()
    if len(label) < 3:
        return None
    kind = str(item.get('type') or 'long').strip().lower()
    if kind not in FIELD_TYPES:
        kind = 'long'
    options = []
    if kind == 'choice':
        raw_options = item.get('options') if isinstance(item.get('options'), list) else _split_options(item.get('options'))
        for option in raw_options:
            text = re.sub(r'\s+', ' ', str(option or '')).strip()[:80]
            if text and text.lower() not in {option.lower() for option in options}:
                options.append(text)
            if len(options) >= 8:
                break
        if len(options) < 2:
            kind = 'short'
            options = []
    elif kind == 'yesno':
        options = ['Yes', 'No']
    hint = re.sub(r'\s+', ' ', str(item.get('hint') or '')).strip()[:400]
    required = item.get('required')
    if isinstance(required, str):
        required = required.strip().lower() not in {'no', 'false', '0', 'optional'}
    key = _keep_key(item.get('key'), used) or _question_key(label, len(used) + 1, used)
    return {
        'key': key,
        'label': label[:300],
        'hint': hint,
        'type': kind,
        'required': True if required is None else bool(required),
        'options': options,
        'min_length': _min_length(kind),
    }


def parse_grant_form_text(text: str, filename: str = '') -> dict:
    """Pull a grant call and its questions out of form text, without calling a model."""
    raw = str(text or '').replace('\r\n', '\n').replace('\r', '\n')
    lines = [_clean_line(line) for line in raw.split('\n')]
    lines = [line for line in lines if line]
    title = _title_from_lines(lines, filename)
    summary = _summary_from_lines(lines, title)
    eligibility = _labeled_value(raw, r'(?:who can apply|eligib\w*|applicants must)')
    regions = _split_places(_labeled_value(raw, r'(?:regions?|counties|geographic focus|location)'))
    amount_min, amount_max, currency = _amounts(raw)
    deadline = _deadline(raw)
    fields = _questions_from_lines(lines)
    if not summary:
        readable = os.path.splitext(os.path.basename(filename or 'your form'))[0].replace('_', ' ').replace('-', ' ').strip()
        summary = f'This call uses the application form in {readable or "the uploaded file"}. Organisations answer the questions taken from that form.'
    return {
        'title': title[:255],
        'summary': summary[:4000],
        'eligibility': eligibility[:2000],
        'amount_min': amount_min,
        'amount_max': amount_max,
        'currency': currency,
        'deadline': deadline,
        'regions': regions,
        'interest_areas': _interests(raw),
        'fields': fields,
        'parser': 'document',
    }


def read_grant_form_text(filename: str, file_bytes: bytes, *, max_pdf_pages: int = 12) -> tuple[str, list[dict]]:
    """Return extracted text and, when the file is a scan or photo, page images."""
    extension = os.path.splitext((filename or '').lower())[1]
    if extension == '.docx':
        return _docx_text(file_bytes), []
    if extension in {'.txt', '.csv'}:
        return file_bytes.decode('utf-8', errors='replace')[:MAX_TEXT_CHARS], []
    if extension == '.xlsx':
        return _office_xml_text(file_bytes), []
    if extension in {'.doc', '.xls'}:
        return _printable_strings(file_bytes), []
    if extension == '.pdf' or extension in {'.jpg', '.jpeg', '.png', '.webp', '.heic', '.heif'}:
        return _visual_document(filename, file_bytes, max_pdf_pages)
    raise GrantFormReadError('Use a PDF, Word document, spreadsheet, text file, or a photo of the form.')


def ingest_uploaded_grant_form(funder_user, uploaded) -> tuple[dict, dict]:
    """Store the file and return the parsed call plus the storage record."""
    from flask import current_app

    from .document_ingestion_service import DocumentIngestionError
    from .firebase_storage_service import store_supporting_file

    original = _display_filename(getattr(uploaded, 'filename', '') or 'grant-form')
    file_bytes = uploaded.read()
    if not file_bytes:
        raise GrantFormReadError('That file was empty.')
    if len(file_bytes) > 15 * 1024 * 1024:
        raise GrantFormReadError('That file is larger than 15 MB. Try a smaller PDF or Word file.')
    extension = os.path.splitext(original.lower())[1]
    if extension not in ALLOWED_EXTENSIONS:
        raise GrantFormReadError('Use a PDF, Word document, spreadsheet, text file, or a photo of the form.')

    try:
        text, images = read_grant_form_text(
            original,
            file_bytes,
            max_pdf_pages=int(current_app.config.get('GRANT_FORM_MAX_PAGES') or 12),
        )
    except DocumentIngestionError as exc:
        raise GrantFormReadError(str(exc)) from exc
    except GrantFormReadError:
        raise
    except Exception as exc:
        raise GrantFormReadError('That file could not be opened. Try a PDF or Word document.') from exc

    draft = parse_grant_form_text(text, original) if text.strip() else _empty_form(original)
    parsed = refine_grant_form(text, draft, images) or draft
    if not parsed.get('fields'):
        if images and not text.strip():
            raise GrantFormReadError(
                'This looks like a scan or photo, and the questions could not be read. Upload a Word file or a PDF with selectable text.'
            )
        raise GrantFormReadError(
            'No application questions were found in that file. Try a clearer copy, or type the call below.'
        )
    stored = store_supporting_file(
        cbo_id=funder_user.id,
        filename=secure_filename(original) or 'grant-form',
        file_bytes=file_bytes,
        mime_type=_mime_for(original),
        object_prefix='grant_form_uploads',
        local_upload_dir=current_app.config.get('GRANT_FORM_UPLOAD_DIR'),
    )
    stored['filename'] = original
    parsed['form_filename'] = original
    return parsed, stored


def owned_form_storage(user_id: int, raw) -> dict:
    """Accept a storage record only when it points at this funder's upload."""
    try:
        stored = json.loads(raw or '{}') if not isinstance(raw, dict) else raw
    except (TypeError, ValueError):
        return {}
    if not isinstance(stored, dict):
        return {}
    blob = ' '.join(str(stored.get(key) or '') for key in ('stored_path', 'storage_object_path')).replace('\\', '/')
    if f'grant_form_uploads/cbo-{int(user_id)}/' not in blob:
        return {}
    return {
        'storage_backend': str(stored.get('storage_backend') or 'local')[:20],
        'stored_path': str(stored.get('stored_path') or '')[:500],
        'storage_bucket': str(stored.get('storage_bucket') or '')[:200],
        'storage_object_path': str(stored.get('storage_object_path') or '')[:500],
    }


def refine_grant_form(text: str, draft: dict, images: list[dict] | None = None) -> dict | None:
    """Ask Gemini to read the form. The document reading stands in when the model is unavailable."""
    from flask import current_app

    api_key = str(current_app.config.get('GEMINI_API_KEY') or '').strip()
    pages = [page for page in (images or []) if page.get('image_bytes')][:4]
    if not api_key or (not str(text or '').strip() and not pages):
        return None
    try:
        from google import genai
        from google.genai import types

        from .google_search_service import gemini_http_options, without_local_proxies

        parts = [types.Part.from_text(text=_parser_prompt(text, draft))]
        for page in pages:
            mime = str(page.get('mime_type') or 'image/png')
            if mime.startswith('image/'):
                parts.append(types.Part.from_bytes(data=page['image_bytes'], mime_type=mime))
        client = genai.Client(api_key=api_key, http_options=gemini_http_options())
        model = str(current_app.config.get('NARRATIVE_DOCUMENT_MODEL') or 'gemini-3.8-flash')
        with without_local_proxies():
            response = client.models.generate_content(
                model=model,
                contents=parts,
                config=types.GenerateContentConfig(temperature=0.1, response_mime_type='application/json'),
            )
        parsed = _load_payload(getattr(response, 'text', '') or '')
    except Exception:
        current_app.logger.exception('Grant form parsing failed')
        return None
    if not isinstance(parsed, dict):
        return None
    return _merge_model_parse(parsed, draft)


def public_parse(parsed: dict) -> dict:
    """JSON the funder page can use to fill the call form."""
    amount_min = parsed.get('amount_min')
    amount_max = parsed.get('amount_max')
    return {
        'title': parsed.get('title') or '',
        'summary': parsed.get('summary') or '',
        'eligibility': parsed.get('eligibility') or '',
        'amount_min': _amount_input(amount_min),
        'amount_max': _amount_input(amount_max),
        'currency': parsed.get('currency') or 'KES',
        'deadline': parsed.get('deadline') or '',
        'regions': ', '.join(parsed.get('regions') or []),
        'interest_areas': list(parsed.get('interest_areas') or []),
        'fields': [
            {
                'key': field['key'],
                'label': field['label'],
                'hint': field.get('hint') or '',
                'type': field.get('type') or 'long',
                'required': bool(field.get('required', True)),
                'options': list(field.get('options') or []),
            }
            for field in parsed.get('fields') or []
        ],
        'parser': parsed.get('parser') or 'document',
        'form_filename': parsed.get('form_filename') or '',
    }


def _merge_model_parse(model: dict, draft: dict) -> dict:
    fields = normalize_question_list(model.get('fields') or [])
    merged = dict(draft)
    for key in ('title', 'summary', 'eligibility', 'currency', 'deadline'):
        value = str(model.get(key) or '').strip()
        if value:
            merged[key] = value[:4000 if key == 'summary' else 2000 if key == 'eligibility' else 255]
    if model.get('amount_min') not in (None, ''):
        merged['amount_min'] = _number(model.get('amount_min'))
    if model.get('amount_max') not in (None, ''):
        merged['amount_max'] = _number(model.get('amount_max'))
    regions = model.get('regions')
    if isinstance(regions, list) and any(str(item).strip() for item in regions):
        merged['regions'] = [str(item).strip()[:80] for item in regions if str(item).strip()][:12]
    allowed = set(interest_choice_values())
    interests = [item for item in (model.get('interest_areas') or []) if item in allowed]
    if interests:
        merged['interest_areas'] = interests
    if fields:
        merged['fields'] = fields
        merged['parser'] = 'gemini'
    currency = str(merged.get('currency') or 'KES').upper()
    merged['currency'] = 'KES' if currency in {'KSH', 'KSHS'} else currency if currency in {'KES', 'USD', 'EUR', 'GBP'} else 'KES'
    if merged.get('amount_min') and merged.get('amount_max') and merged['amount_min'] > merged['amount_max']:
        merged['amount_min'], merged['amount_max'] = merged['amount_max'], merged['amount_min']
    deadline = str(merged.get('deadline') or '')
    merged['deadline'] = deadline if re.match(r'^20\d{2}-\d{2}-\d{2}$', deadline) else (draft.get('deadline') or '')
    return merged


def _parser_prompt(text: str, draft: dict) -> str:
    allowed = ', '.join(interest_choice_values())
    body = str(text or '').strip()[:MAX_TEXT_CHARS]
    return f"""You read a funder's existing grant application form and turn it into fields an applicant will fill out online.

Return JSON only with this shape:
{{
  "title": "grant programme title",
  "summary": "what the grant funds, 1-3 sentences copied from the form",
  "eligibility": "who can apply",
  "amount_min": null,
  "amount_max": null,
  "currency": "KES",
  "deadline": "",
  "regions": [],
  "interest_areas": [],
  "fields": [
    {{"label": "question as written", "hint": "", "type": "long", "required": true, "options": []}}
  ]
}}

Rules:
- Copy every question, blank, and prompt the applicant is asked to complete.
- Do not invent questions, amounts, places, or dates that are not on the form.
- Skip letterhead, page numbers, and instructions that are not an applicant question.
- type is short for a name, phone, email, or one line; long for a paragraph; number for a count or money figure; date for a date; yesno for yes or no; choice when the form lists fixed options.
- options is only for choice, using the choices written on the form.
- amount_min and amount_max are numbers. Use null when the form does not state them. "Up to X" sets amount_max only.
- deadline is YYYY-MM-DD or empty. Do not guess a year.
- interest_areas may only contain: {allowed}
- A first reading of the text is below. Prefer the form itself when they disagree.

First reading:
{json.dumps({key: draft.get(key) for key in ('title', 'summary', 'eligibility', 'amount_min', 'amount_max', 'currency', 'deadline', 'regions')}, ensure_ascii=False)}

Form text:
{body or '(no text layer; read the attached pages)'}
"""


def _empty_form(filename: str) -> dict:
    parsed = parse_grant_form_text('', filename)
    parsed['fields'] = []
    parsed['summary'] = ''
    return parsed


def _title_from_lines(lines: list[str], filename: str) -> str:
    head = lines[:8]
    for line in head:
        if META_LINE.match(line) or _is_question_line(line):
            continue
        if re.search(r'\b20\d{2}\b', line) and len(line) <= 120:
            return line
    for line in head:
        if not META_LINE.match(line) and not _is_question_line(line) and 4 <= len(line) <= 120:
            return line
    stem = os.path.splitext(os.path.basename(filename or ''))[0].replace('_', ' ').replace('-', ' ').strip()
    return stem[:255] or 'Grant call'


def _summary_from_lines(lines: list[str], title: str) -> str:
    for line in lines:
        if line == title or META_LINE.match(line) or _is_question_line(line):
            continue
        if len(line) >= 40:
            return line
    return ''


def _labeled_value(text: str, label_pattern: str) -> str:
    match = re.search(label_pattern + r'\s*[:\-–]\s*(.+)', text, re.I)
    if not match:
        return ''
    return _clean_line(match.group(1))[:2000]


def _split_places(value: str) -> list[str]:
    places = []
    for part in re.split(r'[,;/]|\band\b', value):
        text = part.strip(' .')
        if text and text.lower() not in {item.lower() for item in places}:
            places.append(text[:80])
    return places[:12]


def _amounts(text: str) -> tuple[float | None, float | None, str]:
    currency = 'KES'
    if re.search(r'\bUSD\b|\$', text):
        currency = 'USD'
    elif re.search(r'\bEUR\b|€', text):
        currency = 'EUR'
    elif re.search(r'\bGBP\b|£', text):
        currency = 'GBP'
    elif re.search(r'\bK(?:ES|SH|Shs)\b', text):
        currency = 'KES'
    window = text
    focus = re.search(
        r'(?:award|amount|grant size|budget|funding)[^\n]{0,80}',
        text,
        re.I,
    )
    if focus:
        start = max(0, focus.start() - 20)
        window = text[start:focus.end() + 80]
    numbers = [_number(match) for match in re.findall(r'\d{1,3}(?:[,\s]\d{3})+|\d{4,}', window)]
    numbers = [number for number in numbers if number and number >= 100]
    if re.search(r'\bup to\b', window, re.I) and numbers:
        return None, numbers[0], currency
    if len(numbers) >= 2:
        low, high = sorted(numbers[:2])
        return low, high, currency
    if numbers:
        return None, numbers[0], currency
    return None, None, currency


def _deadline(text: str) -> str:
    focus = text
    match = re.search(r'(?:deadline|due date|closing date|closes|close[sd]? on)\s*[:\-–]?\s*([^\n]{0,40})', text, re.I)
    if match:
        focus = match.group(1)
    iso = re.search(r'\b(20\d{2})-(\d{2})-(\d{2})\b', focus)
    if iso:
        return _iso(int(iso.group(1)), int(iso.group(2)), int(iso.group(3)))
    named = re.search(
        r'\b(\d{1,2})(?:st|nd|rd|th)?\s+([A-Za-z]{3,9})\s+(20\d{2})\b',
        focus,
    )
    if named and named.group(2).lower() in MONTHS:
        return _iso(int(named.group(3)), MONTHS[named.group(2).lower()], int(named.group(1)))
    named = re.search(r'\b([A-Za-z]{3,9})\s+(\d{1,2})(?:st|nd|rd|th)?\,?\s+(20\d{2})\b', focus)
    if named and named.group(1).lower() in MONTHS:
        return _iso(int(named.group(3)), MONTHS[named.group(1).lower()], int(named.group(2)))
    slash = re.search(r'\b(\d{1,2})[./](\d{1,2})[./](20\d{2})\b', focus)
    if slash:
        first, second, year = int(slash.group(1)), int(slash.group(2)), int(slash.group(3))
        if first > 12:
            return _iso(year, second, first)
        if second > 12:
            return _iso(year, first, second)
        return _iso(year, second, first)
    return ''


def _questions_from_lines(lines: list[str]) -> list[dict]:
    raw_questions = []
    for line in lines:
        if not _is_question_line(line):
            continue
        label = re.sub(r'^\d{1,2}[\).\]]\s*', '', line).strip()
        kind, label, options = _classify_question(label)
        if len(label) < 3:
            continue
        raw_questions.append({
            'label': label,
            'type': kind,
            'required': '(optional)' not in line.lower(),
            'options': options,
        })
    return normalize_question_list(raw_questions)


def _is_question_line(line: str) -> bool:
    if META_LINE.match(line):
        return False
    if line.endswith('?'):
        return True
    if re.match(r'^\d{1,2}[\).\]]\s+\S', line):
        return True
    return bool(re.match(r'^(please\s+)?(describe|explain|list|provide|state|outline)\b', line, re.I))


def _classify_question(label: str) -> tuple[str, str, list[str]]:
    yes_no = re.search(r'\s*(?:[:\-–]\s*)?(?:yes\s*/\s*no|yes or no)\s*\.?\s*$', label, re.I)
    if yes_no:
        return 'yesno', label[:yes_no.start()].rstrip(' :-–'), []
    tail = ''
    question = label
    split = re.search(r'\?\s*(\S.+\S)\s*$', label)
    if split and '/' in split.group(1):
        tail = split.group(1)
        question = label[:split.start() + 1].strip()
    elif label.count('/') >= 1 and re.search(r'\b(which|select|choose)\b', label, re.I):
        pieces = [part.strip() for part in label.split('/')]
        if len(pieces) >= 2:
            head, _, option_start = pieces[0].rpartition(' ')
            if head:
                tail = ' / '.join([option_start, *pieces[1:]])
                question = head.strip()
    options = [part.strip(' .') for part in re.split(r'\s*/\s*', tail) if part.strip(' .')]
    if 2 <= len(options) <= 8 and all(2 <= len(part) <= 40 for part in options):
        if {part.lower() for part in options} <= {'yes', 'no'}:
            return 'yesno', question.rstrip(' ?'), []
        return 'choice', question, options
    low = question.lower()
    if re.search(r'\bhow many\b|\bnumber of\b|\bhow much\b', low):
        return 'number', question, []
    if re.search(r'\b(date|deadline|when will|what date)\b', low):
        return 'date', question, []
    if re.search(r'\b(describe|explain|how will|outline|tell us)\b', low) or len(question) > 110:
        return 'long', question, []
    return 'short', question, []


def _interests(text: str) -> list[str]:
    lowered = text.lower()
    found = []
    allowed = set(interest_choice_values())
    for key, words in INTEREST_KEYWORDS.items():
        if key in allowed and any(word in lowered for word in words):
            found.append(key)
    return found


def _visual_document(filename: str, file_bytes: bytes, max_pdf_pages: int) -> tuple[str, list[dict]]:
    from .document_ingestion_service import extract_pdf_text_pages, prepare_document_bytes

    extension = os.path.splitext(filename.lower())[1]
    if extension == '.pdf':
        text = '\n\n'.join(page for page in extract_pdf_text_pages(file_bytes, max_pdf_pages) if page.strip())
        if text.strip():
            return text[:MAX_TEXT_CHARS], []
    prepared = prepare_document_bytes(filename, _mime_for(filename), file_bytes, max_pdf_pages=max_pdf_pages)
    text = '\n\n'.join(page for page in prepared.get('text_pages') or [] if str(page).strip())
    images = prepared.get('pages') or []
    if text.strip():
        return text[:MAX_TEXT_CHARS], []
    return '', images[:4]


def _docx_text(file_bytes: bytes) -> str:
    try:
        with zipfile.ZipFile(BytesIO(file_bytes)) as archive:
            xml = archive.read('word/document.xml')
    except (KeyError, zipfile.BadZipFile) as exc:
        raise GrantFormReadError('That Word file could not be opened.') from exc
    try:
        root = ElementTree.fromstring(xml)
    except ElementTree.ParseError as exc:
        raise GrantFormReadError('That Word file could not be read.') from exc
    paragraphs = []
    for paragraph in root.iter(WORD_NS + 'p'):
        text = ''.join(node.text or '' for node in paragraph.iter(WORD_NS + 't')).strip()
        if text:
            paragraphs.append(text)
    return '\n'.join(paragraphs)[:MAX_TEXT_CHARS]


def _office_xml_text(file_bytes: bytes) -> str:
    try:
        with zipfile.ZipFile(BytesIO(file_bytes)) as archive:
            chunks = []
            for name in archive.namelist():
                if name.endswith('.xml'):
                    chunks.append(archive.read(name).decode('utf-8', errors='replace'))
    except zipfile.BadZipFile as exc:
        raise GrantFormReadError('That spreadsheet could not be opened.') from exc
    text = re.sub(r'<[^>]+>', '\n', '\n'.join(chunks))
    lines = [_clean_line(line) for line in text.split('\n')]
    return '\n'.join(line for line in lines if line)[:MAX_TEXT_CHARS]


def _printable_strings(file_bytes: bytes) -> str:
    text = file_bytes.decode('latin-1', errors='ignore')
    pieces = re.findall(r'[A-Za-z0-9][A-Za-z0-9 ,.&\'’/:?\-]{3,}', text)
    return '\n'.join(pieces)[:MAX_TEXT_CHARS]


def _question_key(label: str, index: int, used: set[str]) -> str:
    slug = re.sub(r'[^a-z0-9]+', '_', label.lower()).strip('_')[:36] or f'item_{index}'
    key = f'field_{slug}'[:48]
    number = 2
    while key in used:
        suffix = f'_{number}'
        key = f'field_{slug}'[:48 - len(suffix)] + suffix
        number += 1
    used.add(key)
    return key


def _keep_key(raw, used: set[str]) -> str:
    key = str(raw or '').strip().lower()
    if not re.match(r'^(field_[a-z0-9_]+|funder_\d+)$', key) or key in used:
        return ''
    used.add(key)
    return key


def _min_length(kind: str) -> int:
    if kind == 'long':
        return 20
    if kind == 'short':
        return 2
    return 1


def _as_posted_list(value) -> list[str]:
    if value is None:
        return []
    if isinstance(value, (list, tuple)):
        return [str(item or '') for item in value]
    return [str(value)]


def _split_options(value) -> list[str]:
    if isinstance(value, list):
        return [str(item) for item in value]
    return [part.strip() for part in re.split(r'[,;/|]', str(value or '')) if part.strip()]


def _load_payload(raw):
    if isinstance(raw, (dict, list)):
        return raw
    text = str(raw or '').strip()
    start = text.find('{')
    list_start = text.find('[')
    if list_start >= 0 and (start < 0 or list_start < start):
        start = list_start
    end = max(text.rfind('}'), text.rfind(']'))
    if start < 0 or end <= start:
        return []
    try:
        return json.loads(text[start:end + 1])
    except (TypeError, ValueError):
        return []


def _number(raw) -> float | None:
    text = re.sub(r'[,\s]', '', str(raw or ''))
    if not text:
        return None
    try:
        return float(text)
    except ValueError:
        return None


def _amount_input(value) -> str:
    if value in (None, ''):
        return ''
    number = float(value)
    if number.is_integer():
        return f'{int(number):,}'
    return f'{number:,.2f}'


def _iso(year: int, month: int, day: int) -> str:
    if not (1 <= month <= 12 and 1 <= day <= 31):
        return ''
    return f'{year:04d}-{month:02d}-{day:02d}'


def _clean_line(line: str) -> str:
    return re.sub(r'\s+', ' ', str(line or '')).strip()


def _display_filename(filename: str) -> str:
    name = os.path.basename(str(filename or '')).replace('\x00', '').strip()
    return name[:180] or 'grant-form'


def _mime_for(filename: str) -> str:
    return {
        '.pdf': 'application/pdf',
        '.txt': 'text/plain',
        '.csv': 'text/csv',
        '.doc': 'application/msword',
        '.docx': 'application/vnd.openxmlformats-officedocument.wordprocessingml.document',
        '.xls': 'application/vnd.ms-excel',
        '.xlsx': 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
        '.jpg': 'image/jpeg',
        '.jpeg': 'image/jpeg',
        '.png': 'image/png',
        '.webp': 'image/webp',
        '.heic': 'image/heic',
        '.heif': 'image/heif',
    }.get(os.path.splitext(filename.lower())[1], 'application/octet-stream')
