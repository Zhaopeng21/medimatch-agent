"""Match local Drugs.com names to PHARMAC and Medsafe snapshots, offline.

Evidence association only: no clinical eligibility or product classification is inferred.
"""
import argparse
import csv
import hashlib
import html
import json
import re
import unicodedata
import xml.etree.ElementTree as ET
from collections import Counter, defaultdict
from html.parser import HTMLParser
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
NS = {'s': 'http://schedule.pharmac.govt.nz/2006/07/Schedule#'}


def text(value):
    # NFC preserves compatibility characters, salt names, numbers and punctuation.
    return ' '.join(unicodedata.normalize('NFC', html.unescape(value or '')).split())


def key(value):
    return text(value).casefold()


def encoded(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True)


class ListingParser(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.active = False
        self.cell = None
        self.row = []
        self.rows = []
        self.line = 0

    def handle_starttag(self, tag, attrs):
        if tag == 'table' and 'Listing' in dict(attrs).get('class', '').split():
            self.active = True
        if not self.active:
            return
        if tag == 'tr':
            self.row = []
            self.line = self.getpos()[0]
        elif tag in ('td', 'th'):
            self.cell = []
        elif tag == 'br' and self.cell is not None:
            self.cell.append('\n')

    def handle_data(self, value):
        if self.active and self.cell is not None:
            self.cell.append(value)

    def handle_endtag(self, tag):
        if not self.active:
            return
        if tag in ('td', 'th') and self.cell is not None:
            self.row.append(text(''.join(self.cell)))
            self.cell = None
        elif tag == 'tr' and self.row:
            self.rows.append((self.line, self.row))
            self.row = []
        elif tag == 'table':
            self.active = False


def medsafe(path):
    data = path.read_bytes()
    encoding = 'utf-8'
    try:
        raw = data.decode(encoding)
    except UnicodeDecodeError:
        encoding = 'cp1252 (fallback: file contains Windows punctuation despite UTF-8 declaration)'
        raw = data.decode('cp1252')
    parser = ListingParser()
    parser.feed(raw)
    records = []
    for number, (line, cells) in enumerate(parser.rows, 1):
        if cells[0] == 'Ingredient':
            continue
        if len(cells) != 3 or not cells[0] or not cells[2]:
            raise ValueError(f'Malformed Medsafe row {number}')
        match = re.fullmatch(r'(.*?)\s*\(synonym for (.+)\)', cells[0], re.I)
        name, canonical = (text(match[1]), text(match[2])) if match else (cells[0], cells[0])
        records.append({'ingredient': name, 'canonical_ingredient': canonical,
            'ingredient_cell': cells[0], 'conditions': cells[1], 'classification': cells[2],
            'source_file': path.name, 'source_location': f'Listing/tr[{number}];line={line}',
            'snapshot_date': '2026-08 (filename only; exact capture date unknown)',
            'source_text_has_replacement_character': '\ufffd' in ''.join(cells)})
    if not records:
        raise ValueError('No Medsafe classification rows found')
    return records, {'rows': len(records), 'decoding': encoding, 'replacement_characters': raw.count('\ufffd'),
                     'snapshot_date': '2026-08 from filename; capture/publication date unverified'}


def pharmac(path):
    root = ET.parse(path).getroot()
    records = []
    for ci, chemical in enumerate(root.findall('.//s:Chemical', NS), 1):
        ingredient = text(chemical.findtext('s:Name', namespaces=NS))
        if not ingredient:
            raise ValueError(f'Empty PHARMAC chemical name at {ci}')
        forms = chemical.findall('s:Formulation', NS)
        for fi, form in enumerate(forms or [None], 1):
            brands = form.findall('s:Brand', NS) if form is not None else []
            for bi, brand in enumerate(brands or [None], 1):
                records.append({'ingredient': ingredient,
                    'brand': text(brand.findtext('s:Name', namespaces=NS)) if brand is not None else '',
                    'formulation': text(form.findtext('s:Name', namespaces=NS)) if form is not None else '',
                    'formulation_attributes': encoded(form.attrib) if form is not None else '{}',
                    'pack_xml': encoded([ET.tostring(p, encoding='unicode') for p in brand.findall('s:Pack', NS)]) if brand is not None else '[]',
                    'source_file': path.name,
                    'source_location': f'Chemical[{ci}] ID={chemical.get("ID", "")}/Formulation[{fi}]/Brand[{bi}]',
                    'snapshot_date': root.findtext('s:Front/s:Published', default='unknown', namespaces=NS)})
    if not records:
        raise ValueError('No PHARMAC records')
    return records, {'product_records': len(records),
                     'edition': root.findtext('s:Front/s:Edition', namespaces=NS),
                     'published': root.findtext('s:Front/s:Published', namespaces=NS)}


def indexes(ms, ph):
    aliases = defaultdict(set)
    for row in ms:
        aliases[key(row['ingredient'])].add(key(row['canonical_ingredient']))
        aliases[key(row['canonical_ingredient'])].add(key(row['canonical_ingredient']))
    by_name, by_class = defaultdict(list), defaultdict(list)
    for row in ms:
        identity = key(row['canonical_ingredient'])
        by_class[identity].append(row)
        by_name[key(row['ingredient'])].append((identity, 'medsafe_ingredient_exact', row))
    for row in ph:
        for identity in sorted(aliases.get(key(row['ingredient']), {key(row['ingredient'])})):
            by_name[key(row['ingredient'])].append((identity, 'pharmac_ingredient_exact', row))
            if row['brand']:
                by_name[key(row['brand'])].append((identity, 'pharmac_brand_exact', row))
    return by_name, by_class


def components(name):
    # Only explicit spaced separators; never split chemical-name punctuation.
    return [text(x) for x in re.split(r'\s+/\s+|\s+\+\s+', name)]


def match_name(name, by_name, by_class):
    hits = by_name.get(key(name), [])
    identities = sorted({x[0] for x in hits})
    status = 'unique_exact_match' if len(identities) == 1 else 'ambiguous' if identities else 'unmatched'
    detail, evidence = [], []
    seen_evidence = set()

    def collect(identity, component):
        for row in by_class.get(identity, []):
            evidence_key = (identity, component, row['source_location'])
            if evidence_key not in seen_evidence:
                seen_evidence.add(evidence_key)
                evidence.append({'medicine': name, 'identity': identity, 'component_query': component, **row})

    for identity, method, row in hits:
        detail.append({'medicine': name, 'identity': identity, 'match_method': method,
                       'matched_source_record': encoded(row)})
        collect(identity, '')
    explicit_parts = components(name)
    component_queries = set(explicit_parts if len(explicit_parts) > 1 else [])
    for identity in identities:
        parts = components(identity)
        if len(parts) > 1:
            component_queries.update(parts)
    component_statuses = {}
    for component in sorted(component_queries):
        ids = sorted({x[0] for x in by_name.get(key(component), [])})
        component_statuses[component] = ids
        for identity in ids:
            collect(identity, component)
    summary = {'medicine': name, 'normalized_key': key(name), 'match_status': status,
               'match_methods': ';'.join(sorted({x[1] for x in hits})), 'identity_count': len(identities),
               'candidate_identities': encoded(identities), 'classification_evidence_count': len(evidence),
               'classification_status': 'classification_requires_review' if evidence else 'unknown',
               'classification_labels_observed': encoded(sorted({x['classification'] for x in evidence})),
               'component_matches': encoded(component_statuses),
               'composition_status': 'explicit_components_require_review' if component_queries else 'complete_product_composition_unverified',
               'reason': 'no_exact_name_in_local_snapshots' if not identities else 'multiple_ingredient_identities' if len(identities) > 1 else 'name_association_only',
               'clinical_status': 'unverified', 'rag_eligible': 'false'}
    return summary, detail, evidence


def read_csv(path):
    with path.open(encoding='utf-8-sig', newline='') as handle:
        return list(csv.DictReader(handle))


def write_csv(path, rows, fields):
    with path.open('w', encoding='utf-8-sig', newline='') as handle:
        writer = csv.DictWriter(handle, fieldnames=fields)
        writer.writeheader()
        writer.writerows(rows)


def run(cleaned, sources, output):
    required = ['medicine_condition_pairs.csv', 'medicine_condition_review.csv', 'medicine_names_review.csv', 'condition_names_review.csv', 'provenance.csv']
    inputs = [cleaned / name for name in required] + [sources / 'pharmac_schedule_2026-08.xml', sources / 'medsafe_classification_2026-08.html']
    for path in inputs:
        if not path.is_file():
            raise FileNotFoundError(path)
    relations = read_csv(inputs[1])
    pairs = read_csv(inputs[0])
    if len(relations) != len(pairs) or {(r['medicine'], r['condition']) for r in relations} != {(r['medicine'], r['condition']) for r in pairs}:
        raise ValueError('Input pair tables disagree')
    names = sorted({r['medicine'] for r in relations}, key=lambda x: (key(x), x))
    ms, ms_report = medsafe(inputs[-1])
    ph, ph_report = pharmac(inputs[-2])
    by_name, by_class = indexes(ms, ph)
    summaries, details, evidence = [], [], []
    for name in names:
        summary, d, e = match_name(name, by_name, by_class)
        summaries.append(summary)
        details.extend(d)
        evidence.extend(e)
    lookup = {r['medicine']: r for r in summaries}
    enriched = []
    for row in sorted(relations, key=lambda r: (key(r['medicine']), key(r['condition']))):
        enriched.append({**row, **{k: v for k, v in lookup[row['medicine']].items() if k != 'medicine'},
                         'provenance_file': str((cleaned / 'provenance.csv').resolve()),
                         'provenance_join_key': row['pair_id']})
    assert len(enriched) == len(relations)
    assert len({r['pair_id'] for r in enriched}) == len(relations)
    assert all(r['rag_eligible'] == 'false' for r in enriched)
    output.mkdir(parents=True, exist_ok=True)
    write_csv(output / 'medicine_matches.csv', summaries, list(summaries[0]))
    write_csv(output / 'medicine_match_details.csv', details, ['medicine', 'identity', 'match_method', 'matched_source_record'])
    evidence_fields = ['medicine', 'identity', 'component_query', 'ingredient', 'canonical_ingredient', 'ingredient_cell', 'conditions', 'classification', 'source_file', 'source_location', 'snapshot_date', 'source_text_has_replacement_character']
    write_csv(output / 'classification_evidence.csv', evidence, evidence_fields)
    write_csv(output / 'relations_with_nz_matches.csv', enriched, list(enriched[0]))
    for filename, status in [('unmatched_medicines.csv', 'unmatched'), ('ambiguous_medicines.csv', 'ambiguous')]:
        write_csv(output / filename, [{'medicine': r['medicine'], 'reason': r['reason']} for r in summaries if r['match_status'] == status], ['medicine', 'reason'])
    report = {'relation_count': len(relations), 'unique_medicine_names': len(names),
        'match_status_counts': dict(Counter(r['match_status'] for r in summaries)),
        'classification_status_counts': dict(Counter(r['classification_status'] for r in summaries)),
        'observed_classification_name_counts_nonexclusive': dict(Counter(label for r in summaries for label in json.loads(r['classification_labels_observed']))),
        'pharmac': ph_report, 'medsafe': ms_report,
        'input_files': [{'path': str(p.resolve()), 'sha256': hashlib.sha256(p.read_bytes()).hexdigest()} for p in inputs],
        'rules': ['NFC, HTML entities, whitespace and case only.', 'Explicit Medsafe synonyms are source-backed identity mappings.',
                  'All class conditions retained; never select a least-restrictive class.',
                  'Component lookup is evidence only; complete formulation composition requires review.',
                  'Unmatched does not mean unavailable or prohibited in NZ.',
                  'No approved status, clinical indication, stock, or recommendation eligibility inferred.',
                  'PHARMAC Chemical is a grouping label; formulations may contain additional ingredients.'],
        'output_relation_count': len(enriched), 'rag_eligible_count': 0}
    (output / 'matching_report.json').write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding='utf-8')
    (output / 'README.md').write_text(
        '# 新西兰本地名称匹配结果\n\n'
        f'处理 {len(names)} 个唯一药名、{len(relations)} 条关系。\n\n'
        'medicine_matches.csv：每个名称的状态汇总；details 表保存来源记录 JSON，包括剂型、包装和定位。\n\n'
        'classification_evidence.csv：所有命中的分类及完整条件；labels_observed 仅表示出现过的类别，不是产品最终分类。\n\n'
        'relations_with_nz_matches.csv：保留关系和评论数量，通过 pair_id 连接原 cleaned/provenance.csv。\n\n'
        'unmatched / ambiguous 表为待核对队列，不会丢弃任何原关系。\n\n'
        'PHARMAC 发布日期 2026-08-10；Medsafe 2026-08 仅取自文件名，准确采集日期未知。报告包含输入 SHA256。\n\n'
        '同一成分不同产品不是身份冲突；Medsafe 明确写出的 synonym for 可用于归并。'
        '盐型、数字和剂型不删除，复方仅显式分隔逐成分查询，完整组成仍需审核。'
        'PHARMAC 的 Chemical 分组不一定列齐制剂成分。\n\n'
        '名称与分类证据不能证明疾病用途，也不能证明当前销售或批准状态。所有 rag_eligible=false。'
        '存在源文件乱码时，证据记录有标记，不能当作已校验的临床文字。\n\n'
        '在 backend 运行：`.venv\\Scripts\\python.exe scripts\\match_drugs_com_nz.py`。'
        '脚本无网络和模型调用，可重复运行。生成数据仅保留本地。\n', encoding='utf-8')
    return report


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--cleaned', type=Path, default=ROOT / 'data/external/uci_drugs_com/cleaned')
    parser.add_argument('--sources', type=Path, default=ROOT / 'data/pipeline/sources')
    parser.add_argument('--output', type=Path, default=ROOT / 'data/external/uci_drugs_com/cleaned/nz_matches')
    args = parser.parse_args()
    result = run(args.cleaned, args.sources, args.output)
    print(json.dumps({k: v for k, v in result.items() if k not in ('input_files', 'rules')}, indent=2))
