"""Local reservation estimates, NOT provider-enforced token ceilings.

These deliberately conservative budgets are local policy choices, not Gemini
pricing/tokenization rules. Actual usage must always be settled separately.
"""
from io import BytesIO
from services.token_quota import QuotaDenied

THINKING_ALLOWANCES = {
    'minimal': 1024, 'low': 4096, 'medium': 8192,
    'high': 16384, 'xhigh': 32768,
}
DEFAULT_THINKING_ALLOWANCE = 8192


def thinking_allowance(config):
    thinking = getattr(config, 'thinking_config', None)
    budget = getattr(thinking, 'thinking_budget', None)
    level = getattr(thinking, 'thinking_level', None)
    level = getattr(level, 'value', level)
    if level is not None:
        if not isinstance(level, str):
            raise QuotaDenied('Unsupported thinking configuration')
        level = level.lower()
        if level not in THINKING_ALLOWANCES:
            raise QuotaDenied('Unsupported thinking level for token pilot')
    if budget is not None and (type(budget) is not int or not -1 <= budget <= 10**6):
        raise QuotaDenied('Invalid thinking budget')
    if level is not None:
        return max(THINKING_ALLOWANCES[level], budget or 0)
    if budget is not None and budget >= 0:
        return budget
    return DEFAULT_THINKING_ALLOWANCE


def image_allowance(blob):
    # Current chat normalizes images to JPEG <=1600x1600 before dispatch.
    # Retain the previous floor; use a larger allowance for larger images.
    # This tiling heuristic is not a provider tokenization formula.
    from PIL import Image
    data = getattr(blob, 'data', None)
    mime = getattr(blob, 'mime_type', None)
    if mime != 'image/jpeg' or not isinstance(data, bytes) or not 0 < len(data) <= 5 * 1024 * 1024:
        raise QuotaDenied('Unsupported image payload for token pilot')
    try:
        with Image.open(BytesIO(data)) as picture:
            w, h = picture.size
            if picture.format != 'JPEG' or not (0 < w <= 1600 and 0 < h <= 1600):
                raise ValueError('Invalid normalized image')
            picture.verify()
    except Exception as exc:
        raise QuotaDenied('Cannot estimate normalized image') from exc
    return max(8192, 1024 + 256 * ((w + 255) // 256) * ((h + 255) // 256))


def reservation_estimate(contents, config, *, input_text=None, has_image=False):
    output = getattr(config, 'max_output_tokens', None)
    instruction = getattr(config, 'system_instruction', None) or ''
    if type(output) is not int or not 0 < output <= 10**6 or not isinstance(instruction, str):
        raise QuotaDenied('Invalid token reservation configuration')
    if getattr(config, 'tools', None) or getattr(config, 'cached_content', None):
        raise QuotaDenied('Unsupported tools or cached content for token pilot')
    if getattr(config, 'candidate_count', None) not in (None, 1):
        raise QuotaDenied('Multiple candidates are not supported by token pilot')
    size = len(instruction.encode('utf-8'))
    media = 0
    images = 0
    if isinstance(contents, str):
        size += len(contents.encode('utf-8'))
    elif isinstance(contents, list) and contents:
        for item in contents:
            if isinstance(item, str):
                size += len(item.encode('utf-8'))
                continue
            if getattr(item, 'role', None) not in ('user', 'model'):
                raise QuotaDenied('Unsupported content role for token pilot')
            parts = getattr(item, 'parts', None)
            if not isinstance(parts, list) or not parts:
                raise QuotaDenied('Unsupported content parts for token pilot')
            size += 16
            for part in parts:
                # Only plain text and the app's inline normalized JPEG are supported.
                if any(getattr(part, key, None) is not None for key in (
                    'file_data', 'function_call', 'function_response',
                    'executable_code', 'code_execution_result', 'thought_signature',
                )):
                    raise QuotaDenied('Unsupported content part for token pilot')
                value = getattr(part, 'text', None)
                blob = getattr(part, 'inline_data', None)
                if isinstance(value, str) and blob is None:
                    size += len(value.encode('utf-8')) + 16
                elif value is None and blob is not None:
                    media += image_allowance(blob)
                    images += 1
                else:
                    raise QuotaDenied('Unsupported content part for token pilot')
    else:
        raise QuotaDenied('Unsupported contents for token pilot')
    if images != int(bool(has_image)):
        raise QuotaDenied('Image flag does not match payload')
    if input_text is not None:
        if not isinstance(input_text, str):
            raise QuotaDenied('Invalid input text for token pilot')
        size = max(size, len(input_text.encode('utf-8')))
    return size + output + 1024 + media + thinking_allowance(config)


def usage_total(metadata):
    # Do not add thinking to total_token_count: provider total already includes it.
    # Missing or inconsistent totals are unknown, never silently treated as zero.
    total = getattr(metadata, 'total_token_count', None)
    if type(total) is not int or not 0 <= total <= 10**12:
        return None
    parts = []
    for name in ('prompt_token_count', 'candidates_token_count', 'thoughts_token_count', 'tool_use_prompt_token_count'):
        count = getattr(metadata, name, None)
        if count is None:
            continue
        if type(count) is not int or not 0 <= count <= 10**12:
            return None
        parts.append(count)
    # Avoid double-counting cached tokens, which are part of prompt tokens.
    if sum(parts) > total:
        return None
    return total
