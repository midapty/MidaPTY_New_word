# Uso: odoo-bin shell -d COPIA_DE_LA_BASE < este_archivo.py   (SOLO en una copia: crea clientes y pedidos de prueba)
# Genera pedidos de prueba en una copia de final_cap: 3000 pedidos (2 líneas), 1500 confirmados, 400 facturados hoy.
import random
import time

random.seed(7)
t0=time.time()
Partner=env['res.partner']; SO=env['sale.order']; Prod=env['product.product']
prods=Prod.search([('sale_ok','=',True),('type','=','consu'),('list_price','>',0)],limit=80)
print('productos',len(prods))
clientes=Partner.create([{'name':'Cliente %d'%i,'phone':'6%07d'%(2000000+i),'email':'c%d@example.com'%i} for i in range(500)])
print('clientes',time.time()-t0)
vend=env['res.users'].search([('login','in',('ventas@midapty.example','gerencia@midapty.example'))])
vals=[]
for i in range(3000):
    vals.append({'partner_id':random.choice(clientes).id,'user_id':random.choice(vend).id,
        'order_line':[(0,0,{'product_id':random.choice(prods).id,'product_uom_qty':random.randint(1,3)}) for _ in range(2)]})
for k in range(0,3000,500):
    SO.create(vals[k:k+500]); env.cr.commit(); print('creados',k+500,time.time()-t0)
pedidos=SO.search([('state','=','draft'),('partner_id','in',clientes.ids)],limit=1500)
for k in range(0,len(pedidos),250):
    pedidos[k:k+250].action_confirm(); env.cr.commit(); print('confirmados',k+250,time.time()-t0)
conf=SO.search([('state','=','sale'),('partner_id','in',clientes.ids)],limit=400)
for k in range(0,len(conf),100):
    inv=conf[k:k+100]._create_invoices(); inv.action_post(); env.cr.commit(); print('facturados',k+100,time.time()-t0)
print('pedidos',SO.search_count([]),'facturas',env['account.move'].search_count([('move_type','=','out_invoice'),('state','=','posted')]))
