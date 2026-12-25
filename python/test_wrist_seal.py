"""The words of watch/tests/Sealed.mc from the other side, and what must never open."""
import base64
import unittest

from wrist_core import is_sealed
import wrist_seal as seal

WATCH, ASSISTANT = (base64.b64encode(bytes([n]*31+[n+1])).decode() for n in (7, 33))
WATCH_KEY = 'hJKL00kf/eetQqEaoT8dWHCxlmI07wL3/kJ7JCxf3kX7Xag3QaSAgaeuL3RR+gFUp4boRkhec+UrueFF0OBZkw=='
ASSISTANT_KEY = 'O6iUUo0BmLpZ7ScsYq8z/IqISKBPuX7xaqxfoGgxr+Xxif2MwS8bNrKw3I2OK1kzwl9WndyS0bTOySy9DwyonQ=='
KEYS = seal.agree(ASSISTANT, WATCH_KEY, ASSISTANT_KEY, WATCH_KEY)
ASK = dict(text='今天走了嗎？', more='長一點的說明 🐟', choices=['走了', '還沒'], replies=[None, '那等一下'])
SEALED_ASK = 's1.arif+8nRV52qxXRY1A28yFRItkHWlZ24R4+ibgoTOgBMOB/31HFVcHCHvIdaV6hE8vCrjLYDN2ERvCW6Hhhr2jt/biewjgKeYm/dmQWODad2HIugU4FEAZDofZA4OyWYG1E+WBpLT1JPDif9EVZsnshrLtS4XUHUH2DuEDEsX5yrDLySmCUjmkvCI/AzNivJ3MbSRQIaVJhhUy4iByOyWw=='
SEALED_LINE = 's1.IrIasr6U2R4/F0kpXXb8RG2Qr9W+1TIhN0M6oIkEKpnbQuz/lU1HuceZXKBNZLyg0VxlduTK+UDQHbGskkE+eHwJkQdxuB4f/98oMJZfaOe8s1eicJMcY//dR+58L5It'


