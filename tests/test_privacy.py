import json

import pytest

from gene_atlas.safety import Stop, clean, guard_text, preflight


@pytest.mark.parametrize('key', [
    'api_key', 'API-Key', 'apiKey', 'access_token', 'Access Token',
    'authorization', 'password', 'secret', 'token', 'email', 'phone',
    'phone_number', 'full_name', 'date_of_birth', 'patient_id',
])
def test_sensitive_fields_are_rejected_and_redacted(key):
    value = {'result': [{'nested': {key: 'AUDIT_DUMMY_SECRET'}}]}
    with pytest.raises(Stop, match='external_text_rejected') as error:
        guard_text(value)
    assert 'AUDIT_DUMMY_SECRET' not in str(error.value) + error.value.detail
    assert 'AUDIT_DUMMY_SECRET' not in json.dumps(clean(value))


@pytest.mark.parametrize('levels', [0, 1, 2, 4])
def test_json_encoded_secrets_are_rejected_and_redacted(levels):
    value = {'api_key': 'AUDIT_DUMMY_SECRET"\\\nvalue'}
    for _ in range(levels):
        value = json.dumps(value)
    packet = {'content': [{'type': 'text', 'text': value}]}
    with pytest.raises(Stop, match='external_text_rejected'):
        guard_text(packet)
    assert 'AUDIT_DUMMY_SECRET' not in json.dumps(clean(packet))


@pytest.mark.parametrize('text', [
    'source says {"api_key": "AUDIT_DUMMY_SECRET"} trailing text',
    'source says "access_token": "AUDIT_DUMMY_SECRET"',
    "source says 'password': 'AUDIT_DUMMY_SECRET'",
    'token=AUDIT_DUMMY_SECRET',
    'source says password=AUDIT_DUMMY_SECRET',
    'source says API KEY=AUDIT_DUMMY_SECRET',
    'api_key AUDIT_DUMMY_SECRET',
    '{"api_key": "AUDIT_DUMMY_SECRET',
    '{"api\\u005fkey": "AUDIT_DUMMY_SECRET"}',
])
def test_text_and_alternate_encodings_cannot_leak(text):
    with pytest.raises(Stop, match='external_text_rejected'):
        guard_text(text)
    assert 'AUDIT_DUMMY_SECRET' not in clean(text)


def test_legitimate_payload_remains_unchanged():
    value = {'max_tokens': 1024, 'token_count': 17, 'hpo': ['HP:0001250'],
             'content': [{'text': '{"gene": "CFTR", "identifier": "ENSG00000001626"}'}]}
    assert guard_text(value) is value
    assert clean(value) == value
    preflight('Что такое CFTR и HP:0001250?')


def test_preflight_preserves_secret_rejection():
    with pytest.raises(Stop, match='personal_data'):
        preflight('api_key AUDIT_DUMMY_SECRET')


def test_corpus_rejects_secret_before_persisting(tmp_path):
    from gene_atlas.corpus import Corpus
    corpus = Corpus(tmp_path)
    previous = sorted(p.name for p in tmp_path.iterdir())
    with pytest.raises(Stop):
        corpus.add_external('test', {'api_key': 'AUDIT_DUMMY_SECRET'}, 'https://example.org/')
    assert sorted(p.name for p in tmp_path.iterdir()) == previous


def test_trace_redacts_nested_json(tmp_path):
    from gene_atlas.harness import Harness, Run
    harness = Harness(tmp_path)
    run = Run('audit-test', 'CFTR', harness)
    harness.log(run, 'test', result={'content': [{'text': json.dumps({'api_key': 'AUDIT_DUMMY_SECRET'})}]})
    assert 'AUDIT_DUMMY_SECRET' not in (tmp_path / f'{run.id}.jsonl').read_text()


def test_legacy_trace_is_sanitized_when_read(tmp_path):
    from gene_atlas.harness import Harness
    sentinel='LEGACY_SENTINEL_NOT_REAL'
    (tmp_path/'legacy.jsonl').write_text(json.dumps({'result':{'text':json.dumps({'api_key':sentinel})}})+'\n')
    assert sentinel not in json.dumps(Harness(tmp_path).trace('legacy'))


def test_clean_snapshots_mutable_mapping_before_iteration():
    class Changing(dict):
        def items(self):
            for key,value in super().items():
                yield key,value
                self['late']='added'
    assert clean(Changing({'status':'running','output':'safe'}))=={'status':'running','output':'safe'}
