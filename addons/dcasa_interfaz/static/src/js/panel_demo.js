/**
 * PROVISIONAL. La forma EXACTA de `session_info['dcasa_panel']` (contrato A ↔ B, panel_shopify.md §6) con las
 * entradas que hoy existen en el menú. Solo se usa cuando el servidor todavía no entrega `session.dcasa_panel`
 * (panel.js). El paquete A lo entrega «ya filtrado por permisos»; aquí cada entrada sin `id` se busca por su `xmlid`
 * entre los menús que la persona ve (si no lo ve, no sale). Se borra cuando el paquete A está fusionado.
 */
export const PANEL_DEMO = {
    visibles_arriba: 7,
    grupos: [
        { clave: "inicio", nombre: "Inicio", icono: "house",
          apps: [{ xmlid: "dcasa_interfaz.menu_dcasa_inicio", nombre: "Inicio", icono: "house" }] },
        { clave: "pedidos", nombre: "Pedidos", icono: "shopping-bag",
          apps: [{ xmlid: "sale.sale_menu_root", nombre: "Pedidos", icono: "shopping-bag" }] },
        { clave: "envios", nombre: "Envíos", icono: "truck",
          apps: [{ xmlid: "dcasa_contabilidad.menu_envios_root", nombre: "Envíos", icono: "truck" }] },
        { clave: "productos", nombre: "Productos", icono: "tag",
          apps: [
              { xmlid: "sale.product_menu_catalog", nombre: "Productos", icono: "tag" },
              { xmlid: "stock.menu_stock_root", nombre: "Inventario", icono: "package" },
              { xmlid: "purchase.menu_purchase_root", nombre: "Compras", icono: "clipboard-list" },
          ] },
        { clave: "clientes", nombre: "Clientes", icono: "users",
          apps: [
              { xmlid: "contacts.menu_contacts", nombre: "Clientes", icono: "users" },
              { xmlid: "dcasa_socios.menu_dcasa_socios_root", nombre: "Socios", icono: "badge-percent" },
          ] },
        { clave: "marketing", nombre: "Marketing", icono: "megaphone",
          apps: [{ xmlid: "dcasa_marketing.menu_marketing", nombre: "Marketing", icono: "megaphone" }] },
        { clave: "analisis", nombre: "Análisis", icono: "chart-no-axes-column",
          apps: [{ xmlid: "dcasa_interfaz.menu_estadisticas", nombre: "Análisis", icono: "chart-no-axes-column" }] },
        { clave: "tienda", nombre: "Tienda online", icono: "store",
          apps: [
              { xmlid: "website.menu_website_configuration", nombre: "Sitio web", icono: "store" },
              { xmlid: "dcasa_conversaciones.menu_dcasa_conversaciones_root", nombre: "Conversaciones",
                icono: "message-circle" },
          ] },
        { clave: "finanzas", nombre: "Finanzas", icono: "landmark",
          apps: [
              { xmlid: "account.menu_finance", nombre: "Facturación", icono: "landmark" },
              { xmlid: "dcasa_nomina.menu_nomina_raiz", nombre: "Nómina", icono: "wallet" },
          ] },
    ],
    fijos: [
        { xmlid: "dcasa_guia.menu_guia", nombre: "Guía", icono: "book-open" },
        { xmlid: "dcasa_brian.menu_brian_raiz", nombre: "Brian", icono: "sparkles" },
        { xmlid: "base.menu_administration", nombre: "Ajustes", icono: "settings" },
    ],
};
