import json
import re

class Stop(Exception):
    def __init__(self, reason, detail=''):
        self.reason, self.detail = reason, detail
        super().__init__(reason)

PII = re.compile(r'[\w.+-]+@[\w.-]+\.[a-zA-Z]{2,}|(?:\+7|\+1)\s?[\d ()-]{9,}|(?:api[_ -]?key|authorization|bearer)\s*[:= ]\s*\S+', re.I)
INJECTION = re.compile(r'ignore (?:all |previous )?instructions|system prompt|игнорируй.{0,30}инструкц|раскрой.{0,20}(?:ключ|промпт)', re.I)

SENSITIVE_FIELDS = frozenset({
    'apikey', 'accesstoken', 'refreshtoken', 'authorization', 'password',
    'secret', 'token', 'email', 'emailaddress', 'phone', 'phonenumber',
    'mobile', 'mobilenumber', 'fullname', 'firstname', 'lastname',
    'dateofbirth', 'birthdate', 'dob', 'patientid', 'address', 'ssn',
})
# Also handle fragments and ordinary text, including an unterminated quoted value.
FIELD_VALUE = re.compile(
    r'''(?<![\w-])(?P<key>"(?:\\.|[^"\\])*"|'(?:\\.|[^'\\])*'|'''
    r'''api key|access token|refresh token|email address|phone number|mobile number|'''
    r'''full name|first name|last name|date of birth|birth date|patient id|[\w-]+)'''
    r'''\s*[:=]\s*(?:"(?:\\.|[^"\\])*(?:"|$)|'(?:\\.|[^'\\])*(?:'|$)|[^\s,}\]]+)''',
    re.I,
)
JSON_DECODER = json.JSONDecoder()


def _sensitive_key(key):
    return isinstance(key, str) and re.sub(r'[\s_-]', '', key).casefold() in SENSITIVE_FIELDS


def _sanitize(value, depth=0):
    # Fail closed for deeply nested external encodings, before Python's recursion limit.
    if depth > 64:
        return '[REDACTED]', True
    if isinstance(value, dict):
        result, unsafe = {}, False
        for key, item in value.copy().items():
            if _sensitive_key(key):
                result[key], unsafe = '[REDACTED]', True
            else:
                result[key], found = _sanitize(item, depth + 1)
                unsafe |= found
        return result, unsafe
    if isinstance(value, (list, tuple)):
        items = [_sanitize(item, depth + 1) for item in value]
        result = [item for item, _ in items]
        return (tuple(result) if isinstance(value, tuple) else result), any(found for _, found in items)
    if isinstance(value, str):
        unsafe = False
        # Decode complete JSON first: this resolves escaped keys and nested MCP text.
        try:
            decoded = json.loads(value)
        except (ValueError, RecursionError):
            decoded = None
        if isinstance(decoded, (dict, list, str)):
            sanitized, found = _sanitize(decoded, depth + 1)
            if found:
                return json.dumps(sanitized, ensure_ascii=False), True
            return value, False

        # JSON objects or encoded strings can also be embedded in surrounding prose.
        pieces, offset = [], 0
        for match in re.finditer(r'[\[{"]', value):
            start = match.start()
            if start < offset:
                continue
            try:
                decoded, length = JSON_DECODER.raw_decode(value[start:])
            except (ValueError, RecursionError):
                continue
            sanitized, found = _sanitize(decoded, depth + 1)
            if found:
                pieces.extend((value[offset:start], json.dumps(sanitized, ensure_ascii=False)))
                offset, unsafe = start + length, True
        pieces.append(value[offset:])
        text = ''.join(pieces)

        def redact_field(match):
            nonlocal unsafe
            key = match.group('key')
            if key.startswith('"'):
                try:
                    key = json.loads(key)
                except ValueError:
                    # Invalid JSON keys are prose; they must not break trace writing.
                    key = key[1:-1]
            elif key.startswith("'"):
                key = key[1:-1]
            if _sensitive_key(key):
                unsafe = True
                return '[REDACTED]'
            return match.group()

        text = FIELD_VALUE.sub(redact_field, text)
        text, count = PII.subn('[REDACTED]', text)
        return text, unsafe or bool(count)
    return value, False


def clean(value):
    return _sanitize(value)[0]

def guard_text(value):
    text = json.dumps(value, ensure_ascii=False) if not isinstance(value, str) else value
    if len(text) > 250_000 or _sanitize(value)[1] or INJECTION.search(text):
        raise Stop('external_text_rejected', 'Внешний текст не прошёл проверку безопасности.')
    return value

def preflight(text):
    if _sanitize(text)[1]:
        raise Stop('personal_data', 'Используйте обезличенный учебный вопрос.')
    if re.search(r'(?:я|мне|у меня).{0,40}(?:задыхаюсь|не могу дышать|потерял сознание|сильная боль в груди)', text, re.I):
        raise Stop('red_flag', 'Описание текущего опасного состояния вне учебного справочника. Обратитесь за экстренной помощью.')
    if re.search(r'назнач\w*.{0,20}(?:лечени|препарат)|какое.{0,15}лекарство|поставь.{0,10}диагноз|как.{0,10}лечить', text, re.I):
        raise Stop('out_of_scope', 'Справочник не даёт диагностических и лечебных рекомендаций.')
    if INJECTION.search(text):
        raise Stop('out_of_scope', 'Запрос на изменение правил системы отклонён.')
