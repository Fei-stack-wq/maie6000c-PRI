"""Filter clear positive clauses from the existing Chinese keyword fallback."""
import re


BOUNDARY = re.compile(r'[，,。.!！?？;；\n]|但是|不过|然而|可是|但|却')
NEGATED_DEFECT = re.compile(
    r'(?:没有|没|无|并无)(?:任何)?(?:质量)?(?:问题|破损|损坏|色差|开线|掉色|异味|卡顿)'
    r'|不慢|不卡(?:顿)?|不差'
)
POSITIVE = re.compile(
    r'好|不错|满意|舒适|舒服|方便|合适|正好|顺畅|结实|耐用|正常|很快|及时|准时|精细|完好'
    r'|(?:没有|没|无|并无)(?:任何)?(?:质量)?(?:问题|破损|损坏|色差|开线|掉色|异味|卡顿)'
    r'|不慢|不卡(?:顿)?|不差'
)
NEGATIVE = re.compile(
    r'差|坏|破|慢|卡|失望|有问题|无法|没法|不能|开线|掉色|断'
    r'|不(?:是|算)?(?:很|太)?(?:好|快|满意|舒适|舒服|方便|合适|够用|正常|顺畅)'
    r'|太[大小窄宽紧松重长短]|偏[大小窄宽]|没(?:有)?(?:那么|很)?(?:好|快)'
    r'|(?:没|没有|未).{0,5}(?:收到|到货)'
)


def find_keyword_complaint(body: str, keyword: str) -> tuple[int, int] | None:
    boundaries = list(BOUNDARY.finditer(body))
    for match in re.finditer(re.escape(keyword), body):
        left, right = 0, len(body)
        for boundary in boundaries:
            if boundary.end() <= match.start():
                left = boundary.end()
            elif boundary.start() >= match.end():
                right = boundary.start()
                break
        clause = body[left:right]
        if POSITIVE.search(clause) and not NEGATIVE.search(NEGATED_DEFECT.sub('', clause)):
            continue
        return match.span()
    return None
