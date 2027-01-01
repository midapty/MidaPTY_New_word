/**
 * «Buscar en todo» busca de verdad en todo (pedido del dueño, 2027-01-01: menos clics para lo de todos los días).
 *
 * El buscador de la barra de arriba (y Ctrl + K) abría la búsqueda de pantallas: escribir el nombre de una clienta
 * contestaba «no se encontró ningún menú» y había que ir a Clientes › Contactos, buscar ahí y abrir la ficha (4 pasos).
 * Ahora la misma caja trae además las fichas: clientes, productos y pedidos que coinciden con lo escrito (con el mismo
 * buscador de cada lista: nombre, celular, código…). Enter abre la ficha: 2 pasos.
 *
 *  · Se suma un proveedor a la búsqueda de pantallas («/»); las pantallas siguen saliendo igual, debajo.
 *  · Cada quien ve solo lo que puede ver: la búsqueda es la del servidor con sus permisos. Si un modelo no se le
 *    permite, no se vuelve a preguntar en esa sesión.
 *  · Desde 2 letras, con una espera corta entre teclas, y pocas filas por grupo: no carga al servidor.
 *
 * Contrato con el cliente web: registros `command_provider`, `command_categories` y `command_setup`, servicios `orm` y `action`.
 */
import { registry } from "@web/core/registry";
// Las pantallas («/») las registra el cliente web: este archivo va después, para poder cambiar sus textos.
import "@web/webclient/menus/menu_providers";

export const MINIMO_DE_LETRAS = 2;
export const FILAS_POR_GRUPO = 4;

/** Dónde se busca, en el orden en que se muestra. */
export const FICHAS = [
    { categoria: "dcasa_fichas_clientes", titulo: "Clientes", modelo: "res.partner" },
    { categoria: "dcasa_fichas_productos", titulo: "Productos", modelo: "product.template" },
    { categoria: "dcasa_fichas_pedidos", titulo: "Pedidos y cotizaciones", modelo: "sale.order" },
];

const categorias = registry.category("command_categories");
FICHAS.forEach((ficha, i) => {
    categorias.add(ficha.categoria, { namespace: "/", name: ficha.titulo }, { sequence: 1 + i });
});

registry.category("command_setup").add(
    "/",
    {
        debounceDelay: 250,
        emptyMessage: "No encontré nada con ese nombre. Prueba con otra palabra.",
        name: "clientes, productos, pedidos y pantallas",
        placeholder: "Busca un cliente, un producto, un pedido o una pantalla…",
    },
    { force: true }
);

// Los modelos que esta persona no puede leer: se pregunta una sola vez.
const sinPermiso = new Set();

registry.category("command_provider").add("dcasa_fichas", {
    namespace: "/",
    async provide(env, options) {
        const texto = (options.searchValue || "").trim();
        if (texto.length < MINIMO_DE_LETRAS) {
            return [];
        }
        const { orm, action } = env.services;
        const porFicha = await Promise.all(
            FICHAS.map(async (ficha) => {
                if (sinPermiso.has(ficha.modelo)) {
                    return [];
                }
                try {
                    const filas = await orm.silent.call(ficha.modelo, "name_search", [], {
                        name: texto,
                        limit: FILAS_POR_GRUPO,
                    });
                    return filas.map(([id, nombre]) => ({
                        category: ficha.categoria,
                        name: nombre,
                        action() {
                            return action.doAction({
                                type: "ir.actions.act_window",
                                res_model: ficha.modelo,
                                res_id: id,
                                views: [[false, "form"]],
                                target: "current",
                            });
                        },
                    }));
                } catch (error) {
                    // Sin permiso: no se pregunta más. Otra falla (se cayó la red): esta vez no hay fichas y ya.
                    if (/AccessError/.test(error?.exceptionName || error?.data?.name || "")) {
                        sinPermiso.add(ficha.modelo);
                    }
                    return [];
                }
            })
        );
        return porFicha.flat();
    },
});
