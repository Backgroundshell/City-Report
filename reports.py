"""Owned report listings and bounded, private image previews."""
import base64
import io
import hashlib
import json

from PIL import Image, ImageOps

import database
import localization
import validation
from datetime import datetime,timezone,timedelta


def list_reports(connection, user, query, language='pl'):
    allowed = {'q', 'status', 'sort', 'page', 'unread','until','revision'}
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
    # Filter/count/order in SQL; only a bounded page reaches Python.
    until=query.get('until',[None])[0]
    if until is not None and (not until.isascii() or not until.isdecimal() or not 0<=int(until)<=2**63-1):raise ValueError('Invalid pagination bound.')
    upper=int(until) if until is not None else connection.execute('SELECT COALESCE(MAX(id),0) FROM reports WHERE user_id=?',(user['id'],)).fetchone()[0]
    revision=pagination_revision(connection,user,upper,query.get('revision',[None])[0])
    conditions=['r.user_id=?','r.id<=?'];args=[user['id'],upper]
    if status!='all':conditions.append('r.status_code=?');args.append(status)
    if search:
        conditions.append("instr(lower(CAST(r.id AS TEXT)||' '||r.title||' '||r.description||' '||r.address||' '||COALESCE(c.name,'')),?)>0")
        args.append(search.lower())
    if unread_only=='1':
        conditions.append("EXISTS(SELECT 1 FROM report_events e WHERE e.report_id=r.id AND e.actor_role='administrator' AND e.event_type='message' AND NOT EXISTS(SELECT 1 FROM report_read_receipts seen WHERE seen.event_id=e.id AND seen.user_id=?))")
        args.append(user['id'])
    where=' WHERE '+' AND '.join(conditions)
    source=' FROM reports r LEFT JOIN categories c ON c.id=r.category_id'
    total=connection.execute('SELECT COUNT(*)'+source+where,tuple(args)).fetchone()[0]
    ordering={
        'created':'r.created_at DESC,r.id DESC',
        'activity':'latest_activity DESC,r.id DESC',
        'status':"CASE r.status_code WHEN 'new' THEN 0 WHEN 'in_progress' THEN 1 WHEN 'resolved' THEN 2 WHEN 'rejected' THEN 3 ELSE 99 END,r.id DESC"}[order]
    items=[dict(row) for row in connection.execute("""SELECT r.id,r.user_id,r.title,substr(r.description,1,320) description,
        r.address,r.status,r.status_code,r.created_at,r.updated_at,c.name category_name,
        c.color category_color,c.translation_key category_key,
        CASE WHEN r.photo_data IS NOT NULL AND r.photo_data<>'' THEN 1 ELSE 0 END has_photo,
        GREATEST(r.created_at,r.updated_at,COALESCE((SELECT MAX(e.created_at) FROM report_events e
            WHERE e.report_id=r.id AND e.event_type IN ('created','message','status_changed')),'')) latest_activity"""
        +source+where+' ORDER BY '+ordering+' LIMIT ? OFFSET ?',tuple(args)+(size,(page-1)*size))]
    unread=database.unread_messages(connection,user,[item['id'] for item in items])
    for item in items:
        item.update(unread.get(item['id'],{'unread_count':0,'unread_attachments':False}))
        item['thumbnail_url'] = '/api/reports/'+str(item['id'])+'/thumbnail' if item.pop('has_photo') else None
        item['status_label'] = localization.status_label(item['status'],language)
        item['category_label'] = localization.category_label({'name':item['category_name'],'translation_key':item['category_key']},language)
    return {'reports':items,'total':total,'page':page,'page_size':size,'has_more':page*size<total,'until':upper,'revision':revision}


