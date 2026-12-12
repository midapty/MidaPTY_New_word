/**
 * Filtros rápidos: debajo del buscador de cada lista, los filtros que la pantalla ya trae
 * (Por pagar, Vencidas, Disponibles, Rango de precio…) como botones de un clic.
 *
 * Nada que armar: sin «campos», «operadores» ni condiciones. Un clic filtra, otro clic
 * quita el filtro; filtros del mismo grupo se suman (uno u otro), como en Odoo.
 *
 * En la lista de Productos, además, «Ordenar»: mayor o menor stock y mayor o menor precio, también de un clic
 * (marketing elige qué empujar en una campaña). Solo cambian el orden: los filtros y la categoría elegidos se
 * quedan, así «lámparas» + «Disponibles» + «Mayor stock» se arma en tres clics. Otro clic en el mismo botón vuelve
 * al orden de siempre.
 *
 * Y en Productos (lista y tarjetas), «Existencias: Por variante»: el interruptor que abre cada producto en sus medidas
 * y colores con lo que hay de cada una, y «Abrir todas» / «Cerrar todas» (js/variantes_en_lista.js). En el celular va en
 * su propia fila, encima de la de los filtros, para que se vea entero sin deslizar nada.
 */
import { Component, onWillStart, useState } from "@odoo/owl";
import { Domain } from "@web/core/domain";
import { useAutofocus, useBus, useService } from "@web/core/utils/hooks";
import { ControlPanel } from "@web/search/control_panel/control_panel";

const VISTAS = ["list", "kanban"];
const MAXIMO = 12;

/** Botones de orden por modelo (solo en la vista de lista, que es donde se ordena). */
export const ORDENES = {
    "product.template": [
        { clave: "stock_desc", etiqueta: "Mayor stock", campo: "dcasa_stock", asc: false },
        { clave: "stock_asc", etiqueta: "Menor stock", campo: "dcasa_stock", asc: true },
        { clave: "precio_desc", etiqueta: "Mayor precio", campo: "list_price", asc: false },
        { clave: "precio_asc", etiqueta: "Menor precio", campo: "list_price", asc: true },
    ],
};


/**
 * Pestañas con conteo y vistas guardadas (panel estilo Shopify): arriba de las listas de pedidos, cotizaciones y facturas,
 * «Todos · Por pagar · Pagados · Por enviar…», cada una con cuántos hay.
 *
 * Cada pestaña es un filtro OCULTO del buscador (views/sale_order_views.xml y forma_pago_views.xml, nombre `dcasa_tab_*`):
 * así la pestaña activa se ve como filtro en el buscador, se puede combinar con la búsqueda y se guarda como vista.
 * Aquí solo se dice qué pestañas lleva cada lista y en qué orden. Elegir una pestaña quita la anterior (y la vista guardada
 * que estuviera elegida); la pestaña «Todos» es la lista sin pestaña. La cuenta de cada una sale del servidor
 * (`search_count`) con el filtro fijo de la pantalla, no con lo que se escribió en el buscador.
 *
 * «+ Guardar vista» guarda lo que se ve ahora (pestaña, filtros y búsqueda) como favorito de Odoo y lo agrega como pestaña.
 */
export const PESTANAS = {
    // Pedidos: la pantalla abre en «Todos» (confirmados y cancelados). Las pestañas «En camino» y «Abono recibido» salen del
    // estado simple del pedido (dcasa_pedidos, que también les pone su filtro exacto): sin ese módulo no hay filtro
    // `dcasa_tab_en_camino` y la pestaña simplemente no sale (más abajo, los filtros que no existen se descartan).
    pedidos: {
        todos: "Todos",
        filtros: [
            "dcasa_tab_por_pagar", "dcasa_tab_con_abono", "dcasa_tab_pagados", "dcasa_tab_por_enviar",
            "dcasa_tab_en_camino", "dcasa_tab_entregados", "dcasa_tab_cancelados", "dcasa_tab_devueltos",
            "dcasa_tab_web", "dcasa_tab_contra_entrega",
        ],
    },
    // Ventas › Cotizaciones: abre en «Abiertas» (el filtro «Cotizaciones» de siempre: borradores y enviadas).
    cotizaciones: {
        todos: null,
        filtros: [
            ["draft", "Abiertas"], "dcasa_tab_borradores", "dcasa_tab_enviadas", "dcasa_tab_cancelados",
            "dcasa_tab_web",
        ],
    },
    // Ventas › Facturas (de clientes).
    facturas: {
        todos: "Todas",
        filtros: [
            "dcasa_tab_por_pagar", "dcasa_tab_pagadas", "dcasa_tab_con_abono", "dcasa_tab_vencidas",
            "dcasa_tab_borradores", "dcasa_tab_canceladas", "dcasa_tab_devueltas", "dcasa_tab_web",
        ],
    },
};

