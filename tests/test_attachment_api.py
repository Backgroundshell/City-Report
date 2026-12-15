"""Synthetic upload, link and private delivery milestone checks."""
from contextlib import closing
import http.client
import io
import json
import os
from pathlib import Path
import tempfile
import subprocess
import threading
import unittest
from unittest.mock import patch
import uuid
import zipfile
from PIL import Image
import app
import attachment_api as api
import attachment_store as storage


class AttachmentApiTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.addCleanup(self.temp.cleanup)
        root=Path(self.temp.name)
        for item in (patch.object(app,'DB_PATH',root/'fixture.db'),patch.dict(os.environ,{
            'DATABASE_URL':'','CITYREPORT_ATTACHMENT_MIN_FREE_BYTES':'1','CITYREPORT_ATTACHMENTS_DIR':str(root/'private')})):
            item.start();self.addCleanup(item.stop)
        app.init_db()
        self.server=app.ThreadingHTTPServer(('127.0.0.1',0),app.Handler)
        self.thread=threading.Thread(target=self.server.serve_forever,daemon=True);self.thread.start()
        self.addCleanup(self.stop)
        self.resident=self.login('jan@cityreport.local','CityReport123!')
        self.admin=self.login('anna@cityreport.local','CityReportAdmin123!')
        with closing(app.db()) as connection,connection:
            connection.execute("INSERT INTO users(name,email,role,password_hash) SELECT 'Other','other@example.invalid','Mieszkaniec',password_hash FROM users WHERE id=2")
        self.other=self.login('other@example.invalid','CityReport123!')

    def stop(self):
        self.server.shutdown();self.server.server_close();self.thread.join()

    def request(self,method,path,body=None,cookie=None,headers=None):
        client=http.client.HTTPConnection(*self.server.server_address,timeout=10)
        sent={'Cookie':cookie} if cookie else {}
        sent.update(headers or {})
        if isinstance(body,dict):body=json.dumps(body).encode();sent['Content-Type']='application/json'
        try:
            client.request(method,path,body,sent);response=client.getresponse()
            return response.status,dict(response.getheaders()),response.read()
        finally:client.close()

    def login(self,email,password):
        status,headers,_=self.request('POST','/api/login',{'email':email,'password':password})
        self.assertEqual(status,200);return headers['Set-Cookie'].split(';')[0]

    def upload(self,body=b'private evidence',cookie=None,name='fixture.txt',media='text/plain'):
        return self.request('POST','/api/reports/1/attachments',body,cookie or self.resident,
                            {'Content-Type':media,'X-Filename':name})

    def test_upload_link_download_head_range_permissions_and_cancel(self):
        status,_,body=self.upload();self.assertEqual(status,201,body);item=json.loads(body)
        path='/api/attachments/'+item['id']
        self.assertEqual(self.request('GET',path,cookie=self.resident)[0],404)
        payload={'body':'Evidence caption','request_id':str(uuid.uuid4()),'attachments':[item['id']]}
        status,_,body=self.request('POST','/api/reports/1/messages',payload,self.resident)
        self.assertEqual(status,201,body)
        self.assertEqual(self.request('POST','/api/reports/1/messages',payload,self.resident)[0],200)
        self.assertEqual(self.request('GET',path)[0],401)
        self.assertEqual(self.request('GET',path,cookie=self.other)[0],404)
        for cookie in (self.resident,self.admin):
            status,headers,body=self.request('GET',path,cookie=cookie)
            self.assertEqual((status,body),(200,b'private evidence'))
            self.assertIn('attachment;',headers['Content-Disposition'])
            self.assertEqual(headers['X-Content-Type-Options'],'nosniff')
            status,headers,body=self.request('HEAD',path,cookie=cookie)
            self.assertEqual((status,body),(200,b''));self.assertEqual(int(headers['Content-Length']),16)
            self.assertEqual(self.request('GET',path,cookie=cookie,headers={'Range':'bytes=0-6'})[2],b'private')
            self.assertEqual(self.request('GET',path,cookie=cookie,headers={'Range':'bytes=-8'})[2],b'evidence')
            self.assertEqual(self.request('GET',path,cookie=cookie,headers={'Range':'bytes=999-'})[0],416)
            self.assertEqual(self.request('GET',path,cookie=cookie,headers={'Range':'bytes=1-2,4-5'})[0],416)
        history=json.loads(self.request('GET','/api/reports/1/history',cookie=self.resident)[2])
        self.assertEqual(history['events'][-1]['attachments'],[item])
        status,_,body=self.upload();key=json.loads(body)['id']
        self.assertEqual(self.request('POST','/api/attachments/'+key+'/cancel',{},self.other)[0],404)
        self.assertEqual(self.request('POST','/api/attachments/'+key+'/cancel',{},self.resident)[0],200)
        self.assertEqual(app.rows('SELECT id FROM attachments WHERE id=?',(key,)),[])

    def test_spoofing_cross_origin_and_atomic_failed_link(self):
        self.assertEqual(self.upload(cookie=self.other)[0],404)
        self.assertEqual(self.upload(name='../fixture.txt')[0],400)
        self.assertEqual(self.upload(media='application/pdf')[0],415)
        self.assertEqual(self.upload(body=b'MZ executable')[0],415)
        self.assertEqual(self.request('POST','/api/reports/1/attachments',b'data',self.resident,
            {'Content-Type':'text/plain','X-Filename':'x.txt','Origin':'https://evil.invalid'})[0],403)
        item=json.loads(self.upload()[2]);before=app.rows('SELECT * FROM report_events')
        status,_,_=self.request('POST','/api/reports/1/messages',{'body':'forged',
            'request_id':str(uuid.uuid4()),'attachments':[item['id']]},self.admin)
        self.assertEqual(status,404);self.assertEqual(app.rows('SELECT * FROM report_events'),before)
        self.assertEqual(self.request('GET','/api/attachments/'+item['id'],cookie=self.admin)[0],404)

    def test_image_formats_text_pdf_docx_and_size_boundaries(self):
        root=Path(self.temp.name)
        for fmt,extension,media in (('JPEG','jpg','image/jpeg'),('PNG','png','image/png'),('WEBP','webp','image/webp')):
            image=io.BytesIO();Image.new('RGB',(16,16)).save(image,format=fmt)
            path=root/('image.'+extension);path.write_bytes(image.getvalue());api.validate(path,path.name,media)
            path.write_bytes(image.getvalue()+b'payload')
            with self.assertRaises(storage.StorageError):api.validate(path,path.name,media)
        pdf=b'%PDF-1.4\n';offset=len(pdf);pdf+=b'xref\n0 1\n0000000000 65535 f \ntrailer\n<< /Size 1 >>\nstartxref\n'+str(offset).encode()+b'\n%%EOF\n'
        path=root/'fixture.pdf';path.write_bytes(pdf);api.validate(path,path.name,'application/pdf')
        path.write_bytes(b'%PDF-1.4\ninvalid')
        with self.assertRaises(storage.StorageError):api.validate(path,path.name,'application/pdf')
        path=root/'fixture.docx'
        parts={'[Content_Types].xml':'<Types><Override PartName="/word/document.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml"/></Types>',
            '_rels/.rels':'<Relationships><Relationship Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="word/document.xml"/></Relationships>',
            'word/document.xml':'<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"><w:body/></w:document>'}
        with zipfile.ZipFile(path,'w') as archive:
            for name,value in parts.items():archive.writestr(name,value)
        api.validate(path,path.name,api.FORMATS['.docx'][0])
        with zipfile.ZipFile(path,'a') as archive:archive.writestr('../evil','data')
        with self.assertRaises(storage.StorageError):api.validate(path,path.name,api.FORMATS['.docx'][0])
        for extension,(media,kind) in api.FORMATS.items():
            for size in (1,api.limit(kind)-1,api.limit(kind)):self.assertEqual(api.file_type('fixture'+extension,media,size),kind)
            with self.assertRaises(storage.StorageError):api.file_type('fixture'+extension,media,api.limit(kind)+1)

    def test_real_video_containers_and_truncated_forged_videos(self):
        for extension,codec,media in (('mp4','mpeg4','video/mp4'),('mov','mpeg4','video/quicktime'),('webm','libvpx','video/webm')):
            path=Path(self.temp.name)/('fixture.'+extension)
            subprocess.run(['ffmpeg','-v','error','-f','lavfi','-i','color=size=16x16:rate=1',
                '-t','1','-c:v',codec,'-threads','1',str(path)],check=True,timeout=15,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
            api.validate(path,path.name,media)
            path.write_bytes(path.read_bytes()[:20])
            with self.assertRaises(storage.StorageError):api.validate(path,path.name,media)


if __name__=='__main__':unittest.main()
