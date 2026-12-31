/**
 * «Pago a los choferes» (Envíos › Pago a los choferes, Facturación › Reportes contables y el Inicio): cuánto se le debe
 * a cada chofer y cuánto cuestan los envíos en el periodo, en una sola pantalla. Solo lee (dcasa.chofer.panel › datos);
 * pagar abre la ventana «Marcar pagado» de siempre y el servidor exige el permiso en cada llamada.
 */
import { Component, onWillStart, useState } from "@odoo/owl";
import { registry } from "@web/core/registry";
import { useService } from "@web/core/utils/hooks";
import { FormatoMixin } from "@dcasa_interfaz/js/por_dia";

export class DcasaPagoChoferes extends FormatoMixin(Component) {
    static template = "dcasa_pago_motorizados.PanelChoferes";
    static props = ["*"];

    setup() {
        super.setup();
        this.orm = useService("orm");
        this.action = useService("action");
        this.state = useState({ opciones: null, datos: null, periodo: "semana", cargando: false, error: "" });
        onWillStart(() => this.cargar());
    }

    async cargar() {
        this.state.cargando = true;
        this.state.error = "";
        try {
            const datos = await this.orm.call("dcasa.chofer.panel", "datos", [this.state.periodo]);
            this.state.opciones = { moneda: datos.moneda };
            this.state.datos = datos;
        } catch (error) {
            this.state.error = error?.data?.message || "No se pudo cargar la cuenta de los choferes.";
        } finally {
            this.state.cargando = false;
        }
    }

    cambiarPeriodo(periodo) {
        this.state.periodo = periodo;
        return this.cargar();
    }

    get nombreDelPeriodo() {
        const periodo = (this.state.datos?.periodos || []).find((p) => p.clave === this.state.periodo);
        return periodo ? periodo.nombre.toLowerCase() : "";
    }

    /** El ancho de la barra de un chofer: su parte del costo del periodo (de 0 a 100 %). */
    medida(chofer) {
        const mayor = Math.max(...this.state.datos.choferes.map((c) => c.costo || 0));
        if (!mayor || !chofer.costo || chofer.costo <= 0) {
            return 0;
        }
        return Math.max(3, Math.round((chofer.costo / mayor) * 100));
    }

    viajesTexto(cuantos, uno, varios) {
        return `${this.numero(cuantos)} ${cuantos === 1 ? uno : varios}`;
    }

    /** Abre una ventana del servidor (pagar, su cuenta, sus paquetes) y, al cerrarla, pone la pantalla al día. */
    async abrir(metodo, chofer) {
        this.state.error = "";
        try {
            const accion = await this.orm.call("dcasa.chofer.panel", metodo, [chofer.id]);
            await this.action.doAction(accion, { onClose: () => this.cargar() });
        } catch (error) {
            this.state.error = error?.data?.message || "No se pudo abrir.";
        }
    }

    ir(accion) {
        return this.action.doAction(accion, { onClose: () => this.cargar() });
    }
}

registry.category("actions").add("dcasa_pago_choferes", DcasaPagoChoferes);