/** Qué juego de pestañas lleva esta lista (o `null`: ninguno). Solo lista y tarjetas de pedidos y facturas de clientes. */
export function vistaDePestanas(modelo) {
    const resModel = modelo?.resModel;
    if (resModel === "sale.order") {
        const nombres = new Set(Object.values(modelo.searchItems).map((item) => item.name));
        return nombres.has("dcasa_tab_por_pagar") ? (nombres.has("my_quotation") ? "cotizaciones" : "pedidos") : null;
    }
    if (resModel === "account.move") {
        const tipo = modelo.globalContext?.default_move_type || "";
        const hay = Object.values(modelo.searchItems).some((item) => item.name === "dcasa_tab_por_pagar");
        return hay && ["out_invoice", "out_refund", "out_receipt"].includes(tipo) ? "facturas" : null;
    }
    return null;
}

export class DcasaPestanas extends Component {
    static template = "dcasa_interfaz.Pestanas";
    static props = {};

    setup() {
        this.orm = useService("orm");
        this.action = useService("action");
        this.state = useState({ version: 0, cuentas: {}, guardando: false, nombre: "", error: "" });
        if (this.env.searchModel) {
            useBus(this.env.searchModel, "update", () => this.state.version++);
        }
        useAutofocus({ refName: "nombreVista" });
        onWillStart(() => this.contar());
    }

    get vista() {
        return VISTAS_ACTIVAS.includes(this.env.config?.viewType) ? vistaDePestanas(this.env.searchModel) : null;
    }

    /** Los filtros de pestaña de esta lista, en el orden de PESTANAS, y las vistas guardadas de la persona al final. */
    get pestanas() {
        this.state.version;
        const modelo = this.env.searchModel;
        const config = this.vista && PESTANAS[this.vista];
        if (!config) {
            return [];
        }
        const activos = new Set(modelo.query.map((q) => q.searchItemId));
        const porNombre = new Map(Object.values(modelo.searchItems).map((item) => [item.name, item]));
        const lista = [];
        const filtros = config.filtros
            .map((entrada) => {
                const [nombre, etiqueta] = Array.isArray(entrada) ? entrada : [entrada, null];
                const item = porNombre.get(nombre);
                return item && { item, etiqueta: etiqueta || item.description };
            })
            .filter(Boolean);
        if (config.todos) {
            lista.push({ clave: "todos", etiqueta: config.todos, item: null });
        }
        for (const { item, etiqueta } of filtros) {
            lista.push({ clave: item.name, etiqueta, item });
        }
        // Las vistas guardadas de la persona (las que ella guardó con «+»). Las compartidas que traen los módulos quedan en
        // «Favoritos» del buscador: así una vista de fábrica que repite una pestaña no sale dos veces.
        for (const favorito of modelo.getSearchItems((item) => item.type === "favorite" && item.userIds?.length === 1)) {
            lista.push({ clave: `vista_${favorito.id}`, etiqueta: favorito.description, item: favorito, vista: true });
        }
        const pestanasActivas = lista.filter((p) => p.item && activos.has(p.item.id));
        for (const pestana of lista) {
            pestana.activa = pestana.item ? activos.has(pestana.item.id) : pestanasActivas.length === 0;
            pestana.cuenta = this.state.cuentas[pestana.clave];
        }
        return lista;
    }

    /** Los nombres que las pestañas ya cubren: los chips de «Filtrar» no los repiten. */
    get hayPestanas() {
        return this.pestanas.length > 0;
    }

    _dominioDe(item) {
        const modelo = this.env.searchModel;
        const base = modelo.globalDomain || [];
        return item ? Domain.and([base, item.domain || []]).toList(modelo.domainEvalContext) : new Domain(base).toList(modelo.domainEvalContext);
    }

    async contar() {
        const modelo = this.env.searchModel;
        if (!modelo || !this.vista) {
            return;
        }
        const pedidas = this.pestanas;
        const resultados = await Promise.all(
            pedidas.map((p) =>
                this.orm
                    .searchCount(modelo.resModel, this._dominioDe(p.item), { context: modelo.globalContext })
                    .catch(() => undefined)
            )
        );
        const cuentas = {};
        pedidas.forEach((p, i) => (cuentas[p.clave] = resultados[i]));
        this.state.cuentas = cuentas;
    }

    elegir(pestana) {
        const modelo = this.env.searchModel;
        const propias = new Set(this.pestanas.filter((p) => p.item).map((p) => p.item.id));
        // Se quita la pestaña (o vista guardada) que estuviera elegida; otra vista guardada sustituye a todo lo demás.
        for (const consulta of [...modelo.query]) {
            if (propias.has(consulta.searchItemId) && consulta.searchItemId !== pestana.item?.id) {
                modelo.toggleSearchItem(consulta.searchItemId);
            }
        }
        if (pestana.item && !pestana.activa) {
            modelo.toggleSearchItem(pestana.item.id);
        }
    }

    abrirGuardar() {
        this.state.guardando = true;
        this.state.nombre = "";
        this.state.error = "";
    }

    cancelarGuardar() {
        this.state.guardando = false;
    }

    async guardar(ev) {
        ev?.preventDefault();
        const nombre = this.state.nombre.trim();
        if (!nombre) {
            this.state.error = "Escribe un nombre para la vista.";
            return;
        }
        await this.env.searchModel.createNewFavorite({ description: nombre, isDefault: false, isShared: false });
        this.state.guardando = false;
        this.contar();
    }

