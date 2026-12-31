/**
 * «Productos en gráficos» (Estadísticas › Lo más vendido / Mejor margen / Lo que no se mueve): una barra por producto,
 * de mayor a menor, con tres números arriba. Tres pestañas de la misma pantalla. Las cifras salen de
 * dcasa.tablero.productos_en_graficos (las mismas de las tablas de siempre; «Ver la tabla completa» las abre). El
 * servidor exige Gerencia o administrador.
 */
import { Component, onWillStart, useState } from "@odoo/owl";
import { registry } from "@web/core/registry";
import { useService } from "@web/core/utils/hooks";
import { FormatoMixin } from "./por_dia";

export const VISTAS_DE_PRODUCTOS = [
    { clave: "vendido", nombre: "Lo más vendido" },
    { clave: "margen", nombre: "Lo que más deja" },
    { clave: "quieto", nombre: "Lo que no se mueve" },
];

/** El ancho de una barra, de 0 a 100 %: la mayor llena la fila y ninguna que sume queda invisible. */
export function anchoDeBarra(medida, maximo) {
    if (!(medida > 0) || !(maximo > 0)) {
        return 0;
    }
    return Math.min(100, Math.max(2, Math.round((medida / maximo) * 100)));
}

export class DcasaProductosGraficos extends FormatoMixin(Component) {
    static template = "dcasa_interfaz.ProductosGraficos";
    static props = ["*"];

    setup() {
        super.setup();
        this.orm = useService("orm");
        this.action = useService("action");
        this.vistas = VISTAS_DE_PRODUCTOS;
        const vista = this.props.action?.params?.vista;
        this.state = useState({
            opciones: null,
            datos: null,
            vista: VISTAS_DE_PRODUCTOS.some((v) => v.clave === vista) ? vista : "vendido",
            cargando: false,
            error: "",
        });
        // El periodo que la persona eligió en cada pestaña se recuerda al ir y volver.
        this.periodoDe = {};
        onWillStart(() => this.cargar());
    }

    async cargar() {
        this.state.cargando = true;
        this.state.error = "";
        try {
            const datos = await this.orm.call("dcasa.tablero", "productos_en_graficos", [
                this.state.vista,
                this.periodoDe[this.state.vista] || null,
            ]);
            this.state.opciones = { moneda: datos.moneda };
            this.state.datos = datos;
        } catch (error) {
            this.state.error = error?.data?.message || "No se pudieron cargar los productos.";
        } finally {
            this.state.cargando = false;
        }
    }

    cambiarVista(clave) {
        if (clave !== this.state.vista) {
            this.state.vista = clave;
            return this.cargar();
        }
    }

    cambiarPeriodo(clave) {
        this.periodoDe[this.state.vista] = clave;
        return this.cargar();
    }

    get maximo() {
        return Math.max(0, ...this.state.datos.filas.map((f) => f.medida || 0));
    }

    ancho(fila) {
        return anchoDeBarra(fila.medida, this.maximo);
    }

    unidadesTexto(cuantas) {
        return `${this.unidades(cuantas)} ${cuantas === 1 ? "unidad" : "unidades"}`;
    }

    productosTexto(cuantos) {
        return `${this.numero(cuantos)} ${cuantos === 1 ? "producto" : "productos"}`;
    }

    /** Lo que dice la fila a quien usa lector de pantalla o deja el puntero encima. */
    explicacion(fila) {
        const d = this.state.datos;
        if (d.vista === "vendido") {
            return `${fila.nombre}: ${this.unidadesTexto(fila.unidades)}, ${this.dinero(fila.vendido)} sin ITBMS. Toca para abrir el producto.`;
        }
        if (d.vista === "margen") {
            return `${fila.nombre}: ${fila.negativo ? "perdió" : "ganó"} ${this.dinero(Math.abs(fila.ganancia))} de ${this.dinero(fila.vendido)} vendidos. Toca para abrir el producto.`;
        }
        return `${fila.nombre}: ${this.unidadesTexto(fila.unidades)} guardadas, ${this.dinero(fila.parado)} al costo. Toca para abrir el producto.`;
    }

    abrirProducto(fila) {
        if (fila.id) {
            this.abrirDocumento("product.product", fila.id);
        }
    }

    abrirTabla() {
        this.action.doAction(this.state.datos.tabla);
    }
}

registry.category("actions").add("dcasa_productos_graficos", DcasaProductosGraficos);
