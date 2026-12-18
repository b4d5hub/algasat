"""Capture actual app UI using an isolated, explicitly fictional fixture database."""
import os,sys,threading,math,json
from pathlib import Path
from datetime import timedelta
from unittest.mock import patch
root=Path(__file__).resolve().parents[1]
(root/'.design-check').mkdir(exist_ok=True)
sys.path.insert(0,str(root/'backend'))
os.environ['DJANGO_SETTINGS_MODULE']='config.settings'
os.environ['ALGASAT_DB']=str(root/'.design-check/product-preview.sqlite3')
import django
django.setup()
from django.core.management import call_command
call_command('check');call_command('migrate',verbosity=0)
from django.utils import timezone
from django.contrib.auth import get_user_model
from django.test import Client
from portal.models import Workspace,Zone,Observation,PilotEnquiry
from portal.demo import DEMO_DATE,BULLETIN_FR,BULLETIN_AR
user,_=get_user_model().objects.get_or_create(username='product-preview',defaults={'email':'demo@example.invalid'})
w,_=Workspace.objects.update_or_create(user=user,defaults={'organisation':'Démonstration AlgaSat','plan':'pro','expires_on':DEMO_DATE+timedelta(days=365),'setup_complete':True,'channels':['email','telegram']})
zones=[]
for name,lat,lon,status,value in [('Zone A · exemple',30.40,-9.8,'watch',2.7),('Zone B · exemple',30.15,-9.9,'normal',1.3),('Zone C · exemple',30.70,-10.0,'priority',3.4)]:
 z,_=Zone.objects.update_or_create(workspace=w,name=name,defaults={'latitude':lat,'longitude':lon,'size':10,'baseline':'ready'})
 zones.append(z)
 for offset in range(60):
  day=DEMO_DATE-timedelta(days=59-offset)
  v=1.4+.24*math.sin(offset/5)+max(0,offset-48)*.1
  if offset==59:v=value
  Observation.objects.update_or_create(zone=z,revision=1,date=day,defaults={'chlorophyll':v,'quality':.1 if offset in [19,20,35] else .92,'median':1.5,'lower':1.0,'upper':1.9,'status':status,'bulletin_fr':BULLETIN_FR,'bulletin_ar':BULLETIN_AR})
client=Client();client.force_login(user);cookie=client.cookies['sessionid'].value
from django.core.wsgi import get_wsgi_application
from django.contrib.staticfiles.handlers import StaticFilesHandler
from wsgiref.simple_server import make_server,WSGIRequestHandler,WSGIServer
from socketserver import ThreadingMixIn
class Server(ThreadingMixIn,WSGIServer):daemon_threads=True
class Quiet(WSGIRequestHandler):
 def log_message(self,*a):pass
server=make_server('127.0.0.1',8768,StaticFilesHandler(get_wsgi_application()),server_class=Server,handler_class=Quiet)
threading.Thread(target=server.serve_forever,daemon=True).start()
from playwright.sync_api import sync_playwright
out=root/'frontend/assets/img/product';out.mkdir(parents=True,exist_ok=True)
errors=[]
with patch('django.utils.timezone.localdate',return_value=DEMO_DATE),sync_playwright() as p:
 browser=p.chromium.launch(channel='chrome',headless=True,args=['--no-proxy-server'])
 ctx=browser.new_context(viewport={'width':1280,'height':1000},device_scale_factor=1.5,reduced_motion='reduce')
 ctx.add_cookies([{'name':'sessionid','value':cookie,'domain':'127.0.0.1','path':'/'}])
 page=ctx.new_page();page.on('pageerror',lambda e:errors.append(str(e)))
 for lang in ['fr','ar']:
  page.goto('http://127.0.0.1:8768/dashboard/')
  if page.locator('html').get_attribute('lang')!=lang:
   page.locator('button[name="language"]').click();page.wait_for_load_state()
  page.evaluate('document.fonts.ready')
  page.wait_for_function("document.querySelector('.map-fallback').hidden")
  page.locator('.workspace').screenshot(path=str(out/f'dashboard-{lang}.png'))
  page.goto(f'http://127.0.0.1:8768/zones/{zones[0].pk}/')
  page.wait_for_function("document.querySelector('canvas') && !document.querySelector('canvas').hidden && Chart.getChart(document.querySelector('canvas'))")
  page.evaluate('document.fonts.ready')
  page.locator('.detail-boards > section').last.screenshot(path=str(out/f'history-{lang}.png'))
  page.goto('http://127.0.0.1:8768/account/')
  page.evaluate('document.fonts.ready')
  page.locator('#channels').screenshot(path=str(out/f'alerts-{lang}.png'))
 ctx.close()
 for lang in ['fr','ar']:
  ctx=browser.new_context(viewport={'width':1440,'height':1000},reduced_motion='reduce')
  page=ctx.new_page();page.on('pageerror',lambda e:errors.append(str(e)))
  page.goto('http://127.0.0.1:8768/')
  if lang=='ar':page.locator('button[name="language"]').click();page.wait_for_load_state()
  page.evaluate("async()=>{for(const i of document.images)i.loading='eager';await Promise.all([...document.images].map(i=>i.decode()));await document.fonts.ready;}")
  assert page.locator('.map-pin').count()==1,'Missing initial marker'
  assert page.locator('#selected-area').inner_text()=='100 km²'
  assert page.locator('input[name="plan"]').count()==0
  assert page.locator('#sample-bulletin details[open]').count()==2
  for width in [320,390,768,1024,1440]:
   page.set_viewport_size({'width':width,'height':1000})
   page.wait_for_timeout(150)
   assert page.evaluate('document.documentElement.scrollWidth <= innerWidth'),(lang,width,'overflow')
   assert page.evaluate("()=>{let m=document.querySelector('.zone-map').getBoundingClientRect(),i=document.querySelector('.leaflet-image-layer').getBoundingClientRect();return i.left<=m.left+2&&i.top<=m.top+2&&i.right>=m.right-2&&i.bottom>=m.bottom-2}"),(lang,width,'imagery gap')
  page.locator('#id_size').fill('12');page.locator('#id_size').dispatch_event('input')
  assert page.locator('#selected-area').inner_text()=='144 km²'
  page.locator('#id_latitude').fill('0');page.locator('#id_latitude').dispatch_event('change')
  assert page.locator('#preview-error').is_visible()
  page.locator('#id_latitude').fill('30.4');page.locator('#id_latitude').dispatch_event('change')
  assert not page.locator('#preview-error').is_visible()
  page.locator('#id_size').fill('10');page.locator('#id_size').dispatch_event('input')
  page.screenshot(path=str(root/f'.design-check/product-home-{lang}.png'),full_page=True)
  for route in ['/contact/','/terms/','/privacy/','/pricing/']:
   assert page.goto('http://127.0.0.1:8768'+route).status==200
  ctx.close()
 browser.close()
server.shutdown()
public=Client(HTTP_HOST='localhost')
count=PilotEnquiry.objects.count()
assert public.post('/contact/',{'email':'invalid'}).status_code==200
assert PilotEnquiry.objects.count()==count
r=public.post('/contact/',{'name':'Pilot test','email':'pilot@example.invalid','organisation':'Test','message':'A fictional verification request.'})
assert r.status_code==302 and PilotEnquiry.objects.count()==count+1
assert not errors,errors
print(json.dumps({'screenshots':6,'languages':['fr','ar'],'widths':[320,390,768,1024,1440],'map':'marker, bounds, resize, area and validation passed','contact':'invalid input rejected; valid request persisted','javascript_errors':errors},indent=2))

