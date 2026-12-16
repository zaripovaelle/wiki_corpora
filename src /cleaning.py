import json
import re
import html
import statistics as stat
!pip install mwparserfromhell -q
import mwparserfromhell as mw
from collections import Counter
from fnmatch import fnmatch
from mwparserfromhell.nodes import Text

data = []

with open('articles_raw_1000.jsonl', 'r', encoding='utf-8') as f:
   for line in f:
     line = line.strip()
     if line:
        data.append(json.loads(line))

def _wiki_cell(s):

    head, bar, tail = s.partition('|')
    if bar and (not head.strip() or '=' in head):
        s = tail
    return ' '.join(s.split())

def convert_wiki_tables(text):
    out, row, inside = [], [], False

    def flush():
        nonlocal row
        if row: out.append(' | '.join(row))
        row = []
    for line in text.split('\n'):
        s = line.strip()

        if s.startswith('{|'):  inside = True; out.append(''); continue
        if not inside:          out.append(line); continue
        if s.startswith('|}'):  flush(); inside = False; out.append(''); continue
        if s.startswith('|-'):  flush(); continue
        if s.startswith('|+'):  flush(); row = [_wiki_cell(s[2:])]; flush(); continue
        if s[:1] in '|!':
            row += list(map(_wiki_cell, re.split(r'!!|\|\|', s[1:])))
    return '\n'.join(out)

_INNER = re.compile(r'<table\b(?:(?!<table\b).)*?(?:</table>|\Z)', re.I | re.S)
_BLOCK = '\ue000'

def _html_cell(c):
    c = html.unescape(re.sub(r'<br\s*/?>', ' ', c, flags=re.I)).replace('\xa0', ' ')
    c = re.sub(r'<[^>]+>', ' ', c)
    if _BLOCK in c:
        return '\n'.join(' '.join(l.split()) for l in c.split('\n') if l.strip())
    return ' '.join(c.split())

def _html_table(m):
    body, lines = m.group(0), []
    cap = re.search(r'<caption\b[^>]*>(.*?)</caption>', body, re.I | re.S)
    if cap:
        lines.append(_html_cell(cap.group(1)))
    for r in re.split(r'<tr\b[^>]*>', body, flags=re.I)[1:]:
        cells = [_html_cell(c) for c in re.split(r'<t[dh]\b[^>]*>', r, flags=re.I)[1:]]
        if any(_BLOCK in c for c in cells):
            lines += [c for c in cells if c.strip()]
        elif any(cells):
            lines.append(' | '.join(cells))
    return '\n' + _BLOCK + '\n' + '\n'.join(lines) + '\n'

def convert_html_tables(text):
    while True:
        new = _INNER.sub(_html_table, text)
        if new == text:
            break
        text = new
    return text.replace(_BLOCK, '')

def convert_all_tables(text):
    return convert_html_tables(convert_wiki_tables(text))

def remove_external_links(parsed):
    for link in list(parsed.filter_external_links()):
        if link.brackets and link.title:
            continue
        try: parsed.remove(link)
        except ValueError: pass
    return parsed

def remove_comments(parsed):
    for c in list(parsed.filter_comments()):
        try:
            parsed.remove(c)
        except ValueError:
            pass
    return parsed

def clean_html_tags(text):
    parsed = mw.parse(text)

    remove_tags = {'ref', 'gallery', 'timeline', 'references'}

    linebreak_tags = {'br', 'hr'}

    for tag in reversed(list(parsed.filter_tags(recursive=True))):
        name = str(tag.tag).strip().lower()

        if name in remove_tags:
            parsed.remove(tag)

        elif name in linebreak_tags:
            parsed.replace(tag, '\n')

    return str(parsed)

KEEP_TEMPLATES = ['lang-*', 'lang', 'не переведено', 'iw', 'флагификация',
                  'flagcountry', 'nts', 'bt','comment', 'население',
                  'coord-simple', 'coord', 'медаль', 'вфильме',
                  'спортсменои флаг', 'ф1т', 'гандболм', 'книга']

def template_text(tmpl):
    name = re.sub(r'\s+', ' ', str(tmpl.name).strip().lower().replace('_', ' '))

    if any(fnmatch(name, pattern) for pattern in KEEP_TEMPLATES):
        return ' '.join(str(p.value).strip()
                        for p in tmpl.params
                        if str(p.value).strip())

    return ''

def process_templates(parsed):
    while True:
        tpls = list(parsed.filter_templates(recursive=True))

        if not tpls:
            break

        changed = False

        for t in reversed(tpls):
            try:
                parsed.replace(t, template_text(t))
                changed = True
            except ValueError:
                continue

        if not changed:
            break

    return parsed

