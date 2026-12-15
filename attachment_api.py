"""Bounded private attachment validation and HTTP delivery."""
import codecs
from contextlib import closing
import json
import os
from pathlib import Path
import re
import shutil
import struct
import subprocess
import sys
import time
from urllib.parse import quote, unquote
import warnings
import xml.etree.ElementTree as ET
import zipfile

from PIL import Image
import attachment_store as storage
import database
import security
import validation

FORMATS={'.jpg':('image/jpeg','image'),'.jpeg':('image/jpeg','image'),
 '.png':('image/png','image'),'.webp':('image/webp','image'),'.mp4':('video/mp4','video'),
 '.mov':('video/quicktime','video'),'.webm':('video/webm','video'),'.pdf':('application/pdf','document'),
 '.txt':('text/plain','document'),'.docx':('application/vnd.openxmlformats-officedocument.wordprocessingml.document','document')}


def limit(kind):
    value=int(os.getenv('CITYREPORT_ATTACHMENT_'+kind.upper()+'_BYTES',str({'image':10_000_000,'document':20_000_000,'video':100_000_000,'message':150_000_000}[kind])))
    if not 1<=value<=150_000_000:raise storage.StorageError('Invalid attachment size configuration.',503)
    return value


def file_type(filename,media,size):
    if not isinstance(filename,str) or not filename or len(filename)>255 or any(c in '/\\' or ord(c)<32 or ord(c)==127 for c in filename):
        raise storage.StorageError('Choose a valid filename.')
    expected=FORMATS.get(Path(filename).suffix.lower())
    if expected is None or expected[0]!=media:raise storage.StorageError('Filename and media type must match an allowed format.',415)
    if type(size) is not int or not 1<=size<=limit(expected[1]):raise storage.StorageError('Attachment exceeds its format limit.',413)
    return expected[1]


def _docx(path):
    # Bound central-directory allocation before constructing ZipFile objects.
    size=path.stat().st_size
    with path.open('rb') as source:
        source.seek(max(0,size-65557));tail=source.read(65557)
    index=tail.rfind(b'PK\x05\x06')
    if index<0 or index+22>len(tail):raise ValueError('Missing ZIP directory')
    disk,cd_disk,on_disk,count,cd_size,offset,comment=struct.unpack_from('<HHHHIIH',tail,index+4)
    if disk or cd_disk or on_disk!=count or not 1<=count<=512 or cd_size>524288 or offset+cd_size>size or index+22+comment!=len(tail):
        raise ValueError('Unbounded ZIP directory')
    core={}
    total=0
    with zipfile.ZipFile(path) as archive:
        if len(archive.infolist())!=count:raise ValueError('Invalid directory')
        names=set()
        for item in archive.infolist():
            name=item.filename
            if name in names or name.startswith('/') or '\\' in name or ':' in name or '..' in name.split('/') or (item.external_attr>>16)&0o170000==0o120000:
                raise ValueError('Unsafe ZIP path')
            names.add(name);total+=item.file_size
            if item.flag_bits&1 or item.compress_type not in (0,8) or item.file_size>32_000_000 or total>64_000_000 or item.file_size>max(1,item.compress_size)*200:
                raise ValueError('Unbounded ZIP member')
            if any(part in name.lower() for part in ('vbaproject','activex/','embeddings/')):raise ValueError('Active document content')
            if item.is_dir():continue
            parts=[];read=0
            with archive.open(item) as source:
                while chunk:=source.read(65536):
                    read+=len(chunk)
                    if read>item.file_size:raise ValueError('Invalid ZIP size')
                    if name in ('[Content_Types].xml','_rels/.rels','word/document.xml'):
                        if read>8_000_000:raise ValueError('XML limit')
                        parts.append(chunk)
            if parts:
                raw=b''.join(parts)
                if b'<!DOCTYPE' in raw.upper() or b'<!ENTITY' in raw.upper():raise ValueError('DTD denied')
                core[name]=ET.fromstring(raw)
    if len(core)!=3:raise ValueError('Missing DOCX parts')
    if not any(node.get('PartName')=='/word/document.xml' and node.get('ContentType')=='application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml' for node in core['[Content_Types].xml']):raise ValueError('Wrong document type')
    if not any(node.get('Target','').lstrip('/')=='word/document.xml' and node.get('TargetMode')!='External' and node.get('Type','').endswith('/officeDocument') for node in core['_rels/.rels']):raise ValueError('Missing document relation')
    if core['word/document.xml'].tag not in ('{http://schemas.openxmlformats.org/wordprocessingml/2006/main}document','{http://purl.oclc.org/ooxml/wordprocessingml/main}document'):raise ValueError('Wrong XML root')


