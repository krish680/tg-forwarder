import re
from typing import Sequence
from app.db.models import RuleFilter

def check_keyword_filters(text: str | None, filters: Sequence[RuleFilter]) -> tuple[bool, str | None]:
    if not filters:
        return True, None

    text_to_check = text or ""
    
    includes = [f for f in filters if f.type == "include"]
    if includes:
        matched_inc = False
        for f in includes:
            pattern = f.pattern
            if not f.case_sensitive:
                if pattern.lower() in text_to_check.lower():
                    matched_inc = True
                    break
            else:
                if pattern in text_to_check:
                    matched_inc = True
                    break
        if not matched_inc:
            return False, "Missing required include keyword"

    excludes = [f for f in filters if f.type == "exclude"]
    for f in excludes:
        pattern = f.pattern
        if not f.case_sensitive:
            if pattern.lower() in text_to_check.lower():
                return False, f"Matched exclude keyword: {pattern}"
        else:
            if pattern in text_to_check:
                return False, f"Matched exclude keyword: {pattern}"

    regexes = [f for f in filters if f.type == "regex"]
    for f in regexes:
        flags = 0 if f.case_sensitive else re.IGNORECASE
        if re.search(f.pattern, text_to_check, flags=flags):
            return False, f"Matched regex exclude pattern: {f.pattern}"

    return True, None
