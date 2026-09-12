from scripts.match_drugs_com_nz import indexes, match_name, medsafe, pharmac
from scripts.match_drugs_com_nz import run, read_csv
import csv


def test_names_classes_and_ambiguity(tmp_path):
    ms_path = tmp_path / 'ms.html'
    ms_path.write_text('<table class="Listing"><tr><th>Ingredient</th><th>Conditions</th><th>Classification</th></tr>'
        '<tr><td>Alpha</td><td>oral; max 2 mg<br/>adult only</td><td>General Sale</td></tr>'
        '<tr><td>Alpha</td><td>otherwise</td><td>Prescription</td></tr>'
        '<tr><td>Alias<br/>(synonym for <span>Alpha</span>)</td><td>otherwise</td><td>Prescription</td></tr>'
        '<tr><td>Beta</td><td></td><td>Prescription</td></tr></table>', encoding='utf-8')
    ph_path = tmp_path / 'ph.xml'
    ph_path.write_text('<Schedule xmlns="http://schedule.pharmac.govt.nz/2006/07/Schedule#">'
        '<Chemical ID="A"><Name>Alpha</Name>'
        '<Formulation><Name>Tab 2 mg</Name><Brand><Name>Shared</Name></Brand></Formulation>'
        '<Formulation><Name>Tab 4 mg</Name><Brand><Name>OnlyAlpha</Name></Brand></Formulation></Chemical>'
        '<Chemical ID="B"><Name>Beta</Name><Formulation><Name>Tab 1 mg</Name><Brand><Name>Shared</Name></Brand></Formulation></Chemical></Schedule>', encoding='utf-8')
    ms, _ = medsafe(ms_path)
    ph, _ = pharmac(ph_path)
    names, classes = indexes(ms, ph)
    result, details, evidence = match_name(' ALPHA ', names, classes)
    assert result['identity_count'] == 1
    assert result['match_status'] == 'unique_exact_match'
    assert len(details) >= 3
    assert len(evidence) == 3
    assert evidence[0]['conditions'] == 'oral; max 2 mg adult only'
    assert result['classification_status'] == 'classification_requires_review'
    assert match_name('Shared', names, classes)[0]['identity_count'] == 2
    assert match_name('Shared', names, classes)[0]['match_status'] == 'ambiguous'
    assert match_name('Alphaa', names, classes)[0]['match_status'] == 'unmatched'
    assert match_name('Alpha hydrochloride', names, classes)[0]['match_status'] == 'unmatched'
    assert match_name('Alias', names, classes)[0]['candidate_identities'] == '["alpha"]'
    combo, _, evidence = match_name('Alpha / Unknown', names, classes)
    assert combo['rag_eligible'] == 'false'
    assert combo['match_status'] == 'unmatched'
    assert '"Unknown": []' in combo['component_matches']
    assert evidence


def test_full_join_is_deterministic_and_preserves_unmatched(tmp_path):
    cleaned, sources, output = (tmp_path / name for name in ('cleaned', 'sources', 'out'))
    cleaned.mkdir()
    sources.mkdir()
    rows = [{'pair_id': '1', 'medicine': 'Alpha', 'condition': 'X', 'source_rows': '2'},
            {'pair_id': '2', 'medicine': 'Missing', 'condition': 'Y', 'source_rows': '1'}]
    for name in ('medicine_condition_pairs.csv', 'medicine_condition_review.csv', 'medicine_names_review.csv', 'condition_names_review.csv', 'provenance.csv'):
        with (cleaned / name).open('w', encoding='utf-8', newline='') as f:
            writer = csv.DictWriter(f, fieldnames=list(rows[0]))
            writer.writeheader()
            writer.writerows(rows)
    (sources / 'medsafe_classification_2026-08.html').write_bytes(
        b'<table class="Listing"><tr><td>Alpha</td><td>manufacturer\x92s pack only</td><td>General Sale</td></tr></table>')
    (sources / 'pharmac_schedule_2026-08.xml').write_text(
        '<Schedule xmlns="http://schedule.pharmac.govt.nz/2006/07/Schedule#"><Chemical><Name>Alpha</Name></Chemical></Schedule>', encoding='utf-8')
    report = run(cleaned, sources, output)
    before = {p.name: p.read_bytes() for p in output.iterdir()}
    assert run(cleaned, sources, output) == report
    assert before == {p.name: p.read_bytes() for p in output.iterdir()}
    joined = read_csv(output / 'relations_with_nz_matches.csv')
    assert len(joined) == 2
    assert joined[1]['match_status'] == 'unmatched'
    assert all(r['rag_eligible'] == 'false' for r in joined)
    assert read_csv(output / 'classification_evidence.csv')[0]['conditions'] == 'manufacturer\u2019s pack only'