def overview_page(connection,user,query,language='pl'):
    if set(query)-{'q','status','sort','page','until','revision'} or any(len(values)!=1 for values in query.values()):raise ValueError('Invalid overview query.')
    page=query.get('page',['1'])[0];search=query.get('q',[''])[0].strip();status=query.get('status',['all'])[0];order=query.get('sort',['date-desc'])[0]
    if not page.isascii() or not page.isdecimal() or not 1<=int(page)<=100000 or len(search)>200 or status not in ('all',*localization.STATUS_LABELS):raise ValueError('Invalid overview filter.')
    category_parts=[];category_args=[]
    for code,label in localization.CATEGORY_LABELS.items():
        category_parts.append('WHEN c.translation_key=? AND c.name=? THEN ?')
        category_args.extend((code,label,localization.translate('category.'+code,language)))
    category_sql='CASE '+' '.join(category_parts)+' ELSE c.name END'
    fields={'date':'r.created_at','priority':"CASE r.priority WHEN 'critical' THEN 0 WHEN 'high' THEN 1 WHEN 'medium' THEN 2 ELSE 3 END",'status':"CASE r.status_code WHEN 'new' THEN 0 WHEN 'in_progress' THEN 1 WHEN 'resolved' THEN 2 WHEN 'rejected' THEN 3 ELSE 99 END",'title':'lower(r.title)','category_name':'lower('+category_sql+')'}
    choices={field+'-'+direction:sql+' '+direction.upper()+',r.id DESC' for field,sql in fields.items() for direction in ('asc','desc')}
    if order not in choices:raise ValueError('Invalid overview sort.')
    admin=user['role']=='Administrator';owner='' if admin else ' WHERE user_id=?';owner_args=() if admin else (user['id'],)
    counts=connection.execute('SELECT COUNT(*) total,COALESCE(MAX(id),0) upper_id FROM reports'+owner,owner_args).fetchone()
    until=query.get('until',[str(counts['upper_id'])])[0]
    if not until.isascii() or not until.isdecimal() or not 0<=int(until)<=2**63-1:raise ValueError('Invalid pagination bound.')
    metrics={'reports':counts['total'],'new':0,'progress':0,'resolved':0,'rejected':0}
    for row in connection.execute('SELECT status_code,COUNT(*) amount FROM reports'+owner+' GROUP BY status_code',owner_args):
        code='progress' if row['status_code']=='in_progress' else row['status_code']
        if code in metrics:metrics[code]=row['amount']
    revision=pagination_revision(connection,user,int(until),query.get('revision',[None])[0])
    conditions=['r.id<=?'];args=[int(until)]
    if not admin:conditions.append('r.user_id=?');args.append(user['id'])
    if status!='all':conditions.append('r.status_code=?');args.append(status)
    if search:
        conditions.append("instr(lower(CAST(r.id AS TEXT)||' '||r.title||' '||r.address||' '||COALESCE(("+category_sql+"),'')),?)>0");args.extend(category_args);args.append(search.lower())
    source=' FROM reports r LEFT JOIN categories c ON c.id=r.category_id JOIN users u ON u.id=r.user_id WHERE '+' AND '.join(conditions)
    total=connection.execute('SELECT COUNT(*)'+source,tuple(args)).fetchone()[0]
    extra=',u.name author_name,r.priority,r.priority_source,r.priority_reason,r.priority_version' if admin else ''
    items=[dict(row) for row in connection.execute('''SELECT r.id,r.user_id,r.category_id,r.title,substr(r.description,1,320) description,r.address,r.latitude,r.longitude,
        r.status,r.status_code,r.status_version,r.photo_name,r.created_at,r.updated_at,c.name category_name,c.color category_color,
        c.translation_key category_key'''+extra+source+' ORDER BY '+choices[order]+' LIMIT 50 OFFSET ?',tuple(args)+(tuple(category_args) if order.startswith('category_name-') else ())+((int(page)-1)*50,))]
    return items,metrics,{'page':int(page),'page_size':50,'total':total,'has_more':int(page)*50<total,'until':int(until),'revision':revision}


def unread_summary(connection,user):
    if user['role']!='Mieszkaniec':raise database.HistoryError('Resident summary only.',403)
    row=connection.execute("""SELECT COUNT(*) unread_count,COUNT(DISTINCT e.report_id) unread_reports,
        COALESCE(MAX(e.id),0) latest FROM report_events e JOIN reports r ON r.id=e.report_id
        LEFT JOIN report_read_receipts seen ON seen.event_id=e.id AND seen.user_id=?
        WHERE r.user_id=? AND e.actor_role='administrator' AND e.event_type='message' AND seen.event_id IS NULL""",(user['id'],user['id'])).fetchone()
    version=hashlib.sha256(json.dumps([user['id'],row['unread_count'],row['unread_reports'],row['latest']]).encode()).hexdigest()
    return {'unread_count':row['unread_count'],'unread_reports':row['unread_reports'],'version':version}



def dashboard(connection,user,language='pl'):
    if user['role']!='Mieszkaniec':raise database.HistoryError('Resident dashboard only.',403)
    counts={'total':0,**{code:0 for code in localization.STATUS_LABELS}}
    for row in connection.execute('SELECT status_code,COUNT(*) amount FROM reports WHERE user_id=? GROUP BY status_code',(user['id'],)):
        counts['total']+=row['amount']
        if row['status_code'] in counts:counts[row['status_code']]=row['amount']
    recent=[dict(row) for row in connection.execute('''SELECT r.id,r.user_id,r.title,substr(r.description,1,320) description,r.address,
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


def administrator_summary(connection):
    latest=[dict(row) for row in connection.execute("""SELECT r.id,r.title,r.address,r.status,r.status_code,
        r.created_at FROM reports r ORDER BY r.created_at DESC,r.id DESC LIMIT 5""")]
    categories={str(row['category_id']):row['amount'] for row in connection.execute(
        'SELECT category_id,COUNT(*) amount FROM reports GROUP BY category_id')}
    days=[dict(row) for row in connection.execute('''SELECT substr(created_at,1,10) AS "day",COUNT(*) amount
        FROM reports WHERE created_at>=? GROUP BY substr(created_at,1,10)''',
        ((datetime.now(timezone.utc)-timedelta(days=14)).date().isoformat(),))]
    return {'latest':latest,'categories':categories,'days':days}


def pagination_revision(connection,user,upper,expected=None):
    scope='r.id<=?'+('' if user['role']=='Administrator' else ' AND r.user_id=?')
    args=(upper,) if user['role']=='Administrator' else (upper,user['id'])
    rows=[]
    for query in (
        'SELECT COUNT(*) amount,COALESCE(SUM(r.id),0) ids,COALESCE(SUM(r.status_version),0) statuses,COALESCE(SUM(r.priority_version),0) priorities,MAX(r.updated_at) latest FROM reports r WHERE ',
        'SELECT COUNT(*),COALESCE(MAX(e.id),0) FROM report_events e JOIN reports r ON r.id=e.report_id WHERE ',
        'SELECT COUNT(*) FROM report_read_receipts seen JOIN report_events e ON e.id=seen.event_id JOIN reports r ON r.id=e.report_id WHERE '):
        row=connection.execute(query+scope,args).fetchone()
        rows.append([str(value) for value in (row.values() if isinstance(row,dict) else tuple(row))])
    digest=hashlib.sha256(json.dumps([user['id'],user['role'],upper,rows]).encode()).hexdigest()
    if expected is not None and expected!=digest:
        raise database.HistoryError('The report list changed. Refresh the list before continuing.',409)
    return digest
