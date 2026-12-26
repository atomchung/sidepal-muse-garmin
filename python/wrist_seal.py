"""Words that only the assistant and the watch can read. The relay between them stores and forwards what it cannot open.

Each side makes a P-256 key pair when they pair and hands over the public half through the relay. ECDH and HMAC-SHA256
give both the same keys. A message is encrypted with AES-256-CBC, then authenticated with HMAC-SHA256. Only the
standard library, because nobody can install packages where the assistant runs. watch/Seal.mc is the other end.

The relay passes the public keys on, so one that is changed to swap them during a pairing could read along. The letters
in the QR code of the watch give that away: they stand for its key and do not come through the relay. Digits typed by
hand leave them out. What is already stored, and a pairing made before the change, stay closed either way.
"""
import base64
import hashlib
import hmac
import secrets

from wrist_core import is_sealed

MARK = 's1.'
BLOCK, STEP, TAG = 16, 64, 16  # Words are filled up to a multiple of STEP bytes, which hides how long they are.
WORDS = ('text', 'more', 'choices', 'replies')

PRIME = 2**256-2**224+2**192+2**96-1
ORDER = 0xffffffff00000000ffffffffffffffffbce6faada7179e84f3b9cac2fc632551
CURVE_B = 0x5ac635d8aa3a93e7b3ebbd55769886bc651d06b0cc53b0f63bce3c3e27d2604b
BASE = (0x6b17d1f2e12c4247f8bce6e563a440f277037d812deb33a0f4a13945d898c296,
        0x4fe342e2fe1a7f9b8ee7eb4a7c0f9e162bce33576b315ececbb6406837bf51f5)


def add_points(a, b):
    if a is None or b is None:
        return a or b
    if a[0] == b[0]:
        if (a[1]+b[1]) % PRIME == 0:
            return None
        slope = (3*a[0]*a[0]-3)*pow(2*a[1], -1, PRIME)
    else:
        slope = (b[1]-a[1])*pow(b[0]-a[0], -1, PRIME)
    x = (slope*slope-a[0]-b[0]) % PRIME
    return x, (slope*(a[0]-x)-a[1]) % PRIME


def multiply(number, point):
    result = None
    while number:
        if number & 1:
            result = add_points(result, point)
        point, number = add_points(point, point), number >> 1
    return result


def new_private():
    return base64.b64encode((1+secrets.randbelow(ORDER-1)).to_bytes(32, 'big')).decode()


def public_of(private):
    """64 bytes in base64: x, then y, each with its highest byte first."""
    x, y = multiply(int.from_bytes(base64.b64decode(private), 'big'), BASE)
    return base64.b64encode(x.to_bytes(32, 'big')+y.to_bytes(32, 'big')).decode()


def read_public(key):
    """The point, refused when it is not on the curve: such a key could make a secret that others can guess."""
    raw = base64.b64decode(key, validate=True) if isinstance(key, str) else b''
    point = int.from_bytes(raw[:32], 'big'), int.from_bytes(raw[32:], 'big')
    if (len(raw) != 64 or max(point) >= PRIME
            or (point[1]*point[1]-point[0]**3+3*point[0]-CURVE_B) % PRIME):
        raise ValueError('invalid_public_key')
    return point


def print_of(key):
    """Twelve letters that stand for a public key. The watch shows them inside its QR code, past the relay."""
    digest = hmac.digest(b'sidepal code 1', base64.b64decode(key), 'sha256')
    return base64.b32encode(digest[:10]).decode()[:12]


def agree(private, watch, assistant, theirs):
    """The three keys of one pairing. theirs is the public key of the other side: watch or assistant."""
    x = multiply(int.from_bytes(base64.b64decode(private), 'big'), read_public(theirs))[0]
    root = hmac.digest(b'sidepal words 1', x.to_bytes(32, 'big'), 'sha256')
    both = base64.b64decode(watch)+base64.b64decode(assistant)
    return {name: base64.b64encode(hmac.digest(root, name.encode()+both+b'\x01', 'sha256')).decode()
            for name in ('encrypt', 'check', 'start')}


def make_box():
    box, p, q = [0]*256, 1, 1
    while True:
        p ^= (p << 1 ^ (0x1b if p & 128 else 0)) & 255
        for shift in (1, 2, 4):
            q ^= q << shift & 255
        q ^= 9 if q & 128 else 0
        spread = q*0x101
        box[p] = (q ^ spread >> 7 ^ spread >> 6 ^ spread >> 5 ^ spread >> 4) & 255 ^ 0x63
        if p == 1:
            box[0] = 0x63
            return bytes(box)


BOX = make_box()
UNBOX = bytes(BOX.index(n) for n in range(256))
ROWS = [(n+4*(n % 4)) % 16 for n in range(16)]  # Where each byte of a block comes from when its rows shift.
UNROWS = [ROWS.index(n) for n in range(16)]


def times(a, b):
    """Multiply in the field of AES."""
    result = 0
    while b:
        result ^= a if b & 1 else 0
        a, b = (a << 1 ^ (0x11b if a & 128 else 0)), b >> 1
    return result


TIMES = {n: bytes(times(value, n) for value in range(256)) for n in (2, 3, 9, 11, 13, 14)}


def round_keys(key):
    words, factor = [key[n:n+4] for n in range(0, 32, 4)], 1
    while len(words) < 60:
        word = words[-1]
        if len(words) % 8 == 0:
            word = bytes(BOX[b] for b in word[1:]+word[:1])
            word, factor = bytes([word[0] ^ factor])+word[1:], times(factor, 2)
        elif len(words) % 8 == 4:
            word = bytes(BOX[b] for b in word)
        words.append(bytes(a ^ b for a, b in zip(words[-8], word)))
    return [b''.join(words[n:n+4]) for n in range(0, 60, 4)]


