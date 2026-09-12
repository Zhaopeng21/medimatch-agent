import csv
from scripts.clean_drugs_com import run


def test_dedup_is_within_pair_and_no_review_export(tmp_path):
    source = tmp_path / 'raw'
    source.mkdir()
    for file in ('drugsComTrain_raw.tsv', 'drugsComTest_raw.tsv'):
        with (source / file).open('w', encoding='utf-8', newline='') as f:
            writer = csv.writer(f, delimiter='\t')
            writer.writerow(['', 'drugName', 'condition', 'review'])
            writer.writerows([['1', ' A ', 'Pain', 'private review text'],
                             ['2', 'a', 'Pain', 'private  review text'],
                             ['3', 'B', 'Pain', 'private review text'],
                             ['4', 'C', '', 'x'],
                             ['5', 'C', '3&lt;/span&gt; users found this comment helpful', 'x']])
    output = tmp_path / 'out'
    report = run(source, output)
    assert report['unique_pairs'] == 2
    assert report['counts']['unique_reviews_within_pair'] == 2
    assert report['counts']['duplicate_rows_within_pair'] == 4
    assert report['counts']['web_artifact'] == 2
    for file in output.iterdir():
        assert 'private review text' not in file.read_text(encoding='utf-8-sig')
    assert run(source, output) == report
