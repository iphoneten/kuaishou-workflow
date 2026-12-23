"""Strict, non-normalizing story definitions."""
import copy
import re


def validate_definition(story):
    if not isinstance(story, dict):
        raise ValueError('story必须是JSON对象')
    result = copy.deepcopy(story)
    slug = result.get('slug')
    if not isinstance(slug, str) or not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9_-]{0,79}', slug):
        raise ValueError('slug必须是1..80位字母、数字、下划线或短横线；不自动修复')
    for key in ('title', 'caption', 'visuals_module', 'visual_theme'):
        if not isinstance(result.get(key), str) or not result[key].strip():
            raise ValueError(key + '必须是非空字符串')
    shots = result.get('shots')
    if not isinstance(shots, list) or not 2 <= len(shots) <= 100:
        raise ValueError('必须有2..100个分镜')
    for shot in shots:
        if not isinstance(shot, dict):
            raise ValueError('分镜必须是对象')
        for key in ('scene', 'headline'):
            if not isinstance(shot.get(key), str) or not shot[key].strip():
                raise ValueError('分镜' + key + '必须是非空字符串')
        sentences = shot.get('sentences')
        if (not isinstance(sentences, list) or not 1 <= len(sentences) <= 20
                or any(not isinstance(text, str) or not text.strip() for text in sentences)):
            raise ValueError('每镜旁白必须是非空短句数组')
        references = shot.get('sources', [])
        if (not isinstance(references, list)
                or any(type(value) is not int or value < 1 for value in references)):
            raise ValueError('来源引用必须是正整数数组')
    if '关注我不迷路' not in shots[-1]['sentences'][-1]:
        raise ValueError('片尾旁白必须保留关注我不迷路')
    records = result.setdefault('source_registry', [])
    if not isinstance(records, list):
        raise ValueError('来源登记必须是数组')
    from urllib.parse import parse_qsl, urlsplit
    ids = set()
    for record in records:
        if not isinstance(record, dict) or type(record.get('id')) is not int or record['id'] < 1:
            raise ValueError('来源id必须是正整数')
        if record['id'] in ids:
            raise ValueError('来源id重复')
        ids.add(record['id'])
        if any(not isinstance(record.get(key), str) or not record[key].strip()
               for key in ('title', 'url', 'quote', 'evidence', 'retrieved_at')):
            raise ValueError('来源必须包含标题、URL、检索时间与证据文本')
        url = urlsplit(record['url'])
        sensitive = {'token', 'access_token', 'api_key', 'password', 'signature', '__ns_sig3'}
        if (url.scheme not in ('http', 'https') or not url.hostname or url.username or url.password
                or any(key.lower() in sensitive for key, _ in parse_qsl(url.query))):
            raise ValueError('来源URL无效或含敏感凭证')
        if record['quote'] not in record['evidence']:
            raise ValueError('证据引文未出现在登记正文中')
    for shot in result.get('shots', []):
        if any(value not in ids for value in shot.get('sources', [])):
            raise ValueError('引用了未登记的来源')
    return result
