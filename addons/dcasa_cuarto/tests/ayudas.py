"""Ayuda de las pruebas: la categoría pública «Recámaras» que el sitio de MidaPTY no trae de fábrica."""


def categoria_recamaras(env):
    """La categoría ``website_dcasa.public_category_recamaras``.

    Si la tienda no la trae (el catálogo lo arma la dueña), se crea con ese mismo nombre técnico dentro de la prueba
    (se deshace con ella)."""
    categoria = env.ref('website_dcasa.public_category_recamaras', raise_if_not_found=False)
    if not categoria:
        categoria = env['product.public.category'].sudo().create({'name': 'Recámaras'})
        env['ir.model.data'].sudo().create({
            'module': 'website_dcasa', 'name': 'public_category_recamaras',
            'model': 'product.public.category', 'res_id': categoria.id, 'noupdate': True})
    return categoria
