"""One localized private notification per durable administrator report event."""
import html
import os
import re
from urllib.parse import urlparse
import mail_delivery as mail
import localization

TEXT={
 'pl':{'response':'Administrator odpowiedział','status':'Zmieniono status','resolved':'Zgłoszenie rozwiązane','rejected':'Zgłoszenie odrzucone','information':'Prośba o dodatkowe informacje','report':'Zgłoszenie','state':'Status','open':'Otwórz zgłoszenie po zalogowaniu'},
 'en':{'response':'Administrator response','status':'Status changed','resolved':'Report resolved','rejected':'Report rejected','information':'Additional information requested','report':'Report','state':'Status','open':'Sign in to open your report'},
 'uk':{'response':'Відповідь адміністратора','status':'Статус змінено','resolved':'Звернення вирішено','rejected':'Звернення відхилено','information':'Запит додаткової інформації','report':'Звернення','state':'Статус','open':'Увійдіть, щоб відкрити звернення'}}


def public_url():
    value=os.getenv('CITYREPORT_PUBLIC_URL','').rstrip('/')
    parsed=urlparse(value)
    local=parsed.hostname in ('localhost','127.0.0.1','::1')
    if not parsed.hostname or parsed.scheme not in ('http','https') or parsed.scheme!='https' and not local or parsed.username or parsed.password or parsed.query or parsed.fragment or parsed.path not in ('','/'):
        raise mail.MailError('public_url_unconfigured')
    return value


def enqueue_event(connection,report_id,event_id,*,recovery_key=None):
    if os.getenv('CITYREPORT_MAIL_TRANSPORT','disabled')!='smtp':return None
    row=connection.execute('''SELECT r.id AS report_id,r.title,r.status,u.* FROM reports r JOIN users u ON u.id=r.user_id WHERE r.id=?''',(report_id,)).fetchone()
    if row is None:return None
    owner=dict(row)
    if not owner.get('email_verified',1) or not owner.get('notify_reports',1):return None
    event=connection.execute('SELECT * FROM report_events WHERE id=? AND report_id=?',(event_id,report_id)).fetchone()
    if event is None or event['actor_role']!='administrator' or event['event_type'] not in ('message','status_changed'):return None
    event=dict(event)
    related=connection.execute("SELECT new_status FROM report_events WHERE related_event_id=? AND event_type='status_changed' ORDER BY id DESC LIMIT 1",(event_id,)).fetchone()
    changed=related['new_status'] if related else event.get('new_status') if event['event_type']=='status_changed' else None
    kind='information' if event.get('message_type')=='information_request' else 'resolved' if changed=='resolved' else 'rejected' if changed=='rejected' else 'status' if changed else 'response'
    if not owner.get('notify_'+kind,1):return None
    language=localization.locale(owner.get('locale'));labels=TEXT[language]
    title=owner['title'];safe_title=re.sub(r'[\r\n\x00]+',' ',title)[:120]
    status=localization.status_label(owner['status'],language)
    link=public_url()+'/#/reports/'+str(report_id)+'/history'
    subject=f"CityReport #{report_id}: {labels[kind]} — {safe_title}"[:200]
    body=f"{labels['report']} #{report_id}: {title}\n{labels[kind]}\n{labels['state']}: {status}\n\n{labels['open']}: {link}"
    document=f"<h1>{html.escape(labels[kind])}</h1><p>{html.escape(labels['report'])} #{report_id}: {html.escape(title)}</p><p>{html.escape(labels['state'])}: {html.escape(status)}</p><p><a href=\"{html.escape(link,quote=True)}\">{html.escape(labels['open'])}</a></p>"
    key='report-event:'+str(event_id)+((':recovery:'+recovery_key) if recovery_key else '')
    return mail.enqueue(connection,key,owner['email'],subject,body,document,kind='report')
