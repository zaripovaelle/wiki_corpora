import json
import re
import html
!pip install mwparserfromhell -q
import mwparserfromhell as mw
from collections import Counter
from fnmatch import fnmatch
from mwparserfromhell.nodes import Text

data = []
skipped = 0

with open('articles_raw_1000.jsonl', 'r', encoding='utf-8') as f:
   for line in f:
     line = line.strip()
     if not line:
        continue
     try:
        data.append(json.loads(line))
     except json.JSONDecodeError as e:
        skipped += 1
        print(f'Пропущена строка: {e}')

print(f'Загружено: {len(data)}, пропущено: {skipped}.')

required = ('page_id', 'title', 'text', 'revision_timestamp')
missing = Counter()

for article in data:
    missing.update(k for k in required if k not in article)

for k in required:
    print(f'Отсутствует {k!r}: {missing[k]}.')

empty = Counter()
for article in data:
    for k in required:
        v = article.get(k)

        if v is None or (isinstance(v, str) and not v.strip()):
            empty[k] += 1

for k in required:
    print(f'Пустое значение {k!r}: {empty[k]}.')

id_counts = Counter(a.get('page_id') for a in data)
dup_ids = {k: c for k, c in id_counts.items() if c > 1}

print(f'Всего статей: {len(data)}.')
print(f'Уникальных page_id: {len(id_counts)}.')
print(f'Повторяющихся page_id: {len(dup_ids)}.')

title_counts = Counter(a.get('title') for a in data)
dup_titles = {k: c for k, c in title_counts.items() if c > 1}

print(f'Уникальных title: {len(title_counts)}.')
print(f'Повторяющихся title: {len(dup_titles)}.')

text_counts = Counter(a.get('text') for a in data)
dup_texts = {t: c for t, c in text_counts.items() if c > 1}

print(f'Групп одинаковых текстов: {len(dup_texts)}.')

parsed = []
parse_failures = []

for a in data:
    raw = a.get('text')
    title = a.get('title')

    try:
        parsed.append((a, mw.parse(raw)))
    except Exception as e:
        parse_failures.append((a.get('page_id'), title, type(e).__name__, str(e)))

print(f'Всего статей: {len(data)}.')
print(f'Распарсилось: {len(parsed)}.')
print(f'Не распарсилось: {len(parse_failures)}.')

if parse_failures:
    print('\nПервые 10 проблем:')
    for p_id, title, ename, emsg in parse_failures[:10]:
        print(f' {p_id} | {title!r} | {ename}: {emsg}.')

node_total = Counter()

for a, w in parsed:
    for node in w.filter():
        o = type(node).__name__
        if o == 'Text':
            continue
        node_total[o] += 1

print(f'{'Узел:':<15} {'Всего:':>10}')
print('-' * 27)
for o, n in node_total.most_common():
    print(f'{o:15} {n:10}')

html_tags = Counter()

for a, w in parsed:
    for t in w.filter_tags(recursive=True):
            html_tags[(t.tag).strip().lower()] += 1

print('HTML-теги:')
for name, n in html_tags.most_common():
    print(f'  {name:20} {n}')

prefixes = Counter()
examples = {}
no_prefix = 0

for a, w in parsed:
    for wl in w.filter_wikilinks():
        title = wl.title.strip()

        if title.startswith(':'):
            key = ':' + title.lstrip(':').split(':', 1)[0].strip().lower()

        elif ':' in title:
            key = title.split(':', 1)[0].strip().lower()

        else:
            no_prefix += 1
            continue
        prefixes[key] += 1
        examples.setdefault(key, str(wl)[:150])

print(f'Ссылок без префикса: {no_prefix}.')
print(f'Ссылок с префиксом:  {sum(prefixes.values())}.')
print(f'Разных префиксов:    {len(prefixes)}.\n')

total = no_prefix + sum(prefixes.values())

print(f'Ссылки без префикса: {no_prefix / total * 100:.2f}%.')
print(f'Ссылки с префиксом: {sum(prefixes.values()) / total * 100:.2f}%.')

for p, c in prefixes.most_common():
    print(f'{c:>6}  {p[:20]:<20} {examples[p]!r}')

tpl_names = Counter()
tpl_articles = Counter()
tpl_examples = {}
tpl_total = 0

for a, w in parsed:
    seen = set()
    for tpl in w.filter_templates():
        name = tpl.name.strip().lower()
        tpl_names[name] += 1
        tpl_total += 1
        seen.add(name)

        tpl_examples.setdefault(name, str(tpl)[:120])
    for name in seen:
        tpl_articles[name] += 1

print(f'Всего шаблонов:     {tpl_total}.')
print(f'Уникальных имён:    {len(tpl_names)}.\n')

print(f'{'шаблон':30} {'статей':>7} {'всего':>8}')
print('-' * 47)
for name, cnt in tpl_names.most_common(50):
    print(f'{name:30} {tpl_articles[name]:7d} {cnt:8d}')

for name, count in tpl_names.most_common(30):
    print(f"\n{'=' * 60}")
    print(f"ШАБЛОН: {name} | ВХОЖДЕНИЙ: {count}")

    example = tpl_examples.get(name, '')
    print("Пример:")
    print(example)

    templates = mw.parse(example).filter_templates()

    if templates:
        print("Параметры:")
        for p in templates[0].params:
            print(f"  {str(p.name).strip()} = {str(p.value).strip()[:200]}")

entities = Counter()
articles_with_entities = 0

for a, w in parsed:
    e_list = w.filter_html_entities()
    if e_list:
        articles_with_entities += 1
    for ent in e_list:
        entities[str(ent)] += 1

print(f'Статей с сущностями: {articles_with_entities}.')
print(f'Всего сущностей:     {sum(entities.values())}.\n')
print('Все сущности:')
for name, cnt in entities.most_common():
    print(f'  {cnt:>5}  {name}')

wiki_tables = 0
html_tables = 0
articles_with_wiki = 0
articles_with_html = 0

with open('articles_raw_1000.jsonl', 'r', encoding='utf-8') as f:
    for line in f:
        article = json.loads(line)
        text = article['text']

        wiki_count = len(re.findall(r'\{\|', text))
        html_count = len(re.findall(r'<table\b', text, re.IGNORECASE))

        wiki_tables += wiki_count
        html_tables += html_count

        if wiki_count:
            articles_with_wiki += 1
        if html_count:
            articles_with_html += 1

print(f'Wiki-таблиц: {wiki_tables}.')
print(f'HTML-таблиц: {html_tables}.')
print(f'Статей с Wiki-таблицами: {articles_with_wiki}.')
print(f'Статей с HTML-таблицами: {articles_with_html}.')
