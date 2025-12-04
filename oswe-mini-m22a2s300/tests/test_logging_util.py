from src.logging_util import mask_sensitive, structured_log


def test_mask_sensitive():
    data = {'user_ssn': '123-45-6789', 'user_id': 'u1'}
    out = mask_sensitive(data)
    assert out['user_ssn'] == '****'
    assert out['user_id'] == 'u1'


def test_structured_log_contains_keys():
    s = structured_log('INFO', 'r1', 'a1', {'user_id': 'u'})
    assert 'request_id' in s and 'appointment_id' in s
