from .carga import cargar_catalogo


def _tommalo_post_init(env):
    """Carga al instalar, detrás del plan contable de Panamá si aún está pendiente (igual que dcasa_catalogo)."""
    pendiente = getattr(env.registry, '_auto_install_template', None)
    if pendiente:
        def plan_y_catalogo(env):
            pendiente(env)
            cargar_catalogo(env)
        env.registry._auto_install_template = plan_y_catalogo
    else:
        cargar_catalogo(env)