    /** Renombrar o borrar una vista guardada: la misma ficha de Odoo (Favoritos › editar). */
    editarVista(pestana) {
        this.action.doAction({
            type: "ir.actions.act_window",
            res_model: "ir.filters",
            views: [[false, "form"]],
            context: { form_view_ref: "base.ir_filters_view_edit_form" },
            res_id: this.env.searchModel.searchItems[pestana.item.id].serverSideId,
        });
    }
}

const VISTAS_ACTIVAS = ["list", "kanban"];

export class DcasaFiltrosRapidos extends Component {
    static template = "dcasa_interfaz.FiltrosRapidos";
    static props = {};

    setup() {
        this.state = useState({ version: 0 });
        if (this.env.searchModel) {
            useBus(this.env.searchModel, "update", () => this.state.version++);
        }
        // El orden vive en el modelo de la lista: este componente se suscribe a él para redibujar los botones cuando
        // cambia (con ellos o con el título de una columna).
        this.lista = this.env.model ? useState(this.env.model) : null;
        // Productos por variante: solo donde la pantalla lo trae (lista y tarjetas de Productos).
        this.variantes = this.env.dcasaVariantes ? useState(this.env.dcasaVariantes) : null;
    }

    get enPantalla() {
        return Boolean(this.env.searchModel) && VISTAS.includes(this.env.config?.viewType);
    }

    /** La fila de los botones: con filtros, o con «Por variante» en la computadora. */
    get visible() {
        return this.enPantalla && (this.filtros.length > 0 || (Boolean(this.variantes) && !this.env.isSmall));
    }

    /** En el celular, «Por variante» va en su propia fila, encima de la de los filtros (que se desliza de lado). */
    get variantesEnSuFila() {
        return this.enPantalla && Boolean(this.variantes) && Boolean(this.env.isSmall);
    }

    get porVariante() {
        return Boolean(this.variantes?.activo);
    }

    get todasAbiertas() {
        return Boolean(this.variantes?.abiertasPorDefecto);
    }

    alternarPorVariante() {
        return this.variantes.encender(!this.variantes.activo);
    }

    abrirOCerrarTodas() {
        return this.variantes.todas(!this.variantes.abiertasPorDefecto);
    }

    get filtros() {
        this.state.version;
        const modelo = this.env.searchModel;
        if (!modelo) {
            return [];
        }
        // Los filtros que ya son pestañas (js DcasaPestanas) no se repiten como botones.
        const vista = VISTAS_ACTIVAS.includes(this.env.config?.viewType) ? vistaDePestanas(modelo) : null;
        const deLasPestanas = new Set(
            vista ? PESTANAS[vista].filtros.map((e) => (Array.isArray(e) ? e[0] : e)) : []
        );
        // Tampoco los que dicen lo mismo con otro nombre («De la web», «Contra entrega»).
        const etiquetas = new Set(
            [...deLasPestanas].map((nombre) => Object.values(modelo.searchItems).find((i) => i.name === nombre)?.description)
        );
        return modelo
            .getSearchItems(
                (item) =>
                    item.type === "filter" &&
                    item.description &&
                    !deLasPestanas.has(item.name) &&
                    !etiquetas.has(item.description)
            )
            .sort((a, b) => a.groupNumber - b.groupNumber)
            .slice(0, MAXIMO);
    }

    /** Botones de orden de esta pantalla: solo en lista, sin agrupar (agrupado el orden es el de los grupos). */
    get ordenes() {
        this.state.version;
        const lista = this.lista?.root;
        const modelo = this.env.searchModel?.resModel;
        if (this.env.config?.viewType !== "list" || !lista || !ORDENES[modelo] || lista.groupBy?.length) {
            return [];
        }
        const actual = lista.orderBy?.[0];
        return ORDENES[modelo].map((orden) => ({
            ...orden,
            activo: Boolean(actual) && actual.name === orden.campo && Boolean(actual.asc) === orden.asc,
        }));
    }

    async ordenar(orden) {
        // Segundo clic en el mismo botón: vuelve al orden por defecto de la pantalla.
        const orderBy = orden.activo ? [] : [{ name: orden.campo, asc: orden.asc }];
        await this.lista.root.load({ orderBy });
    }

    get hayActivos() {
        return this.filtros.some((f) => f.isActive);
    }

    // El filtro anterior es de otro grupo: se dibuja un separador fino.
    nuevoGrupo(filtro, indice) {
        return indice > 0 && this.filtros[indice - 1].groupNumber !== filtro.groupNumber;
    }

    alternar(filtro) {
        this.env.searchModel.toggleSearchItem(filtro.id);
    }

    limpiar() {
        for (const filtro of this.filtros.filter((f) => f.isActive)) {
            this.env.searchModel.toggleSearchItem(filtro.id);
        }
    }
}

ControlPanel.components = { ...ControlPanel.components, DcasaFiltrosRapidos, DcasaPestanas };