def validate(path,filename,media):
    kind=file_type(filename,media,path.stat().st_size)
    try:
        with path.open('rb') as source:
            start=source.read(4096);source.seek(max(0,path.stat().st_size-4096));end=source.read(4096)
        if kind!='document' and zipfile.is_zipfile(path):raise ValueError('Compound ZIP media denied')
        if kind=='image':
            if b'%PDF-' in start:raise ValueError('Compound media denied')
            if media=='image/jpeg' and not (start.startswith(b'\xff\xd8') and end.endswith(b'\xff\xd9')):raise ValueError('JPEG framing')
            if media=='image/png' and not (start.startswith(b'\x89PNG\r\n\x1a\n') and end.endswith(b'\x00\x00\x00\x00IEND\xaeB`\x82')):raise ValueError('PNG framing')
            if media=='image/webp' and not (start[:4]==b'RIFF' and start[8:12]==b'WEBP' and int.from_bytes(start[4:8],'little')+8==path.stat().st_size):raise ValueError('WebP framing')
            with warnings.catch_warnings():
                warnings.simplefilter('error',Image.DecompressionBombWarning)
                with Image.open(path) as image:
                    if image.format!={'image/jpeg':'JPEG','image/png':'PNG','image/webp':'WEBP'}[media] or image.width*image.height>validation.MAX_IMAGE_PIXELS or getattr(image,'n_frames',1)!=1:raise ValueError('Image format or dimensions')
                    image.verify()
                with Image.open(path) as image:image.load()
        elif media=='text/plain':
            decoder=codecs.getincrementaldecoder('utf-8-sig')()
            with path.open('rb') as source:
                while chunk:=source.read(65536):
                    text=decoder.decode(chunk)
                    if any(ord(c)<32 and c not in '\t\n\r' for c in text):raise ValueError('Binary text')
                decoder.decode(b'',final=True)
            if start.lstrip().lower().startswith((b'mz',b'\x7felf',b'#!',b'<html',b'<!doctype',b'<script',b'%pdf-',b'pk\x03\x04')):raise ValueError('Renamed active content')
        elif media=='application/pdf':
            if not re.match(rb'%PDF-[12]\.[0-9][\r\n]',start) or not end.rstrip().endswith(b'%%EOF') or zipfile.is_zipfile(path):raise ValueError('PDF framing')
            match=re.search(rb'startxref\s+(\d+)\s+%%EOF\s*$',end)
            if not match:raise ValueError('PDF cross reference')
            offset=int(match[1])
            with path.open('rb') as source:
                if offset>=path.stat().st_size:raise ValueError('PDF offset')
                source.seek(offset);target=source.read(64)
            if not (target.startswith(b'xref') or re.match(rb'\d+\s+\d+\s+obj',target)):raise ValueError('PDF cross reference')
        elif media.endswith('wordprocessingml.document'):
            if not start.startswith(b'PK\x03\x04'):raise ValueError('ZIP signature')
            _docx(path)
        else:
            if media=='video/webm':
                if not start.startswith(b'\x1aE\xdf\xa3') or b'\x42\x82\x84webm' not in start:raise ValueError('WebM document type')
            else:
                position=0;boxes=set();brand=None
                with path.open('rb') as source:
                    for _ in range(4096):
                        if position==path.stat().st_size:break
                        source.seek(position);header=source.read(16)
                        if len(header)<8:raise ValueError('Truncated video box')
                        length=int.from_bytes(header[:4],'big');box=header[4:8];base=8
                        if length==1:length=int.from_bytes(header[8:16],'big');base=16
                        elif length==0:length=path.stat().st_size-position
                        if length<base or position+length>path.stat().st_size:raise ValueError('Invalid video box')
                        if box==b'ftyp':brand=header[base:base+4] if base==8 else source.read(4)
                        boxes.add(box);position+=length
                    else:raise ValueError('Video box limit')
                if not {b'mdat',b'moov'}<=boxes:raise ValueError('Incomplete video')
                if media=='video/mp4' and (b'ftyp' not in boxes or brand==b'qt  '):raise ValueError('MP4 type')
                if media=='video/quicktime' and brand not in (None,b'qt  '):raise ValueError('QuickTime type')
            if shutil.which('ffprobe') is None:raise storage.StorageError('Video validation requires FFmpeg/ffprobe on the server.',503)
            result=subprocess.run([sys.executable,'-B',str(Path(__file__).with_name('media_probe.py')),str(path)],stdout=subprocess.PIPE,stderr=subprocess.DEVNULL,timeout=10)
            if result.returncode or len(result.stdout)>16384:raise ValueError('Invalid video stream')
            info=json.loads(result.stdout)
            if not any(s.get('codec_type')=='video' and 0<s.get('width',0)<=8192 and 0<s.get('height',0)<=8192 for s in info.get('streams',[])):raise ValueError('Missing video stream')
    except storage.StorageError:raise
    except (OSError,ValueError,SyntaxError,ET.ParseError,zipfile.BadZipFile,RuntimeError,subprocess.TimeoutExpired,Image.DecompressionBombWarning,Image.DecompressionBombError):
        raise storage.StorageError('The file content does not match a supported, valid format.',415) from None


class Body:
    def __init__(self,source,size):
        self.source,self.remaining=source,size;self.deadline=time.monotonic()+180
    def read(self,size):
        if not self.remaining:return b''
        if time.monotonic()>self.deadline:raise storage.StorageError('Upload time limit reached. Retry the upload.',408)
        value=self.source.read(min(size,self.remaining));self.remaining-=len(value);return value


