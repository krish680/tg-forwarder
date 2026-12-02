import re
from app.db.models import RuleTransform

def apply_caption_transform(text: str | None, transform: RuleTransform | None) -> str | None:
    if not transform:
        return text

    content = "" if transform.caption_override is not None else (text or "")

    if transform.caption_override is not None:
        content = transform.caption_override
    else:
        if transform.remove_links and content:
            content = re.sub(r'https?://\S+|www\.\S+', '', content)

        if transform.remove_hashtags and content:
            content = re.sub(r'#\w+', '', content)

        if transform.replace_pairs_json and content:
            for pair in transform.replace_pairs_json:
                if isinstance(pair, list) and len(pair) == 2:
                    old_word, new_word = pair[0], pair[1]
                    content = content.replace(old_word, new_word)

        if transform.remove_words_json and content:
            for word in transform.remove_words_json:
                content = content.replace(word, '')

    parts = []
    if transform.header_text:
        parts.append(transform.header_text)
    if content:
        parts.append(content.strip())
    if transform.footer_text:
        parts.append(transform.footer_text)

    final_text = "\n\n".join(parts) if parts else None
    
    if final_text and len(final_text) > 4000:
        final_text = final_text[:3997] + "..."

    return final_text
