"""Offline, reproducible Drugs.com cleaning. Never builds the production index."""
import argparse
import csv
import hashlib
import html
import json
import re
import unicodedata
from collections import Counter, defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def normalize(value):
    return ' '.join(unicodedata.normalize('NFKC', html.unescape(value or '')).split())


def digest(value):
    return hashlib.sha256(value.encode('utf-8')).hexdigest()


def write_csv(path, fields, rows):
    with path.open('w', encoding='utf-8-sig', newline='') as handle:
        writer = csv.DictWriter(handle, fieldnames=fields)
        writer.writeheader()
        writer.writerows(rows)


def run(source, output):
    output.mkdir(parents=True, exist_ok=True)
    counts = Counter()
    groups = {}
    names = {'medicine': defaultdict(set), 'condition': defaultdict(set)}
    issues, provenance = [], []
    fingerprints = {}
    files = []
    for filename in ('drugsComTrain_raw.tsv', 'drugsComTest_raw.tsv'):
        path = source / filename
        files.append({'file': filename, 'sha256': hashlib.sha256(path.read_bytes()).hexdigest()})
        with path.open(encoding='utf-8', newline='') as handle:
            reader = csv.DictReader(handle, delimiter='\t')
            if not {'drugName', 'condition', 'review'}.issubset(reader.fieldnames or []):
                raise ValueError('Missing required columns')
            for number, row in enumerate(reader, 1):
                counts['input_rows'] += 1
                medicine, condition = normalize(row.get('drugName')), normalize(row.get('condition'))
                ref = {'source_file': filename, 'record_number': number, 'source_id': row.get('', '')}
                reason = ('missing_medicine' if not medicine else 'missing_condition' if not condition
                          else 'web_artifact' if re.search(r'<[^>]*>|users\s+found\s+this\s+comment\s+helpful', condition, re.I) else '')
                if reason:
                    counts[reason] += 1
                    issues.append({**ref, 'reason': reason})
                    continue
                counts['accepted_rows'] += 1
                key = (medicine.casefold(), condition.casefold())
                for kind, value in zip(('medicine', 'condition'), (medicine, condition)):
                    names[kind][value.casefold()].add(value)
                pair_id = digest(json.dumps(key, ensure_ascii=False))[:20]
                group = groups.setdefault(key, {'pair_id': pair_id, 'medicine': medicine,
                    'condition': condition, 'source_rows': 0, 'unique_review_count': 0,
                    'missing_review_rows': 0, 'duplicate_rows': 0, 'evidence_status': 'patient_reported_unverified',
                    'rag_eligible': 'false', 'review_required': 'indication;NZ_status;contraindications;population;formulation'})
                group['source_rows'] += 1
                # Identical text under DIFFERENT medicine/condition pairs is not collapsed.
                review = normalize(row.get('review')).strip('"').strip().casefold()
                fingerprint = digest(json.dumps([*key, review], ensure_ascii=False)) if review else ''
                if not review:
                    group['missing_review_rows'] += 1
                    counts['missing_review_rows'] += 1
                    status = 'missing_review'
                elif fingerprint in fingerprints:
                    group['duplicate_rows'] += 1
                    counts['duplicate_rows_within_pair'] += 1
                    status = 'duplicate'
                else:
                    group['unique_review_count'] += 1
                    counts['unique_reviews_within_pair'] += 1
                    fingerprints[fingerprint] = True
                    status = 'unique'
                provenance.append({**ref, 'pair_id': pair_id, 'review_fingerprint': fingerprint, 'status': status})
    rows = sorted(groups.values(), key=lambda g: (-g['unique_review_count'], g['medicine'].casefold(), g['condition'].casefold()))
    fields = ['pair_id', 'medicine', 'condition', 'source_rows', 'unique_review_count', 'missing_review_rows',
              'duplicate_rows', 'evidence_status', 'rag_eligible', 'review_required']
    write_csv(output / 'medicine_condition_review.csv', fields, rows)
    write_csv(output / 'medicine_condition_pairs.csv', ['medicine', 'condition'],
              ({k: row[k] for k in ('medicine', 'condition')} for row in rows))
    for kind, values in names.items():
        write_csv(output / f'{kind}_names_review.csv',
                  ['normalized_key', 'source_names', 'verified_canonical_name', 'status'],
                  ({'normalized_key': key, 'source_names': json.dumps(sorted(variants), ensure_ascii=False),
                    'verified_canonical_name': '', 'status': 'needs_verification'} for key, variants in sorted(values.items())))
    write_csv(output / 'excluded_records.csv', ['source_file', 'record_number', 'source_id', 'reason'], issues)
    write_csv(output / 'provenance.csv', ['source_file', 'record_number', 'source_id', 'pair_id', 'review_fingerprint', 'status'], provenance)
    report = {'counts': dict(counts), 'unique_pairs': len(rows),
              'unique_medicines': len(names['medicine']), 'unique_conditions': len(names['condition']),
              'input_files': files, 'deduplication': 'Normalized review text within normalized medicine-condition pair; not independent patient count.',
              'normalization': 'HTML decoding, Unicode NFKC, whitespace and case normalization only; no guessed brand/ingredient or disease mappings.',
              'clinical_verification': 'Pending. Frequency is prioritization only. No dose, symptom, severity, or contraindication inferred from reviews.',
              'excluded_output_content': ['review text', 'dialogues', 'ratings', 'helpfulness votes'],
              'distribution': 'Local derived data; permission to redistribute has not been established.'}
    assert counts['input_rows'] == counts['accepted_rows'] + len(issues)
    assert sum(g['source_rows'] for g in rows) == counts['accepted_rows']
    assert counts['accepted_rows'] == counts['unique_reviews_within_pair'] + counts['duplicate_rows_within_pair'] + counts['missing_review_rows']
    (output / 'quality_report.json').write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding='utf-8')
    (output / 'README.md').write_text(
        '# Drugs.com 清洗结果\n\n'
        'medicine_condition_pairs.csv：只含药品和疾病两列的候选关系。\n\n'
        'medicine_condition_review.csv：关系核对表；按去重评论数排列以便安排核对，数量不代表临床可信度。\n\n'
        'medicine_names_review.csv / condition_names_review.csv：名称核对表，尚未猜测或合并商品名、成分名和疾病别名。\n\n'
        'provenance.csv：每条关系回溯到原始文件、记录编号及评论指纹，不含评论正文。\n\n'
        'excluded_records.csv：排除原因。quality_report.json：统计、文件校验值和处理规则。\n\n'
        '所有关系均待核实用途、适用人群、禁忌、剂型及 NZ 状态，尚不能作为自动荐药依据。'
        '严重程度与多轮追问知识需要单独准备。这一步没有重建 FAISS。\n', encoding='utf-8')
    return report


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--source', type=Path, default=ROOT / 'data/external/uci_drugs_com/raw')
    parser.add_argument('--output', type=Path, default=ROOT / 'data/external/uci_drugs_com/cleaned')
    args = parser.parse_args()
    print(json.dumps(run(args.source, args.output), ensure_ascii=True, indent=2))
