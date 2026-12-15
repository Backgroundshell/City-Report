"""Synthetic recipients and injected transports; no external mail is sent."""
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
import json
import os
from pathlib import Path
import smtplib
import sqlite3
import sys
import tempfile
import threading
import unittest
from unittest.mock import patch

from cryptography.fernet import Fernet
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import mail_delivery as mail


class Collector:
    def __init__(self,error=None):self.messages=[];self.error=error
    def deliver(self,payload,message_id):
        if self.error:raise self.error
        self.messages.append((payload,message_id))


class MailDeliveryTests(unittest.TestCase):
    def setUp(self):
        directory=tempfile.TemporaryDirectory();self.addCleanup(directory.cleanup);self.path=Path(directory.name)/'outbox.db'
        environment=patch.dict(os.environ,{'CITYREPORT_MAIL_KEY':Fernet.generate_key().decode(),'CITYREPORT_MAIL_TRANSPORT':'disabled',
            'CITYREPORT_MAIL_MAX_ATTEMPTS':'5','CITYREPORT_MAIL_HOURLY_LIMIT':'100','CITYREPORT_MAIL_MAX_PENDING':'2000'})
        environment.start();self.addCleanup(environment.stop)
        with closing(self.connect()) as connection,connection:mail.migrate(connection)

    def connect(self):
        connection=sqlite3.connect(self.path,timeout=10);connection.row_factory=sqlite3.Row;return connection

    def queue(self,key='event-1',**options):
        with closing(self.connect()) as connection,connection:
            return mail.enqueue(connection,key,'synthetic@example.invalid','Synthetic subject','Secret code 000042',now=100,**options)

    def row(self):
        with closing(self.connect()) as connection:return dict(connection.execute('SELECT * FROM mail_outbox ORDER BY id LIMIT 1').fetchone())

    def test_payload_is_encrypted_deduplicated_and_transactional(self):
        first=self.queue();self.assertEqual(self.queue(),first)
        row=self.row();self.assertNotIn('000042',row['payload']);self.assertNotIn('example.invalid',row['payload'])
        self.assertEqual(json.loads(mail.cipher().decrypt(row['payload'].encode()))['text'],'Secret code 000042')
        with self.assertRaises(RuntimeError):
            with closing(self.connect()) as connection,connection:
                mail.enqueue(connection,'rollback','other@example.invalid','Subject','Body',now=100)
                raise RuntimeError('Controlled rollback')
        with closing(self.connect()) as connection:self.assertEqual(connection.execute('SELECT COUNT(*) FROM mail_outbox').fetchone()[0],1)

    def test_delivery_clears_payload_and_preserves_dedupe_after_restart(self):
        original=self.queue();collector=Collector()
        self.assertEqual(mail.run_batch(self.connect,transport=collector,now=100)['processed'],1)
        row=self.row();self.assertEqual(row['status'],'delivered');self.assertIsNone(row['payload'])
        self.assertEqual(row['attempts'],1);self.assertEqual(self.queue(),original)
        self.assertEqual(mail.run_batch(self.connect,transport=collector,now=101)['processed'],0)
        self.assertEqual(len(collector.messages),1)

    def test_retry_backoff_and_terminal_failure_are_bounded(self):
        self.queue();collector=Collector(mail.MailError('timeout',True))
        for attempt,timestamp in enumerate((100,160,280,520,1000),1):
            self.assertEqual(mail.run_batch(self.connect,transport=collector,now=timestamp)['processed'],1)
            self.assertEqual(self.row()['attempts'],attempt)
        row=self.row();self.assertEqual(row['status'],'failed');self.assertIsNone(row['payload']);self.assertEqual(row['last_error'],'timeout')
        self.assertEqual(mail.run_batch(self.connect,transport=collector,now=100000)['processed'],0)

    def test_expiry_erases_encrypted_code_even_when_delivery_is_disabled(self):
        self.queue(kind='verification',expires_at=700)
        self.assertEqual(mail.run_batch(self.connect,now=700)['status'],'disabled')
        self.assertEqual(self.row()['status'],'expired');self.assertIsNone(self.row()['payload'])

    def test_expired_worker_lease_recovers_with_the_same_message_identifier(self):
        self.queue();claimed=mail.claim(self.connect,100)
        self.assertIsNotNone(claimed);self.assertIsNone(mail.claim(self.connect,219))
        collector=Collector();self.assertEqual(mail.run_batch(self.connect,transport=collector,now=220)['processed'],1)
        self.assertEqual(self.row()['attempts'],2);self.assertEqual(collector.messages[0][1],claimed['message_id'])

    def test_two_workers_never_send_concurrently(self):
        self.queue('one');self.queue('two');started=threading.Event();release=threading.Event()
        class Blocking:
            def deliver(inner,payload,message_id):started.set();self.assertTrue(release.wait(5))
        with ThreadPoolExecutor(max_workers=2) as pool:
            first=pool.submit(mail.run_batch,self.connect,transport=Blocking(),now=100,limit=1)
            self.assertTrue(started.wait(5))
            second=pool.submit(mail.run_batch,self.connect,transport=Collector(),now=100,limit=1)
            self.assertEqual(second.result(timeout=3)['processed'],0)
            release.set();self.assertEqual(first.result(timeout=3)['processed'],1)

    def test_provider_budget_and_header_injection_are_enforced(self):
        self.queue('one');self.queue('two')
        with patch.dict(os.environ,{'CITYREPORT_MAIL_HOURLY_LIMIT':'1'}):
            self.assertEqual(mail.run_batch(self.connect,transport=Collector(),now=100)['processed'],1)
            self.assertEqual(mail.run_batch(self.connect,transport=Collector(),now=101)['processed'],0)
            self.assertEqual(mail.run_batch(self.connect,transport=Collector(),now=3600)['processed'],1)
        for recipient,subject in (('victim@example.invalid\r\nBcc: other@example.invalid','Subject'),('victim@example.invalid','Subject\nBcc: other')):
            with closing(self.connect()) as connection,connection:
                with self.assertRaises(mail.MailError):mail.enqueue(connection,'invalid',recipient,subject,'Body',now=100)

    def test_smtp_requires_tls_and_classifies_provider_errors_without_retaining_details(self):
        environment={'CITYREPORT_MAIL_FROM':'sender@example.invalid','CITYREPORT_SMTP_HOST':'smtp.example.invalid',
            'CITYREPORT_SMTP_PORT':'587','CITYREPORT_SMTP_SECURITY':'starttls','CITYREPORT_SMTP_USERNAME':'fixture-user',
            'CITYREPORT_SMTP_PASSWORD':'private-fixture-password','CITYREPORT_MAIL_TIMEOUT':'10'}
        payload={'to':'synthetic@example.invalid','subject':'Subject','text':'Body','html':'<p>Body</p>'}
        with patch.dict(os.environ,environment),patch.object(mail.smtplib,'SMTP') as smtp:
            mail.SMTP().deliver(payload,'<stable@example.invalid>')
            smtp.assert_called_once_with('smtp.example.invalid',587,timeout=10)
            self.assertEqual(smtp.return_value.starttls.call_count,1)
            smtp.return_value.login.assert_called_once_with('fixture-user','private-fixture-password')
            message=smtp.return_value.send_message.call_args.args[0]
            self.assertEqual(message['Message-ID'],'<stable@example.invalid>')
            smtp.return_value.send_message.side_effect=smtplib.SMTPDataError(451,b'private provider content')
            with self.assertRaises(mail.MailError) as caught:mail.SMTP().deliver(payload,'<stable@example.invalid>')
            self.assertTrue(caught.exception.retryable);self.assertEqual(str(caught.exception),'provider_rejected')
        with patch.dict(os.environ,{**environment,'CITYREPORT_SMTP_SECURITY':'plain'}):
            with self.assertRaises(mail.MailError):mail.SMTP()


if __name__=='__main__':unittest.main()