def upload(handler,report_id):
    import app
    handler.close_connection=True
    try:
        origin=handler.headers.get('Origin')
        from urllib.parse import urlparse
        if origin and urlparse(origin).netloc.lower()!=handler.headers.get('Host','').lower() or handler.headers.get('Sec-Fetch-Site') in ('cross-site','same-site'):
            return handler.send_json({'error':'Same-origin upload required.'},403)
        user=handler.current_user()
        if not user:return handler.send_json({'error':'Authentication required.'},401)
        client=security.client_address(handler.client_address[0],handler.headers.get('X-Forwarded-For'))
        handler.consume_limit('UPLOAD','client:'+client);handler.consume_limit('UPLOAD','user:'+str(user['id']))
        lengths=handler.headers.get_all('Content-Length',[])
        if handler.headers.get('Transfer-Encoding') or len(lengths)!=1 or not lengths[0].isdigit():raise storage.StorageError('A single Content-Length is required.')
        size=int(lengths[0]);filename=unquote(handler.headers.get('X-Filename',''),errors='strict');media=handler.headers.get_content_type()
        file_type(filename,media,size)
        with closing(app.db()) as connection:database.authorized_report(connection,report_id,user)
        with security.expensive_operation(app.db,'attachments',maximum=2):
            store=app.attachment_storage()
            metadata=store.stage(app.db,user,report_id,Body(handler.rfile,size),size,filename,media,validator=validate)
        return handler.send_json(public(metadata),201)
    except security.RateLimited as error:return handler.rate_limited(error)
    except (storage.StorageError,database.HistoryError) as error:return handler.send_json({'error':str(error)},error.status)
    except (OSError,ValueError):return handler.send_json({'error':'Unable to receive attachment.'},400)


def public(row):
    return {key:row[key] for key in ('id','filename','media_type','size')}


def download(handler,key,head=False):
    import app
    try:
        user=handler.current_user()
        if not user:return handler.send_json({'error':'Authentication required.'},401)
        client=security.client_address(handler.client_address[0],handler.headers.get('X-Forwarded-For'))
        handler.consume_limit('READ','client:'+client)
        with closing(app.db()) as connection:
            row=connection.execute("SELECT * FROM attachments WHERE id=? AND status='linked'",(key,)).fetchone()
            if row is None:raise storage.StorageError('Attachment not found.',404)
            database.authorized_report(connection,row['report_id'],user)
        with security.expensive_operation(app.db,'attachment-download',maximum=4),app.attachment_storage().open(key) as source:
            if os.fstat(source.fileno()).st_size!=row['size']:raise storage.StorageError('Attachment unavailable.',404)
            start,end=0,row['size']-1;status=200
            ranges=handler.headers.get_all('Range',[])
            if ranges:
                match=re.fullmatch(r'bytes=(\d{0,19})-(\d{0,19})',ranges[0]) if len(ranges)==1 else None
                if not match or not any(match.groups()):return handler.send_json({'error':'Invalid range.'},416,headers={'Content-Range':'bytes */'+str(row['size'])})
                if match[1]:start=int(match[1]);end=min(int(match[2]) if match[2] else end,end)
                else:start=max(0,row['size']-int(match[2]))
                if start>end:return handler.send_json({'error':'Unsatisfiable range.'},416,headers={'Content-Range':'bytes */'+str(row['size'])})
                status=206
            handler.send_response(status);handler.send_header('Content-Type',row['media_type'])
            handler.send_header('Content-Length',str(end-start+1));handler.send_header('Cache-Control','private, no-store')
            handler.send_header('Accept-Ranges','bytes')
            if status==206:handler.send_header('Content-Range',f"bytes {start}-{end}/{row['size']}")
            handler.send_header('Content-Disposition',"attachment; filename=\"attachment\"; filename*=UTF-8''"+quote(row['filename'],safe=''))
            handler.end_headers()
            if not head:
                source.seek(start);remaining=end-start+1
                while remaining:
                    chunk=source.read(min(65536,remaining))
                    if not chunk:break
                    handler.wfile.write(chunk);remaining-=len(chunk)
    except security.RateLimited as error:return handler.rate_limited(error)
    except (storage.StorageError,database.HistoryError) as error:return handler.send_json({'error':str(error)},error.status)
    except (FileNotFoundError,PermissionError):return handler.send_json({'error':'Attachment not found.'},404)
    except ConnectionError:pass


def cancel(handler,key):
    import app
    user=handler.current_user()
    if not user:return handler.send_json({'error':'Authentication required.'},401)
    with closing(app.db()) as connection,connection:
        store=app.attachment_storage();store._lock(connection)
        row=connection.execute("SELECT report_id FROM attachments WHERE id=? AND owner_id=? AND status='staged'",(key,user['id'])).fetchone()
        if row is None:return handler.send_json({'error':'Attachment not found.'},404)
        database.authorized_report(connection,row['report_id'],user)
        connection.execute('UPDATE attachments SET expires_at=0 WHERE id=?',(key,))
    store.cleanup(app.db)
    return handler.send_json({'ok':True})