def xor(a, b):
    return bytes(x ^ y for x, y in zip(a, b))


def mix(block, factors):
    table = [TIMES.get(f) for f in factors]
    out = bytearray()
    for start in range(0, 16, 4):
        for row in range(4):
            value = 0
            for n in range(4):
                byte, lookup = block[start+n], table[(n-row) % 4]
                value ^= lookup[byte] if lookup else byte
            out.append(value)
    return bytes(out)


def encrypt_block(keys, block):
    block = xor(block, keys[0])
    for number, key in enumerate(keys[1:], 1):
        block = bytes(BOX[block[n]] for n in ROWS)
        block = xor(block if number == 14 else mix(block, (2, 3, 1, 1)), key)
    return block


def decrypt_block(keys, block):
    for number in range(14, 0, -1):
        block = xor(block, keys[number])
        block = block if number == 14 else mix(block, (14, 11, 13, 9))
        block = bytes(UNBOX[block[n]] for n in UNROWS)
    return xor(block, keys[0])


def encrypt(key, start, plain):
    keys, out = round_keys(key), [start]
    for n in range(0, len(plain), BLOCK):
        out.append(encrypt_block(keys, xor(plain[n:n+BLOCK], out[-1])))
    return b''.join(out[1:])


def decrypt(key, start, secret):
    keys, blocks = round_keys(key), [start]+[secret[n:n+BLOCK] for n in range(0, len(secret), BLOCK)]
    return b''.join(xor(decrypt_block(keys, block), before) for before, block in zip(blocks, blocks[1:]))


def seal(keys, part, name):
    """One line in the form that the relay gets: the words in one sealed text, and choices that only say there are two.
    The same line under the same name always looks the same, so that a request can be sent again."""
    if not part.keys() & set(WORDS):
        return part
    choices, replies = part.get('choices') or ['', ''], part.get('replies') or ['', '']
    lines = [part.get('text'), part.get('more') or '', *choices, *(line or '' for line in replies)]
    if not lines[0] or len(lines) != 6 or any('\n' in line for line in lines):  # One line each, or none of it leaves.
        raise ValueError('invalid_text')
    plain = '\n'.join(lines).encode()
    plain += b'\n'*(-len(plain) % STEP)
    code = {name: base64.b64decode(key) for name, key in keys.items()}
    start = hmac.digest(code['start'], name.encode()+b'\n'+plain, 'sha256')[:BLOCK]
    body = start+encrypt(code['encrypt'], start, plain)
    body += hmac.digest(code['check'], body, 'sha256')[:TAG]
    hidden = {k: v for k, v in part.items() if k not in WORDS}
    return dict(hidden, text=MARK+base64.b64encode(body).decode(), **({'choices': ['1', '2']} if 'choices' in part else {}))


def unseal(keys, text):
    """The words of one sealed text as the fields they came from. ValueError when it was changed or is not for these keys."""
    raw = base64.b64decode(text[len(MARK):], validate=True)
    body, tag = raw[:-TAG], raw[-TAG:]
    if (len(body) <= BLOCK or len(body) % BLOCK
            or not hmac.compare_digest(tag, hmac.digest(base64.b64decode(keys['check']), body, 'sha256')[:TAG])):
        raise ValueError('sealed_for_another_pairing')
    lines = decrypt(base64.b64decode(keys['encrypt']), body[:BLOCK], body[BLOCK:]).decode().split('\n')
    lines += ['']*(6-len(lines))
    return dict(text=lines[0], **({'more': lines[1]} if lines[1] else {}), **({'choices': lines[2:4]} if lines[2] else {}),
                **({'replies': [line or None for line in lines[4:6]]} if any(lines[4:6]) else {}))


def seal_body(keys, body):
    """A request with every line in it sealed. Muse picks the name of a request and may put its subject there, so
    another one goes out. The name of a greeting comes from the relay and says nothing."""
    name = body.get('requestId', '')
    body = seal(keys, body, name)
    if name and not (name.startswith('greet-') and name[6:].isascii() and name[6:].isdigit()):
        body = dict(body, requestId='r-'+hmac.digest(base64.b64decode(keys['start']), b'name\n'+name.encode(), 'sha256').hex()[:32])
    if 'later' in body:
        body['later'] = [seal(keys, line, name+'/'+str(n)) for n, line in enumerate(body['later'])]
    return body


def open_answer(keys, value):
    """What the relay said, with every sealed line in it readable again, and the answer under its own name."""
    if isinstance(value, list):
        return [open_answer(keys, item) for item in value]
    if not isinstance(value, dict):
        return value
    value = {k: open_answer(keys, v) for k, v in value.items()}
    if is_sealed(value.get('text')):
        try:
            words = unseal(keys, value['text'])
        except ValueError:
            words = dict(text='(unreadable)')
        replies, choices = words.pop('replies', None), words.get('choices')
        value = {k: v for k, v in value.items() if k not in WORDS}  # Words beside the sealed ones are not from Muse.
        value.update(words)
        answer = value.get('answer')
        if choices and isinstance(answer, str):
            value['answer'] = choices[('1', '2').index(answer)]
        elif choices and isinstance(answer, dict):
            index = (0, 1).index(answer['choiceIndex'])
            value['answer'] = dict(answer, label=choices[index],
                                   **({'plannedReply': replies[index]} if replies and replies[index] else {}))
    return value
