"""Al instalar: los choferes que ya existían reciben su enlace de repartidor y su contacto para pagarles."""


def post_init_hook(env):
    env['dcasa.chofer'].with_context(active_test=False).search([])._preparar_cuentas()
