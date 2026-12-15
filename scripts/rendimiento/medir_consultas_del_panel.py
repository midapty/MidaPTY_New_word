# Uso: odoo-bin shell -d COPIA_CON_PEDIDOS < este_archivo.py   (lee, no escribe): cuenta las consultas SQL de Inicio y de la lista de Pedidos
import re
import time

from lxml import etree

cr=env.cr
log=[]
orig=cr.execute
def timed(query,params=None,log_exceptions=True):
    t=time.perf_counter()
    r=orig(query,params,log_exceptions) if True else None
    log.append((time.perf_counter()-t, str(query)[:400] if not hasattr(query,'code') else str(query.code)[:400], params))
    return r
cr.execute=timed
def medir(nombre, fn, rep=3):
    ts=[];nq=[];slow=[]
    for i in range(rep):
        log.clear(); env.invalidate_all(); t=time.perf_counter(); fn(); ts.append(time.perf_counter()-t); nq.append(len(log))
        slow=sorted(log,key=lambda x:-x[0])[:3]
    print('%-55s %6.0f ms (mejor %5.0f) consultas=%d'%(nombre,sum(ts)/rep*1000,min(ts)*1000,nq[-1]))
    for s in slow:
        if s[0]>0.03: print('     lenta %.0f ms: %s'%(s[0]*1000, re.sub(r'\s+',' ',s[1])[:230]))
    return log
SO=env['sale.order']
act=env.ref('sale.action_orders') if env.ref('sale.action_orders',raise_if_not_found=False) else None
a=env['ir.actions.act_window'].browse(570); print('accion',a.name,a.domain,a.context)
dom=eval(a.domain or '[]'); ctx=eval(a.context or '{}',{'uid':env.uid,'context_today':lambda:None})
vid=a.view_ids.filtered(lambda v:v.view_mode=='list')[:1]
v=SO.get_views([[vid.view_id.id if vid else False,'list']])['views']['list']
arch=etree.fromstring(v['arch']); campos=[f.get('name') for f in arch.iter('field')]
print('campos de la lista:',len(campos),campos)
spec={}
for n in campos:
    f=SO._fields.get(n)
    if not f: continue
    spec[n]={'fields':{'display_name':{}}} if f.relational else {}
sess=SO.with_context(**{k:v for k,v in ctx.items() if k.startswith('default_')==False})
print('pedidos',SO.search_count([]))
medir('lista Pedidos: primeras 80 (web_search_read)',lambda: sess.web_search_read(dom,spec,limit=80,order='date_order desc, id desc'))
l=medir('lista Pedidos 80 filas (otra vez)',lambda: sess.web_search_read(dom,spec,limit=80,order='date_order desc, id desc'),rep=1)
import collections

forma=collections.Counter(); tiempo=collections.Counter()
for d,q,p in l:
    k=re.sub(r'\s+',' ',re.sub(r'(IN|=) \(?%s\)?|\d+','?',q))[:150]; forma[k]+=1; tiempo[k]+=d
print('--- formas de consulta más repetidas en la lista (80 filas):')
for k,c in forma.most_common(8): print('   %3d veces %5.0f ms  %s'%(c,tiempo[k]*1000,k))
T=env['dcasa.tablero']
medir('Inicio: obtener_datos (tablero completo)',lambda: T.obtener_datos(),rep=3)
medir('Inicio: ventas_del_periodo hoy',lambda: T.ventas_del_periodo('hoy'),rep=3)
medir('Inicio: ventas_del_periodo mes',lambda: T.ventas_del_periodo('mes'),rep=2)
medir('Inicio: grafica_de_ventas',lambda: T.grafica_de_ventas(),rep=2)
for m in ('_cifras_de_ventas','_lista_de_cotizaciones','_por_cobrar','_atencion','_entregas','_socios','_cobros_de_hoy'):
    pass