class SealTests(unittest.TestCase):
    def test_standard_examples(self):
        """AES-256 from FIPS 197 and the key agreement on P-256 from RFC 5903."""
        keys = seal.round_keys(bytes(range(32)))
        plain = bytes.fromhex('00112233445566778899aabbccddeeff')
        self.assertEqual(seal.encrypt_block(keys, plain).hex(), '8ea2b7ca516745bfeafc49904b496089')
        self.assertEqual(seal.decrypt_block(keys, seal.encrypt_block(keys, plain)), plain)
        mine = 0xC88F01F510D9AC3F70A292DAA2316DE544E9AAB8AFE84049C62A9C57862D1433
        theirs = 0xC6EF9C5D78AE012A011164ACB397CE2088685D8F06BF9BE0B283AB46476BEE53
        shared = seal.multiply(mine, seal.multiply(theirs, seal.BASE))
        self.assertEqual(shared[0], 0xD6840F6B42F6EDAFD13116E0E12565202FEF8E9ECE7DCE03812464D04B9442DE)

    def test_both_sides_agree(self):
        self.assertEqual((seal.public_of(WATCH), seal.public_of(ASSISTANT)), (WATCH_KEY, ASSISTANT_KEY))
        self.assertEqual(KEYS, seal.agree(WATCH, WATCH_KEY, ASSISTANT_KEY, ASSISTANT_KEY))
        self.assertEqual(seal.print_of(WATCH_KEY), 'TO2NYFUAXW4M')  # The same in watch/tests/Scan.mc.
        a, b = seal.new_private(), seal.new_private()
        self.assertNotEqual(a, b)
        for bad in ('', None, 'x', base64.b64encode(b'\x01'*64).decode(), base64.b64encode(bytes(64)).decode()):
            with self.assertRaises(ValueError):
                seal.read_public(bad)

    def test_the_watch_tests_use_these_words(self):
        self.assertEqual(seal.seal(KEYS, ASK, 'one'), dict(text=SEALED_ASK, choices=['1', '2']))
        self.assertEqual(seal.seal(KEYS, dict(text='Hi'), 'two'), dict(text=SEALED_LINE))
        self.assertEqual(seal.unseal(KEYS, SEALED_ASK), ASK)
        self.assertEqual(seal.unseal(KEYS, SEALED_LINE), dict(text='Hi'))
        self.assertTrue(is_sealed(SEALED_LINE) and is_sealed(SEALED_ASK))

    def test_no_word_and_no_length_shows(self):
        body = seal.seal_body(KEYS, dict(ASK, requestId='walk-today', expression='smile', reactions=['cheer', None],
                                         later=[dict(after=3600, text='later line'), dict(after=7200, **{k: ASK[k] for k in ('text', 'choices')})]))
        self.assertEqual(set(body), {'requestId', 'expression', 'reactions', 'text', 'choices', 'later'})
        for word in ('walk', '今天', '說明', '走了', '還沒', '那等', 'later line'):
            self.assertNotIn(word, str(body))
        self.assertEqual(len({len(seal.seal(KEYS, dict(text='x'*n), 'r')['text']) for n in range(1, 58)}), 1)
        self.assertEqual(body['requestId'], seal.seal_body(KEYS, dict(requestId='walk-today'))['requestId'])
        self.assertEqual(seal.seal_body(KEYS, dict(requestId='greet-7')), dict(requestId='greet-7'))
        self.assertNotEqual(body['later'][1]['text'], seal.seal(KEYS, ASK, 'r')['text'])

    def test_a_request_sent_again_is_the_same(self):
        self.assertEqual(seal.seal(KEYS, ASK, 'one'), seal.seal(KEYS, ASK, 'one'))
        self.assertNotEqual(seal.seal(KEYS, ASK, 'one'), seal.seal(KEYS, ASK, 'other'))

    def test_changed_words_do_not_open(self):
        raw = base64.b64decode(SEALED_LINE[3:])
        for n in range(len(raw)):
            changed = raw[:n]+bytes([raw[n] ^ 1])+raw[n+1:]
            with self.assertRaises(ValueError):
                seal.unseal(KEYS, 's1.'+base64.b64encode(changed).decode())
        strange = seal.agree(seal.new_private(), WATCH_KEY, ASSISTANT_KEY, WATCH_KEY)
        with self.assertRaises(ValueError):
            seal.unseal(strange, SEALED_LINE)
        self.assertEqual(seal.open_answer(strange, dict(text=SEALED_LINE))['text'], '(unreadable)')

    def test_answers_get_their_words_back(self):
        row = dict(text=SEALED_ASK, choices=['1', '2'], answer=dict(choiceIndex=1, label='2'))
        opened = seal.open_answer(KEYS, dict(results=[row], messages=[dict(row, answer='1')], other='x'))
        self.assertEqual(opened['results'][0]['answer'], dict(choiceIndex=1, label='還沒', plannedReply='那等一下'))
        self.assertEqual(opened['messages'][0]['answer'], '走了')
        self.assertEqual((opened['results'][0]['choices'], opened['other']), (ASK['choices'], 'x'))
        for answer in ('0', '3', 'x', dict(choiceIndex=-1), dict(choiceIndex=2)):
            with self.assertRaises(ValueError):
                seal.open_answer(KEYS, dict(row, answer=answer))

    def test_words_beside_the_sealed_ones_are_dropped(self):
        forged = dict(text=SEALED_LINE, more='not from Muse', choices=['1', '2'], replies=['a', 'b'], id='q')
        self.assertEqual(seal.open_answer(KEYS, forged), dict(text='Hi', id='q'))

    def test_words_that_cannot_be_sealed_do_not_leave(self):
        for part in (dict(more='secret'), dict(choices=['a', 'b']), dict(replies=['a', None]), dict(text='one\ntwo'),
                     dict(text='x', choices=['a\nb', 'c'])):
            for body in (part, dict(later=[part])):
                with self.assertRaises(ValueError):
                    seal.seal_body(KEYS, body)


if __name__ == '__main__':
    unittest.main()
