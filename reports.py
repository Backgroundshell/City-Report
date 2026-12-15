"""Owned report listings and bounded, private image previews."""
import base64
import io
import hashlib
import json

from PIL import Image, ImageOps

import database
import localization
import validation


def list_reports(connection, user, query, language='pl'):
    allowed = {'q', 'status', 'sort', 'page', 'unread'}
    if set(query)-allowed or any(len(values)!=1 for values in query.values()):
        raise ValueError('Nieprawidłowe parametry listy zgłoszeń.')
    search = query.get('q', [''])[0].strip()
    status = query.get('status', ['all'])[0]
    order = query.get('sort', ['created'])[0]
    page_text = query.get('page', ['1'])[0]
    unread_only=query.get('unread',['0'])[0]
    if unread_only not in ('0','1'):raise ValueError('Invalid unread filter.')
    if len(search)>200 or status not in ('all', *localization.STATUS_LABELS) or order not in ('created','activity','status'):
        raise ValueError('Nieprawidłowy filtr lub sortowanie zgłoszeń.')
    if not page_text.isascii() or not page_text.isdecimal() or not 1<=int(page_text)<=100000:
        raise ValueError('Nieprawidłowa strona zgłoszeń.')
    page, size = int(page_text), 50
    # Ownership is enforced before searching or producing any preview URLs.
    items = [dict(row) for row in connection.execute('''SELECT r.id,r.user_id,r.title,r.description,
        r.address,r.status,r.status_code,r.created_at,r.updated_at,c.name category_name,
        c.color category_color,c.translation_key category_key,
        CASE WHEN r.photo_data IS NOT NULL AND r.photo_data<>'' THEN 1 ELSE 0 END has_photo,
        (SELECT MAX(e.created_at) FROM report_events e WHERE e.report_id=r.id
            AND e.event_type IN ('created','message','status_changed')) history_activity
        FROM reports r LEFT JOIN categories c ON c.id=r.category_id WHERE r.user_id=?''',(user['id'],))]
    needle = search.casefold()
    items = [item for item in items if (status=='all' or item['status_code']==status)
             and needle in ' '.join(str(item.get(key) or '') for key in ('id','title','description','address','category_name')).casefold()]
    if unread_only=='1':
        unread_ids=database.unread_messages(connection,user)
        items=[item for item in items if item['id'] in unread_ids]
    ranks = {code:index for index,code in enumerate(localization.STATUS_LABELS)}
    for item in items:
        item['latest_activity'] = max(value for value in (item['created_at'],item['updated_at'],item.pop('history_activity')) if value)
    items.sort(key=lambda item:item['id'], reverse=True)
    if order=='status':
        items.sort(key=lambda item:ranks.get(item['status_code'],99))
    else:
        items.sort(key=lambda item:item['created_at'] if order=='created' else item['latest_activity'],reverse=True)
    total = len(items)
    items = items[(page-1)*size:page*size]
    unread=database.unread_messages(connection,user,[item['id'] for item in items])
    for item in items:
        item.update(unread.get(item['id'],{'unread_count':0,'unread_attachments':False}))
        item['thumbnail_url'] = '/api/reports/'+str(item['id'])+'/thumbnail' if item.pop('has_photo') else None
        item['status_label'] = localization.status_label(item['status'],language)
        item['category_label'] = localization.category_label({'name':item['category_name'],'translation_key':item['category_key']},language)
    return {'reports':items,'total':total,'page':page,'page_size':size,'has_more':page*size<total}


def unread_summary(connection,user):
    if user['role']!='Mieszkaniec':raise database.HistoryError('Resident summary only.',403)
    unread=database.unread_messages(connection,user)
    latest=connection.execute('SELECT COALESCE(MAX(e.id),0) FROM report_events e JOIN reports r ON r.id=e.report_id WHERE r.user_id=?',(user['id'],)).fetchone()[0]
    version=hashlib.sha256(json.dumps([user['id'],unread,latest],sort_keys=True).encode()).hexdigest()
    return {'unread_count':sum(item['unread_count'] for item in unread.values()),'unread_reports':len(unread),'version':version}


def dashboard(connection,user,language='pl'):
    if user['role']!='Mieszkaniec':raise database.HistoryError('Resident dashboard only.',403)
    counts={'total':0,**{code:0 for code in localization.STATUS_LABELS}}
    for row in connection.execute('SELECT status_code,COUNT(*) amount FROM reports WHERE user_id=? GROUP BY status_code',(user['id'],)):
        counts['total']+=row['amount']
        if row['status_code'] in counts:counts[row['status_code']]=row['amount']
    recent=[dict(row) for row in connection.execute('''SELECT r.id,r.user_id,r.title,r.description,r.address,
        r.status,r.status_code,r.created_at,c.name category_name,c.color category_color,c.translation_key category_key
        FROM reports r LEFT JOIN categories c ON c.id=r.category_id WHERE r.user_id=? ORDER BY r.created_at DESC,r.id DESC LIMIT 6''',(user['id'],))]
    for item in recent:
        item['status_label']=localization.status_label(item['status'],language)
        item['category_label']=localization.category_label({'name':item['category_name'],'translation_key':item['category_key']},language)
    activity=[dict(row) for row in connection.execute('''SELECT e.id,e.report_id,e.event_type,e.new_status,e.created_at,r.title
        FROM report_events e JOIN reports r ON r.id=e.report_id WHERE r.user_id=?
        AND e.event_type IN ('created','message','status_changed') ORDER BY e.created_at DESC,e.id DESC LIMIT 8''',(user['id'],))]
    unread=[dict(row) for row in connection.execute('''SELECT r.id,r.title,COUNT(*) unread_count,SUM(COUNT(*)) OVER() total_unread
        FROM report_events e JOIN reports r ON r.id=e.report_id
        LEFT JOIN report_read_receipts seen ON seen.event_id=e.id AND seen.user_id=?
        WHERE r.user_id=? AND e.actor_role='administrator' AND e.event_type='message' AND seen.event_id IS NULL
        GROUP BY r.id,r.title ORDER BY MAX(e.created_at) DESC,r.id DESC LIMIT 6''',(user['id'],user['id']))]
    return {'metrics':counts,'recent_reports':recent,'activity':activity,
            'unread_reports':[{key:value for key,value in row.items() if key!='total_unread'} for row in unread],
            'unread_count':int(unread[0]['total_unread']) if unread else 0}


def photo_for_report(connection, report_id, user):
    database.authorized_report(connection,report_id,user)
    row = connection.execute('SELECT photo_data FROM reports WHERE id=?',(report_id,)).fetchone()
    if not row['photo_data']:
        raise database.HistoryError('Brak zdjęcia.',404)
    return row['photo_data']


def thumbnail(photo):
    validation.photo(photo)
    raw = base64.b64decode(photo.split(',',1)[1],validate=True)
    with Image.open(io.BytesIO(raw)) as image:
        image.seek(0)
        preview = ImageOps.exif_transpose(image)
        try:
            preview.thumbnail((320,240),Image.Resampling.LANCZOS)
            with preview.convert('RGB') as converted:
                # Create a clean image: previews contain no EXIF/profile metadata.
                with Image.new('RGB',converted.size) as clean:
                    clean.paste(converted)
                    output=io.BytesIO();clean.save(output,format='JPEG',quality=78)
                    return output.getvalue()
        finally:
            preview.close()