def mark_headings(parsed):

    for heading in list(parsed.filter_headings()):

        level = heading.level

        title = heading.title.strip_code(normalize=False, collapse=False).strip()

        markdown_heading = (f'\n\n{'#' * level} {title}\n\n')

        parsed.replace(heading, Text(markdown_heading))

    return parsed

SERVICE_PREFIXES = ('файл:', 'file:', 'изображение:', 'image:',
                    'категория:', 'category:', 'шаблон:', 'template:',
                    'википедия:', 'wikipedia:', 'обсуждение:', 'talk:',
                    'служебная:', 'special:', 'портал:', 'portal:',
                    'проект:', 'project:', 'участник:', 'user:',)

INTERWIKI = {'w', 'n', 's', 'q', 'b', 'v', 'species', 'mw',
             'wikia', 'wikisource', 'commons', 'meta', 'wikt'}

INTERLANG = re.compile(r'^[a-z]{2,3}(?:-[a-z]+)?:\S')

def process_service_links(parsed):

    for link in list(parsed.filter_wikilinks()):
        title = str(link.title).strip()
        title_lower = title.lower().lstrip(':')
        prefix = title_lower.split(':', 1)[0] if ':' in title_lower else ''

        if not title.startswith(':') and title_lower.startswith(SERVICE_PREFIXES):
            try:
                parsed.remove(link)
            except ValueError:
                pass
            continue

        if not title.startswith(':') and (prefix in INTERWIKI or INTERLANG.match(title_lower)):
            if link.text is not None and str(link.text).strip():
                replacement = str(link.text).strip()
            else:
                replacement = ''

        elif link.text is not None and str(link.text).strip():
            replacement = str(link.text).strip()
        else:
            replacement = title.lstrip(':').split('#', 1)[0]
            replacement = replacement.replace('_', ' ').strip()

            if link.text is not None:
                replacement = re.sub(r'\s*\([^()]*\)\s*$', '', replacement)
                replacement = replacement.split(',', 1)[0].strip()

        try:
            parsed.replace(link, replacement)
        except ValueError:
            pass

    return parsed

def replace_html_entities(text: str) -> str:
    return html.unescape(text)

def normalize_text(text):
    text = text.replace('\xa0', ' ')
    text = re.sub(r'[ \t]+', ' ', text)
    text = re.sub(r' *\n *', '\n', text)
    text = re.sub(r'\n{3,}', '\n\n', text)

    return text.strip()

def clean_wikitext(raw: str) -> str:
    if not isinstance(raw, str) or not raw.strip():
        return ''

    text = convert_all_tables(raw)
    text = clean_html_tags(text)
    parsed = mw.parse(text)

    parsed = remove_external_links(parsed)
    parsed = remove_comments(parsed)
    parsed = process_templates(parsed)
    parsed = process_service_links(parsed)
    parsed = mark_headings(parsed)

    clean = parsed.strip_code(normalize=False, collapse=False)

    clean = replace_html_entities(clean)
    clean = normalize_text(clean)

    return clean

OUTPUT = 'articles_cleaned.jsonl'
errors = 0

with open(OUTPUT, 'w', encoding='utf-8') as fout:
    for a in data:
        try:
            out = {'page_id': a.get('page_id'),
                   'title':   a.get('title'),
                   'text':    clean_wikitext(a.get('text', '')),
                   'revision_timestamp': a.get('revision_timestamp'),}

            fout.write(json.dumps(out, ensure_ascii=False) + '\n')
        except Exception as e:
            errors += 1
            if errors <= 5:
                print(f'Ошибка в {a.get('page_id')}: {type(e).__name__}: {e}')

print(f'Записано: {len(data) - errors}, ошибок: {errors}.')

INPUT = 'articles_cleaned.jsonl'

with open(INPUT, encoding="utf-8") as f:
    cleaned = [json.loads(line) for line in f if line.strip()]

print(f'Записей:            {len(cleaned)}.')
print(f'Пустых text:        {sum(1 for r in cleaned if not r['text'].strip())}.')

checks = {'{{': 0, '}}': 0, '[[': 0, ']]': 0,
          '<ref': 0, '<!--': 0, '&nbsp;': 0, '<table': 0,
          '==': 0,}

for r in cleaned:
    text = r['text']
    for pattern in checks:
        if pattern in text:
            checks[pattern] += 1

print('Статей с остатками разметки:')
for pattern, count in checks.items():
    print(f' {pattern!r:12} {count}.')

missing_id = sum(1 for r in cleaned if not r.get('page_id'))
missing_title = sum(1 for r in cleaned if not r.get('title'))

print(f'Без page_id:  {missing_id}.')
print(f'Без title:    {missing_title}.')

import statistics as stat

lengths = [len(r['text']) for r in cleaned]

print(f'Min:    {min(lengths)}.')
print(f'Median: {stat.median(lengths)}.')
print(f'Mean:   {stat.mean(lengths):.0f}.')
print(f'Max:    {max(lengths)}.')
print(f'Короче 200: {sum(1 for l in lengths if l < 200)}.')
print(f'Короче 500: {sum(1 for l in lengths if l < 500)}.')
