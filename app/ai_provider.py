"""OpenAI-compatible provider adapters. Store Windows API keys in Credential Manager."""
import json
import sys
if sys.platform == "win32":
    import pywintypes
    import win32cred
import urllib.request
from .paths import CONFIG_PATH

DEFAULTS = {
    'provider': 'ollama', 'deepseek_key': '', 'openai_key': '',
    'deepseek_model': 'deepseek-chat', 'openai_model': 'gpt-4.1-mini',
    'ollama_url': 'http://localhost:11434/api/chat', 'ollama_model': 'qwen2.5:7b'
}


KEY_FIELDS = ('deepseek_key', 'openai_key')
CREDENTIAL_PREFIX = 'OpenSciResearch/'


def _credential(field):
    try:
        item = win32cred.CredRead(CREDENTIAL_PREFIX + field, win32cred.CRED_TYPE_GENERIC)
    except pywintypes.error as exc:
        if exc.winerror == 1168:  # ERROR_NOT_FOUND
            return ''
        raise
    blob = item['CredentialBlob']
    return blob.decode('utf-16-le') if isinstance(blob, bytes) else blob


def load_config():
    try:
        data = json.loads(CONFIG_PATH.read_text(encoding='utf-8'))
    except (FileNotFoundError, ValueError):
        data = {}
    cfg = {**DEFAULTS, **data}
    if sys.platform == 'win32':
        for field in KEY_FIELDS:
            cfg[field] = _credential(field) or cfg[field]
        if any(field in data for field in KEY_FIELDS):
            save_config(cfg)
    return cfg


def save_config(data):
    settings = data.copy()
    for field in KEY_FIELDS:
        if field not in settings:
            continue
        value = settings.pop(field)
        if sys.platform != 'win32':
            if value:
                raise RuntimeError('此版本仅支持在 Windows 凭据管理器中保存 API Key。')
            continue
        target = CREDENTIAL_PREFIX + field
        if value:
            win32cred.CredWrite({
                'Type': win32cred.CRED_TYPE_GENERIC, 'TargetName': target,
                'UserName': field, 'CredentialBlob': value,
                'Persist': win32cred.CRED_PERSIST_LOCAL_MACHINE,
            })
        elif _credential(field):
            win32cred.CredDelete(target, win32cred.CRED_TYPE_GENERIC)
    CONFIG_PATH.parent.mkdir(parents=True, exist_ok=True)
    CONFIG_PATH.write_text(json.dumps(settings, ensure_ascii=False, indent=2), encoding='utf-8')


def ask(prompt, system='你是一名严谨的科研文献分析助手。不得编造论文、DOI、引用或页码。证据不足时明确说明。', *, config=None):
    cfg = load_config() if config is None else config
    provider = cfg['provider']
    if provider == 'ollama':
        payload = {'model': cfg['ollama_model'], 'stream': False,
                   'messages': [{'role':'system','content':system},{'role':'user','content':prompt}]}
        url = cfg['ollama_url']
        headers = {'Content-Type':'application/json'}
    else:
        if provider == 'deepseek':
            key, model, url = cfg['deepseek_key'], cfg['deepseek_model'], 'https://api.deepseek.com/chat/completions'
        else:
            key, model, url = cfg['openai_key'], cfg['openai_model'], 'https://api.openai.com/v1/chat/completions'
        if not key:
            raise RuntimeError('尚未配置当前模型的 API Key。请在“AI 设置”中填写。')
        payload = {'model': model, 'messages': [{'role':'system','content':system},{'role':'user','content':prompt}]}
        headers = {'Content-Type':'application/json', 'Authorization':f'Bearer {key}'}
    req = urllib.request.Request(url, data=json.dumps(payload).encode('utf-8'), headers=headers, method='POST')
    try:
        with urllib.request.urlopen(req, timeout=180) as resp:
            result = json.loads(resp.read().decode('utf-8'))
    except Exception as exc:
        raise RuntimeError(f'模型请求失败：{exc}') from exc
    if provider == 'ollama':
        return result.get('message', {}).get('content', '')
    return result['choices'][0]['message']['content']
