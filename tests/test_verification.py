from contextlib import closing
from concurrent.futures import ThreadPoolExecutor
import json,os,sqlite3,tempfile,unittest
from pathlib import Path
from unittest.mock import patch
from cryptography.fernet import Fernet
import mail_delivery as mail
import verification as verify

class VerificationTests(unittest.TestCase):
    def setUp(self):
        directory=tempfile.TemporaryDirectory();self.addCleanup(directory.cleanup);self.path=Path(directory.name)/'fixture.db'
        env=patch.dict(os.environ,{'CITYREPORT_MAIL_KEY':Fernet.generate_key().decode()});env.start();self.addCleanup(env.stop)
        with closing(self.connect()) as c,c:
            c.execute('CREATE TABLE users(id INTEGER PRIMARY KEY,email TEXT,locale TEXT)')
            c.execute("INSERT INTO users VALUES(1,'old@example.invalid','pl')")
            mail.migrate(c);verify.migrate(c)
            c.execute("INSERT INTO users(id,email,locale,email_verified) VALUES(2,'new@example.invalid','en',0)")
    def connect(self):
        c=sqlite3.connect(self.path,timeout=10);c.row_factory=sqlite3.Row;return c
    def issue(self,code='000042',now=100):
        with closing(self.connect()) as c,c:return verify.issue(c,'new@example.invalid','en',now=now,generator=lambda:code)
    def consume(self,code,now=101,email='new@example.invalid'):
        with closing(self.connect()) as c,c:return verify.consume(c,email,code,now=now)
    def test_leading_zero_single_use_and_encrypted_outbox(self):
        self.issue()
        with closing(self.connect()) as c:
            row=c.execute('SELECT * FROM email_verifications').fetchone();self.assertNotEqual(row['digest'],'000042')
            encrypted=c.execute('SELECT payload FROM mail_outbox').fetchone()[0]
            self.assertNotIn('000042',encrypted)
            self.assertIn('000042',json.loads(mail.cipher().decrypt(encrypted.encode()))['text'])
        self.assertTrue(self.consume('000042'));self.assertFalse(self.consume('000042'))
        with closing(self.connect()) as c:self.assertIsNone(c.execute('SELECT payload FROM mail_outbox').fetchone()[0])
    def test_attempts_expiry_and_cross_account(self):
        self.issue();self.assertFalse(self.consume('000042',email='old@example.invalid'))
        for _ in range(5):self.assertFalse(self.consume('123456'))
        self.assertFalse(self.consume('000042'))
        self.issue(now=200);self.assertFalse(self.consume('000042',now=800))
    def test_cooldown_replacement_and_grandfathered_access(self):
        self.issue();self.assertEqual(self.issue('000043',159),'cooldown')
        self.assertEqual(self.issue('000043',160),'accepted')
        self.assertFalse(self.consume('000042',161));self.assertTrue(self.consume('000043',162))
        with closing(self.connect()) as c,c:
            verify.migrate(c);self.assertEqual(c.execute('SELECT email_verified FROM users WHERE id=1').fetchone()[0],1)
    def test_simultaneous_consumption_has_one_winner(self):
        self.issue()
        with ThreadPoolExecutor(max_workers=2) as pool:self.assertEqual(sorted(pool.map(lambda _:self.consume('000042'),range(2))),[False,True])
    def test_queue_failure_rolls_back_replacement(self):
        self.issue()
        with patch.object(mail,'enqueue',side_effect=mail.MailError('outbox_full')):
            with self.assertRaises(mail.MailError):self.issue('000043',160)
        self.assertTrue(self.consume('000042',161))
